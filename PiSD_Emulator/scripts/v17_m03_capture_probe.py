"""M03 browser/real isolated HTTP capture evidence; no motor authorization."""
import hashlib
import io
import json
import zipfile
from pathlib import Path
from PIL import Image
from playwright.sync_api import expect

def capture_v17_capture(browser,runtime,origin,output,revision):
    output=Path(output)
    report={'revision':revision,'hardware_enabled':False,'checks':[]}
    assert runtime.status()['hardware_enabled'] is False
    ctx=browser.new_context(viewport={'width':1440,'height':900})
    page=ctx.new_page()
    errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
    api=ctx.request
    def status():
        r=api.get(origin+'/api/recording/status'); assert r.ok
        return r.json()['recording']
    def neutral():
        m=runtime.status()['engine']['motor']
        assert abs(m['left_intended'])<.001 and abs(m['right_intended'])<.001,m
    def screenshot(name):
        p=output/name;page.screenshot(path=str(p))
        return {'file':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    try:
        assert not status()['running']
        page.goto(origin+'/drive?mode=manual',wait_until='domcontentloaded')
        page.locator('#mdrvLiveCamera').click()
        expect(page.locator('#mdrvPreviewFrame')).to_have_attribute('data-preview-mode','live',timeout=15000)
        expect(page.locator('#mdrvRecordingIndicator')).to_have_attribute('data-v17-capture-state','off')
        page.locator('#mdrvRecordToggle').click()
        expect(page.locator('#mdrvRecordingIndicator')).to_have_attribute('data-v17-capture-state','active',timeout=15000)
        state=status();sid=state['active_session']['session_id']
        page.wait_for_function("document.querySelector('#mdrvRecordingIndicator').textContent !== 'REC 00:00'",timeout=15000)
        report['checks'].append({'case':'manual_start','session_id':sid,**screenshot('v17-m03-manual.png')})
        # A lost read cannot retain a confirmed active indicator; no new mutation.
        def lost(route): route.abort()
        page.route('**/api/status',lost)
        expect(page.locator('#mdrvRecordingIndicator')).to_have_attribute('data-v17-capture-state','unknown',timeout=15000)
        expect(page.locator('#mdrvRecordToggle')).to_be_disabled()
        assert status()['running']
        page.unroute('**/api/status',lost)
        expect(page.locator('#mdrvRecordingIndicator')).to_have_attribute('data-v17-capture-state','active',timeout=15000)
        report['checks'].append({'case':'unverified_then_recovered'})
        page.locator('#mdrvStopTop').click()
        assert status()['running']; neutral()
        page.get_by_role('navigation',name='Driving cockpit mode').get_by_role('link',name='AI',exact=True).click()
        expect(page.locator('body')).to_have_attribute('data-pisd-v17','ai',timeout=20000)
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','active',timeout=15000)
        assert status()['active_session']['session_id']==sid
        page.locator('#aiSaveSnapshot').click()
        expect(page.locator('#aiRecordingNotice')).to_contain_text('Snapshot saved:',timeout=15000)
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','active',timeout=15000)
        neutral()
        report['checks'].append({'case':'stop_and_mode_transition_preserve_recording',**screenshot('v17-m03-ai.png')})
        page.locator('#aiRecordToggle').click()
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','off',timeout=15000)
        state=status();assert not state['running'] and not state['active_session']
        folders=api.get(origin+'/api/recording/items').json()['collections']['recordings']
        item=next(x for x in folders if x['id'].endswith(sid))
        result=api.get(origin+'/api/recording/download.zip',params={'kind':'recording','id':item['id']})
        assert result.ok
        data=result.body();p=output/'v17-m03-recording.zip';p.write_bytes(data)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            assert z.testzip() is None
            manifest=json.loads(z.read(next(n for n in z.namelist() if n.endswith('/manifest.json'))))
            labels_name=next(n for n in z.namelist() if n.endswith('/labels.jsonl'))
            rows=[json.loads(x) for x in z.read(labels_name).splitlines()]
            assert rows and len(rows)==manifest['frame_count'] and not manifest['running']
            prefix=labels_name.rsplit('/',1)[0]
            for row in rows:
                assert row['control_label_source']=='manual_command'
                assert row['steering']==0 and row['throttle']==0
                with Image.open(io.BytesIO(z.read(prefix+'/'+row['frame']))) as im: im.verify()
        report['checks'].append({'case':'finalised_zip','frames':len(rows),'file':p.name,'sha256':hashlib.sha256(data).hexdigest()})
        neutral(); assert not errors,errors
    finally:
        try:
            if status()['active_session']: api.post(origin+'/api/recording/stop',data={})
            api.post(origin+'/api/control/stop',data={})
        finally:
            ctx.close()
            report['page_errors']=errors
            (output/'v17-m03-capture.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
