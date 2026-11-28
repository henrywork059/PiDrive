"""M03: real JPEG/JSONL/ZIP writer, current trainer loader and finalisation."""
import io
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
        self.assertEqual(sorted(zip(df.steering,df.throttle)),sorted((x['steering'],x['throttle']) for x in rows))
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
if __name__=='__main__': unittest.main()
