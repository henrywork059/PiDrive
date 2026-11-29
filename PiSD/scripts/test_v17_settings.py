"""M04 isolated real Flask/service/persistence contracts."""
import tempfile
import subprocess
import sys
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from unittest.mock import patch
from pisd.app import create_app

H={"X-PiSD-Settings-Transaction":"1"}

class V17SettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=create_app(hardware_enabled=False,runtime_root=self.tmp.name)
        self.s=self.app.config["pisd_services"];self.c=self.app.test_client()
    def tearDown(self):
        self.c.post("/api/control/stop",json={})
        self.s["recording"].close();self.s["ai_drive"].close();self.s["motor"].close();self.s["camera"].stop()
        self.tmp.cleanup()
    def read(self):
        return self.c.get("/api/settings?layout=v17").get_json()["settings"]
    def apply(self,before,changes):
        return self.c.post("/api/settings/apply",headers=H,json={"expected":before,"changes":changes})
    def test_partial_readback_restart_unknown_and_no_arm(self):
        self.s["settings"].save({"manual_drive":{"future_key":{"x":7}}})
        before=self.read()
        r=self.apply(before,{"manual_drive.speed":.31,"ai_mode.max_throttle":.17,"camera.live_preview_fps":13})
        self.assertEqual(r.status_code,200,r.get_json())
        after=self.read()
        self.assertEqual(after["manual_drive"]["speed"],.31)
        self.assertEqual(after["manual_drive"]["future_key"],{"x":7})
        self.assertEqual(self.s["camera"].get_config()["live_preview_fps"],13)
        self.assertEqual(self.s["ai_drive"].status()["settings"]["max_throttle"],.17)
        self.assertFalse(after["ai_mode"]["motor_output_enabled"])
        from pisd.core.settings_manager import SettingsManager
        reopened=SettingsManager(self.s["settings"].path,self.s["settings"].defaults)
        self.assertEqual(reopened.get(),after)
        self.assertEqual(self.s["motor"].last_left,0)
        self.assertEqual(self.apply(before,{"manual_drive.speed":.4}).status_code,409)
    def test_invalid_and_failure_rollback(self):
        before=self.read();camera=self.s["camera"];effective=camera.config.as_dict()
        for invalid in ({"manual_drive.speed":2},{"ai_mode.motor_output_enabled":True},{"camera.fps":"oops"}):
            self.assertEqual(self.apply(before,invalid).status_code,400)
        original=camera.apply_settings
        def fail_once(data,restart=True):
            if data.get("live_preview_fps")==11:
                original(data,restart)
                return False,"injected camera apply failure",camera.get_config()
            return original(data,restart)
        with patch.object(camera,"apply_settings",side_effect=fail_once):
            r=self.apply(before,{"camera.live_preview_fps":11})
        self.assertEqual(r.status_code,500,r.get_json())
        self.assertTrue(r.get_json()["rollback_confirmed"])
        self.assertEqual(self.read(),before);self.assertEqual(camera.config.as_dict(),effective)
        self.assertEqual(self.s["motor"].last_left,0)
    def test_disk_failure_restores_all_effective_groups(self):
        before=self.read()
        camera=self.s["camera"];motor=self.s["motor"];ai=self.s["ai_drive"]
        snapshots=(camera.config.as_dict(),motor.config.as_dict(),ai.status()["settings"])
        with patch.object(self.s["settings"]._recovery,"write",side_effect=OSError("injected write failure")):
            r=self.apply(before,{"camera.live_preview_fps":11,"motor.left_bias":.03,"ai_mode.max_throttle":.11})
        self.assertEqual(r.status_code,500,r.get_json())
        self.assertTrue(r.get_json()["rollback_confirmed"],r.get_json())
        self.assertEqual(self.read(),before)
        self.assertEqual((camera.config.as_dict(),motor.config.as_dict(),ai.status()["settings"]),snapshots)
        self.assertEqual(motor.last_left,0)

    def test_competing_clients_and_process_restart(self):
        before=self.read();barrier=Barrier(2)
        def compete(speed):
            with self.app.test_client() as c:
                barrier.wait(timeout=5)
                response=c.post("/api/settings/apply",headers=H,json={"expected":before,"changes":{"manual_drive.speed":speed}})
                return response.status_code,speed
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(compete,(.33,.34)))
        self.assertEqual(sorted(status for status,_ in results),[200,409])
        winner=next(speed for status,speed in results if status==200)
        self.assertEqual(self.read()["manual_drive"]["speed"],winner)
        self.assertEqual(self.apply(self.read(),{"camera.live_preview_fps":14,"ai_mode.max_throttle":.19}).status_code,200)
        expected=self.read()
        code = """
import json,sys
from pisd.app import create_app
app=create_app(hardware_enabled=False,runtime_root=sys.argv[1])
s=app.config['pisd_services']
print('RESTART='+json.dumps({'saved':s['settings'].get(),'camera':s['camera'].config.as_dict(),
    'ai':s['ai_drive'].status()['settings'],'motor':s['motor'].status()}))
s['recording'].close();s['ai_drive'].close();s['motor'].close();s['camera'].stop()
"""
        proc=subprocess.run([sys.executable,"-c",code,self.tmp.name],cwd=Path(__file__).resolve().parents[1],
                            capture_output=True,text=True,timeout=35,check=True)
        result=json.loads(next(line[8:] for line in proc.stdout.splitlines() if line.startswith("RESTART=")))
        self.assertEqual(result["saved"],expected)
        self.assertEqual(result["camera"]["live_preview_fps"],14)
        self.assertEqual(result["ai"]["max_throttle"],.19)
        self.assertFalse(result["ai"]["motor_output_enabled"])
        self.assertEqual(result["motor"]["last_intended_left"],0)
        self.assertEqual(result["motor"]["last_intended_right"],0)

    def test_sequential_process_restart_roundtrip(self):
        # Separate workspace: writer exits completely before reader starts.
        # Reopen real service config and settings from the identical disk file.
        code = """
import json,sys,os
from pisd.app import create_app
app=create_app(hardware_enabled=False,runtime_root=sys.argv[1])
s=app.config['pisd_services'];c=app.test_client()
before=c.get('/api/settings').get_json()['settings']
if sys.argv[2]=='write':
    result=c.post('/api/settings/apply',headers={'X-PiSD-Settings-Transaction':'1'},
        json={'expected':before,'changes':{'manual_drive.speed':.42,'motor.left_bias':.04,
              'ai_mode.max_throttle':.18,'camera.live_preview_fps':16}})
    assert result.status_code==200,result.get_json()
out={'pid':os.getpid(),'settings':s['settings'].get(),'camera':s['camera'].config.as_dict(),
     'motor':s['motor'].config.as_dict(),'ai':s['ai_drive'].status()['settings'],
     'neutral':s['motor'].status()['last_intended_left']==s['motor'].status()['last_intended_right']==0}
print('RESTART='+json.dumps(out))
s['recording'].close();s['ai_drive'].close();s['motor'].close();s['camera'].stop()
"""
        with tempfile.TemporaryDirectory() as workspace:
            outputs=[]
            for mode in ('write','read'):
                proc=subprocess.run([sys.executable,'-c',code,workspace,mode],
                    cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=35,check=True)
                outputs.append(json.loads(next(line[8:] for line in proc.stdout.splitlines() if line.startswith('RESTART='))))
            self.assertNotEqual(outputs[0].pop('pid'),outputs[1].pop('pid'))
            self.assertEqual(outputs[0],outputs[1])
            self.assertEqual(outputs[1]['settings']['manual_drive']['speed'],.42)
            self.assertEqual(outputs[1]['motor']['left_bias'],.04)
            self.assertEqual(outputs[1]['ai']['max_throttle'],.18)
            self.assertEqual(outputs[1]['camera']['live_preview_fps'],16)
            self.assertFalse(outputs[1]['ai']['motor_output_enabled'])
            self.assertTrue(outputs[1]['neutral'])

    def test_legacy_overlay_uncapped_transaction_roundtrip(self):
        before=self.read()
        keys=("turn_rate_visual_scale","path_length_scale","path_width_scale","base_y","horizon_y","perspective_scale","opacity")
        values=(8.25,5.5,-.2,175,-80,220,1.25)
        changes={"manual_drive.overlay."+k:v for k,v in zip(keys,values)}
        response=self.apply(before,changes)
        self.assertEqual(response.status_code,200,response.get_json())
        after=self.read()
        for k,v in zip(keys,values):
            self.assertEqual(after["manual_drive"]["overlay"][k],v)
        import copy
        expected=copy.deepcopy(before)
        expected["manual_drive"]["overlay"].update(dict(zip(keys,values)))
        self.assertEqual(after,expected)
        from pisd.core.settings_manager import SettingsManager
        self.assertEqual(SettingsManager(self.s["settings"].path,self.s["settings"].defaults).get(),after)
        for value in ("3",True,None,float("inf"),float("nan")):
            result=self.apply(after,{"manual_drive.overlay.opacity":value})
            self.assertEqual(result.status_code,400,result.get_json())
            self.assertEqual(self.read(),after)
        restore={"manual_drive.overlay."+k:before["manual_drive"]["overlay"][k] for k in keys}
        self.assertEqual(self.apply(after,restore).status_code,200)
        self.assertEqual(self.read(),before)
        self.assertEqual(self.s["motor"].last_left,0)
        self.assertEqual(self.s["motor"].last_right,0)

    def test_experimental_physical_settings_and_motor_mapping(self):
        before=self.read()
        self.assertEqual(before["manual_drive"]["physical_overlay"]["engine"],"legacy")
        change={"manual_drive.physical_overlay.engine":"physical_v1","manual_drive.physical_overlay.camera_height":.31}
        r=self.apply(before,change);self.assertEqual(r.status_code,200,r.get_json())
        after=self.read()
        from copy import deepcopy
        expected=deepcopy(before);expected["manual_drive"]["physical_overlay"].update(engine="physical_v1",camera_height=.31)
        self.assertEqual(after,expected)
        from pisd.core.settings_manager import SettingsManager
        self.assertEqual(SettingsManager(self.s["settings"].path,self.s["settings"].defaults).get(),after)
        for k,v in (("camera_height",0),("pitch",90),("opacity",1.1),("engine","physical_v2"),("schema_version",2)):
            self.assertEqual(self.apply(after,{"manual_drive.physical_overlay."+k:v}).status_code,400)
        self.assertEqual(self.read(),after)
        # Compare independent JS mapper to the actual existing MotorService
        # mapping with no calls to update(), GPIO or motion authorization.
        from pisd.services.motor_service import MotorConfig
        from dataclasses import replace
        motor=self.s["motor"];original=motor.config;cases=[]
        try:
            for mode in ("turn_rate","arcade_mix"):
                for pivot in (False,True):
                    for direction in (-1,1):
                        motor.config=replace(MotorConfig(),steering_mode=mode,allow_pivot_turn=pivot,steering_direction=direction,
                            left_direction=-1,right_direction=1,left_max_speed=.74,right_max_speed=.91,left_bias=.08,right_bias=-.04,min_inside_speed=.23,steer_mix=.65)
                        for steering,throttle in ((0,.4),(.6,.4),(-.6,.4),(1,0),(-1,0),(.7,-.5),(0,0),(1,1),(-1,-1)):
                            with motor._lock:
                                actual=motor._map_drive_locked(steering,throttle,motor.config.steer_mix)
                            cases.append({"s":steering,"t":throttle,"config":motor.config.as_dict(),"expected":actual})
        finally:motor.config=original
        helper=Path(__file__).resolve().parents[1]/"pisd/web/static/js/physical_overlay_geometry.js"
        code="require(process.argv[1]);const fs=require('fs');const a=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(a.map(c=>PiSDPhysicalGeometry.mapCommand(c.s,c.t,c.config))));"
        proc=subprocess.run(["node","-e",code,str(helper)],input=json.dumps(cases),capture_output=True,text=True,check=True,timeout=15)
        mapped_cases=json.loads(proc.stdout)
        self.assertEqual(len(mapped_cases),len(cases))
        for case,mapped in zip(cases,mapped_cases):
            for a,b in zip(case["expected"],[mapped["leftHardware"],mapped["rightHardware"],mapped["left"],mapped["right"]]):self.assertAlmostEqual(a,b,places=12)
        self.assertEqual(len(cases),72)
        self.assertEqual(motor.last_left,0);self.assertEqual(motor.last_right,0)
        restore={"manual_drive.physical_overlay."+k:before["manual_drive"]["physical_overlay"][k] for k in ("engine","camera_height")}
        self.assertEqual(self.apply(after,restore).status_code,200)
        self.assertEqual(self.read(),before)

    def test_active_owner_blocked_and_classic_unchanged(self):
        before=self.read()
        claim=self.c.post("/api/v17/authority/claim",json={"safety_ack":True,"enable_motor_output":True})
        self.assertEqual(claim.status_code,200,claim.get_json())
        self.assertEqual(self.apply(before,{"manual_drive.speed":.2}).status_code,409)
        self.c.post("/api/control/stop",json={})
        self.assertEqual(self.read(),before)
        self.assertEqual(self.c.post("/api/settings/apply",json={"manual_drive":{"speed":.26}}).status_code,200)
        self.assertEqual(self.read()["manual_drive"]["speed"],.26)
        self.assertIn(b"stCameraForm",self.c.get("/settings").data)
        self.assertIn(b"v17Apply",self.c.get("/settings?layout=v17").data)

if __name__=="__main__":unittest.main()
