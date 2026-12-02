"""PiSD storage faults stop recording, not driving; no hardware required."""
from __future__ import annotations
import errno
import json
import tempfile
import time
import unittest
from pathlib import Path
from collections import namedtuple
from unittest.mock import patch
from pisd.services.recording_service import RecordingService

class Camera:
    def __init__(self): self.n=0
    def start(self): return None
    def wait_for_jpeg_frame(self, last_seq=None, timeout=1.0):
        self.n+=1
        return b'fakejpeg',self.n,str(self.n),8
    def get_config(self): return {'width':2,'height':2,'fps':12}

class Motor:
    def __init__(self): self.moves=[]
    def status(self):
        return {'last_command':{'steering':0.17,'throttle':0.3,'steer_mix':.8}, 'last_left':.2,'last_right':.3}
    def update(self,*args,**kwargs): self.moves.append((args,kwargs))
    def stop(self): self.moves.append(('stopped',{}))

class RecordingStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.svc=RecordingService(self.root)
        self.cam=Camera();self.motor=Motor()
        self.usage=namedtuple('usage','total used free')
    def low_disk(self, m=8):
        return patch('pisd.core.recording_storage.shutil.disk_usage',return_value=self.usage(1024**3,1024**3-m*1024**2,m*1024**2))

    def test_critical_space_refuses_session_with_no_folder_or_motor_change(self):
        with self.low_disk():
            result=self.svc.start(self.cam,self.motor)
            self.assertFalse(result['ok'])
            self.assertEqual(self.svc.status()['storage']['state'],'critical')
        self.assertFalse((self.root/'recordings').exists())
        self.assertEqual(self.motor.moves,[])
        self.assertEqual(len(self.svc.status()['storage']['recent_write_errors']),1)

    def test_critical_space_rejects_single_capture_before_writing(self):
        with self.low_disk():
            result=self.svc.capture_once(self.cam,self.motor)
        self.assertFalse(result['ok'])
        self.assertEqual(self.cam.n,0)
        self.assertFalse((self.root/'recordings').exists())
        self.assertEqual(self.motor.moves,[])

    def test_worker_write_error_stops_and_preserves_historical_data(self):
        folder=self.root/'recordings'/'historical';folder.mkdir(parents=True)
        preserved=folder/'records.jsonl';preserved.write_text('keep-original\n')
        with patch.object(self.svc,'_save_frame_record_locked',side_effect=OSError(errno.ENOSPC,'SD card full')):
            result=self.svc.start(self.cam,self.motor,fps=30)
            self.assertTrue(result['ok'])
            limit=time.monotonic()+3
            while time.monotonic()<limit and self.svc.status()['running']:
                time.sleep(.025)
            # Even when failure happens on the first thread iteration, it must
            # leave the camera/motor adapter untouched and stop new writes.
            self.assertFalse(self.svc.status()['running'])
        self.assertEqual(preserved.read_text(),'keep-original\n')
        self.assertFalse(self.svc._active_session)
        self.assertEqual(self.motor.moves,[])
        state=self.svc.status()
        self.assertEqual(state['last_error_code'],'PISD-REC-002')
        self.assertTrue(state['storage']['recent_write_errors'])

    def test_inventory_reports_real_root_and_disk_state(self):
        empty=self.svc.list_collections()
        self.assertTrue(empty['ok'])
        self.assertFalse(empty['root_exists'])
        self.assertEqual(Path(empty['root_dir']),self.root/'recordings')
        self.assertTrue(self.svc.capture_once(self.cam,self.motor)['ok'])
        saved=self.svc.list_collections()
        self.assertTrue(saved['ok'])
        self.assertTrue(saved['root_exists'])
        self.assertEqual(len(saved['collections']['snapshots']),1)
        self.assertEqual(saved['collections']['snapshots'][0]['frame_count'],1)
        self.assertEqual(saved['last_saved_collection'],{'kind':'snapshot','id':saved['collections']['snapshots'][0]['id']})
        self.assertIn('free_bytes',saved['storage'])
        restarted=RecordingService(self.root)
        after_restart=restarted.list_collections()
        self.assertIsNone(after_restart['last_saved_collection'])
        self.assertEqual(after_restart['collections']['snapshots'],saved['collections']['snapshots'])
        folder=saved['last_saved_collection']
        self.assertTrue(self.svc.delete_collection(folder['kind'],folder['id'])['ok'])
        after_delete=self.svc.list_collections()
        self.assertIsNone(after_delete['last_saved_collection'])
        self.assertEqual(after_delete['collections']['snapshots'],[])

    def test_catalog_never_recursively_scans_frames_and_selected_detail_is_exact(self):
        self.assertTrue(self.svc.capture_once(self.cam,self.motor)['ok'])
        root=self.root/'recordings'
        legacy=root/'2020-01-01'/'legacy'
        (legacy/'frames').mkdir(parents=True)
        (legacy/'frames'/'old.jpg').write_bytes(b'oldjpeg')
        with patch.object(Path,'rglob',side_effect=AssertionError('catalog must not walk frames')), patch.object(self.svc,'_count_jsonl_records',side_effect=AssertionError('catalog must not read JSONL')):
            catalog=self.svc.list_collections(catalog=True)
        self.assertTrue(catalog['ok'],catalog)
        self.assertTrue(catalog['catalog_only'])
        self.assertEqual(catalog['root_dir'],str(root))
        self.assertEqual(catalog['last_saved_collection']['kind'],'snapshot')
        snapshot=catalog['collections']['snapshots'][0]
        self.assertEqual(snapshot['frame_count'],1)
        self.assertIsNone(snapshot['bytes'])
        self.assertEqual(snapshot['summary_state'],'catalog')
        old=catalog['collections']['recordings'][0]
        self.assertIsNone(old['frame_count'])
        self.assertIsNone(old['bytes'])
        detail=self.svc.collection_detail('recording',old['id'])
        self.assertTrue(detail['ok'],detail)
        self.assertEqual(detail['item']['frame_count'],1)
        self.assertEqual(detail['item']['bytes'],7)
        self.assertEqual(detail['item']['summary_state'],'scanned')
        self.assertFalse(self.svc.collection_detail('recording','../../outside')['ok'])
        self.assertEqual((legacy/'frames'/'old.jpg').read_bytes(),b'oldjpeg')
        self.assertEqual(self.motor.moves,[])

    def test_capture_path_and_zip_members_match_approved_layout(self):
        import io
        import zipfile
        result=self.svc.capture_once(self.cam,self.motor)
        self.assertTrue(result['ok'],result)
        record=result['record']
        image=Path(record['file'])
        root=self.root/'recordings'
        relative=image.relative_to(root)
        self.assertEqual(relative.parts[0],'single_captures')
        self.assertRegex(relative.parts[1],r'^\d{4}-\d{2}-\d{2}
        with patch.object(Path,'iterdir',side_effect=PermissionError(errno.EACCES,'Recording root unreadable')):
            result=self.svc.list_collections()
        self.assertFalse(result['ok'])
        self.assertIn('unreadable',result['message'])
        self.assertEqual(self.motor.moves,[])

    def test_successful_capture_reports_size_and_preserves_labels(self):
        result=self.svc.capture_once(self.cam,self.motor,label='safe')
        self.assertTrue(result['ok'])
        record=result['record']
        labels=Path(record['file']).parent.parent/'labels.jsonl'
        self.assertTrue(labels.exists())
        self.assertEqual(json.loads(labels.read_text().splitlines()[0])['steering'],0.17)
        state=self.svc.status()['storage']
        self.assertGreater(state['session_size_bytes'],0)
        self.assertEqual(self.motor.moves,[])

if __name__=='__main__':unittest.main()
)
        self.assertEqual(relative.parts[2],'frames')
        self.assertEqual(len(relative.parts),4)
        self.assertEqual(record['relative_file'],image.relative_to(self.root).as_posix())
        self.assertEqual(image.read_bytes(),b'fakejpeg')
        folder=image.parent.parent
        for name in ('manifest.json','records.jsonl','labels.jsonl'):
            self.assertTrue((folder/name).is_file(),name)
        restarted=RecordingService(self.root)
        inventory=restarted.list_collections(catalog=True)
        item=inventory['collections']['snapshots'][0]
        self.assertEqual(item['id'],folder.relative_to(root).as_posix())
        error,archive,name=restarted.build_collection_zip('snapshot',item['id'])
        self.assertIsNone(error)
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            self.assertIsNone(z.testzip())
            for member in z.namelist():
                if member.endswith('/'):
                    continue
                actual=folder/member.split('/',1)[1]
                self.assertEqual(z.read(member),actual.read_bytes())
        self.assertEqual(self.motor.moves,[])

    def test_unreadable_root_is_not_reported_as_empty_success(self):
        with patch.object(Path,'iterdir',side_effect=PermissionError(errno.EACCES,'Recording root unreadable')):
            result=self.svc.list_collections()
        self.assertFalse(result['ok'])
        self.assertIn('unreadable',result['message'])
        self.assertEqual(self.motor.moves,[])

    def test_successful_capture_reports_size_and_preserves_labels(self):
        result=self.svc.capture_once(self.cam,self.motor,label='safe')
        self.assertTrue(result['ok'])
        record=result['record']
        labels=Path(record['file']).parent.parent/'labels.jsonl'
        self.assertTrue(labels.exists())
        self.assertEqual(json.loads(labels.read_text().splitlines()[0])['steering'],0.17)
        state=self.svc.status()['storage']
        self.assertGreater(state['session_size_bytes'],0)
        self.assertEqual(self.motor.moves,[])

if __name__=='__main__':unittest.main()
