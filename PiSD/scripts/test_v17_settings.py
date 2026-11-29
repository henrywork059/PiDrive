"""M04 isolated real Flask/service/persistence contracts."""
import tempfile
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
        before=self.read();camera=self.s["camera"];effective=camera.get_config()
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
        self.assertEqual(self.read(),before);self.assertEqual(camera.get_config(),effective)
        self.assertEqual(self.s["motor"].last_left,0)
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
