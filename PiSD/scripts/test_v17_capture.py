"""M03: real JPEG/JSONL/ZIP writer, current trainer loader and finalisation."""
import io
import subprocess
import numpy as np
import json
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pisd.services.recording_service import RecordingService

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'piTrainer'))
from piTrainer.services.data.session_service import list_sessions
from piTrainer.services.data.record_loader_service import load_records_dataframe

class Camera:
    def __init__(self):
        self.seq = 0
        b = io.BytesIO()
        Image.new('RGB', (32, 24), (30, 100, 180)).save(b, format='JPEG')
        self.jpeg = b.getvalue()
    def start(self): pass
    def wait_for_jpeg_frame(self, last_seq=None, timeout=1):
        self.seq += 1
        return self.jpeg, self.seq, str(self.seq), len(self.jpeg)
    def get_config(self): return {'width':32,'height':24,'fps':15}

class Motor:
    def __init__(self):
        self.command = {'steering': .2, 'throttle': .3, 'control_source': 'manual'}
    def status(self):
        return {'last_command':dict(self.command), 'last_left':.2,'last_right':.3}
    def stop(self): raise AssertionError('Recorder must not stop the motor')
    def update(self,*a,**kw): raise AssertionError('Recorder must not drive the motor')

def prediction():
    return {'running': True,'mode':'preview','drive_output_enabled':False,
            'last_raw_prediction':{'steering':-.9,'throttle':.8},
            'last_safe_command':{'steering':-.7,'throttle':.6}}

class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name); self.svc=RecordingService(self.root)
        self.addCleanup(self.svc.close); self.cam=Camera(); self.motor=Motor()
    def capture(self,source):
        r=self.svc.capture_once(self.cam,self.motor,label='ai_mode_capture',
            command_source=source,ai_status_provider=prediction)
        self.assertTrue(r['ok'],r)
        return r['record']
    def test_actual_motor_label_and_independent_preview_legacy_unchanged(self):
        r=self.capture('v17_actual_command')
        self.assertEqual((r['steering'],r['throttle']),(.2,.3))
        self.assertEqual(r['control_label_source'],'manual_command')
        self.assertEqual(r['ai_output']['safe']['steering'],-.7)
        self.assertFalse(r['ai_output']['drive_output_enabled'])
        legacy=self.capture('ai_safe_command')
        self.assertEqual((legacy['steering'],legacy['throttle']),(-.7,.6))
        self.assertEqual(legacy['control_label_source'],'ai_safe_command')
    def test_session_tracks_actual_command_across_authority_changes_and_zip_import(self):
        r=self.svc.start(self.cam,self.motor,label='manual_drive',fps=20,
            command_source='v17_actual_command',ai_status_provider=prediction)
        self.assertTrue(r['ok']); sid=r['recording']['active_session']['session_id']
        def wait_record(expected):
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                status=self.svc.status()
                record=status['last_saved_record']
                if (record.get('steering'),record.get('throttle'))==expected:
                    self.assertEqual(status['active_session']['session_id'],sid)
                    return
                time.sleep(.025)
            self.fail('Worker did not record expected motor command')
        wait_record((.2,.3))
        self.motor.command={'steering':-.4,'throttle':.5,'control_source':'ai'}
        wait_record((-.4,.5))
        self.motor.command={'steering':0.,'throttle':0.,'control_source':'stopped'}
        wait_record((0.,0.))
        self.assertGreater(self.svc.status()['elapsed_seconds'],0)
        snap=self.capture('v17_actual_command'); self.assertEqual(snap['session_id'],sid)
        self.assertTrue(self.svc.stop()['ok']); self.assertFalse(self.svc.status()['running'])
        item=self.svc.list_collections()['collections']['recordings'][0]
        err,data,_=self.svc.build_collection_zip('recording',item['id'])
        self.assertIsNone(err)
        copied=self.root/'portable'; copied.mkdir()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIsNone(z.testzip()); z.extractall(copied)
        session=next(copied.iterdir())
        manifest=json.loads((session/'manifest.json').read_text())
        rows=[json.loads(x) for x in (session/'labels.jsonl').read_text().splitlines()]
        records=[json.loads(x) for x in (session/'records.jsonl').read_text().splitlines()]
        self.assertFalse(manifest['running'])
        self.assertEqual(manifest['frame_count'],len(rows)); self.assertEqual(len(rows),len(records))
        for row,record in zip(rows,records):
            with Image.open(session/row['frame']) as im: im.verify()
            self.assertEqual(row['control_label_source'],'manual_command')
            self.assertEqual(row['steering'],record['motor_state']['last_command']['steering'])
            self.assertEqual(row['throttle'],record['motor_state']['last_command']['throttle'])
        names=list_sessions(copied)
        df=load_records_dataframe(copied,names)
        self.assertEqual(len(df),len(rows))
        self.assertEqual(sorted(zip(df.steering,df.throttle)),
                         sorted((float(np.float32(x['steering'])),float(np.float32(x['throttle']))) for x in rows))
        self.assertTrue(all(Path(p).is_file() for p in df.abs_image))
    def test_failed_finalisation_preserved_and_retry_does_not_reopen(self):
        r=self.svc.start(self.cam,self.motor,command_source='v17_actual_command')
        self.assertTrue(r['ok'])
        original=self.svc._finalise_manifest_locked
        def fail_closed(*,open_session=False):
            if not open_session: raise OSError('test finalisation failure')
            return original(open_session=True)
        with patch.object(self.svc,'_finalise_manifest_locked',side_effect=fail_closed):
            self.assertFalse(self.svc.stop()['ok'])
            self.assertTrue(self.svc.status()['finalising'])
            self.assertFalse(self.svc.capture_once(self.cam,self.motor)['ok'])
            self.assertFalse(self.svc.start(self.cam,self.motor)['ok'])
        self.assertTrue(self.svc.stop()['ok'])
        self.assertFalse(self.svc.status()['finalising'])
    def test_process_exit_and_explicit_offline_recovery(self):
        # Run the actual writer in a separate process, kill without close,
        # then reopen the recording root. Never fake labels or auto-rearm.
        child = subprocess.Popen([sys.executable,'-c',"""
import sys,time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(sys.argv[2]).parent))
from test_v17_capture import Camera,Motor,RecordingService,prediction
svc=RecordingService(Path(sys.argv[1]))
# Interrupt the real writer at the fourth label append, after its record/JPEG
# already exist. The marker lives outside the recording tree.
original_open=Path.open
appends=0
def interrupt_label(self,*args,**kwargs):
    global appends
    if self.name=='labels.jsonl' and args and args[0]=='a':
        appends+=1
        if appends==4:
            (Path(sys.argv[1])/'interrupt-ready').write_text('record written, label pending')
            time.sleep(60)
    return original_open(self,*args,**kwargs)
with patch.object(Path,'open',interrupt_label):
    assert svc.start(Camera(),Motor(),fps=20,command_source='v17_actual_command',ai_status_provider=prediction)['ok']
    time.sleep(60)
""",str(self.root),__file__],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            # Bounded process lifetime, independent of stdout buffering.
            deadline=time.monotonic()+10
            session=None
            while time.monotonic()<deadline:
                folders=list((self.root/'recordings').glob('*/*/manifest.json'))
                if folders and (self.root/'interrupt-ready').exists():
                    session=folders[0].parent
                    break
                if child.poll() is not None: self.fail(child.communicate()[1])
                time.sleep(.025)
            self.assertIsNotNone(session)
        finally:
            child.kill(); child.communicate(timeout=5)
        from pisd.services.recording_recovery import inspect_session,recover_session
        reopened=RecordingService(self.root)
        try:
            self.assertFalse(reopened.status()['running'])
            self.assertEqual(reopened.status()['active_session'],{})
            inspection=inspect_session(session)
            self.assertTrue(inspection['manifest_running'])
            self.assertTrue(inspection['needs_attention'])
            self.assertEqual(inspection['complete_pairs'],3)
            self.assertEqual(len(inspection['missing_labels']),1)
            self.assertEqual(inspection['missing_records'],[])
            before=(session/'labels.jsonl').read_bytes()
            before_records=(session/'records.jsonl').read_bytes()
            before_manifest=(session/'manifest.json').read_bytes()
            with self.assertRaises(RuntimeError): recover_session(session)
            report=recover_session(session,confirm_offline=True)
            self.assertTrue(report['repaired'],report)
            self.assertEqual(report['added_labels'],1)
            self.assertEqual(report['added_records'],0)
            self.assertEqual(report['complete_pairs'],4)
            self.assertFalse(report['needs_attention'])
            self.assertFalse(json.loads((session/'manifest.json').read_text())['running'])
            self.assertTrue((session/'labels.jsonl').read_bytes().startswith(before))
            self.assertEqual((session/'records.jsonl').read_bytes(),before_records)
            backup=Path(report['backup_dir'])
            self.assertEqual((backup/'labels.jsonl').read_bytes(),before)
            self.assertEqual((backup/'records.jsonl').read_bytes(),before_records)
            self.assertEqual((backup/'manifest.json').read_bytes(),before_manifest)
            self.assertFalse(recover_session(session,confirm_offline=True)['repaired'])
            df=load_records_dataframe(self.root/'recordings',list_sessions(self.root/'recordings'))
            self.assertEqual(len(df),4)
            self.assertEqual(set(zip(df.steering,df.throttle)),{(float(np.float32(.2)),float(np.float32(.3)))})
            self.assertTrue(all(Path(p).is_file() for p in df.abs_image))
        finally: reopened.close()

if __name__=='__main__': unittest.main()
