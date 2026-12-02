"""M03 browser/real isolated HTTP capture evidence; no motor authorization."""
import hashlib
import io
import json
import re
import time
import zipfile
from pathlib import Path
from PIL import Image
from playwright.sync_api import expect

def wait_for_route_callbacks(page,routes,expected=1,timeout_s=1.0):
    """Pump Playwright until synchronous route handlers record requests."""
    deadline=time.monotonic()+timeout_s
    while len(routes)<expected and time.monotonic()<deadline:
        page.wait_for_timeout(10)
    assert len(routes)==expected,routes

def capture_v17_capture(browser,runtime,origin,output,revision):
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    report={'revision':revision,'hardware_enabled':False,'checks':[]}
    assert runtime.status()['hardware_enabled'] is False
    ctx=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True)
    page=ctx.new_page()
    errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
    hidden_scans=[]
    page.on('request',lambda req:hidden_scans.append(req.url) if req.url.endswith('/api/recording/items') else None)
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
    def placement(mode):
        frame='#aiPreviewFrame'
        indicator='#aiRecordingState'
        record='#aiRecordToggle'
        snapshot='#aiSaveSnapshot'
        for w,h,expected in ((1440,900,'rail'),(390,844,'rail'),(1440,900,'rail')):
            page.set_viewport_size({'width':w,'height':h})
            page.evaluate('window.scrollTo(0,0)')
            expect(page.locator(frame)).to_have_attribute('data-v17-capture-placement',expected)
            expect(page.locator(indicator)).to_have_attribute('data-v17-capture-state','active')
            for selector in ('.mdrv-overlay-hud','.mdrv-overlay-meter','.mdrv-overlay-wheel-row'):
                for element in page.locator(frame+' '+selector).all():
                    expect(element).to_be_hidden()
            command=page.locator('#aiOverlayToggle')
            lighting=page.locator('.v17-corridor-lighting[data-corridor-kind="physical"]')
            expect(lighting).to_have_count(1)
            # Stationary actual reference is never animated.
            expect(lighting).to_be_hidden()
            expect(command).to_have_attribute('aria-label', 'Show or hide the confirmed-command corridor; this is not measured motion.')
            initial=command.get_attribute('aria-pressed')
            normal_motion=not page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches || matchMedia('(forced-colors: active)').matches")
            if normal_motion:
                expect(page.locator(record)).to_have_attribute('data-v17-capture-confirmed','active')
                assert page.locator(record).evaluate("""el=>getComputedStyle(el,'::after').animationName==='v17-active-record-glow' &&
                    getComputedStyle(el,'::after').animationDuration==='2.5s' && el.querySelectorAll('.v17-mode-particle').length===0""")
                assert command.evaluate("""el=>{
                    const icon=el.querySelector('.v17-guide-active-trace'),on=el.getAttribute('aria-pressed')==='true';
                    if(!icon)return false;
                    const paths=[...icon.querySelectorAll('path')],nodes=[...icon.querySelectorAll('circle')],halos=[...icon.querySelectorAll('ellipse')];
                    const label=el.querySelector('[data-v17-guide-label]'),energy=el.querySelector('.v17-guide-energy');
                    return label&&label.textContent.endsWith(on?'On':'Off')&&paths.length===6&&nodes.length===3&&halos.length===3&&
                        icon.querySelectorAll('.v17-trace-soft').length===3&&icon.querySelectorAll('.v17-trace-core').length===3&&
                        getComputedStyle(el,'::before').animationName==='none'&&
                        (getComputedStyle(icon).display!=='none')===on&&
                        (!on||paths.every(p=>getComputedStyle(p).animationName==='v17-active-guide-trace'&&getComputedStyle(p).animationDuration==='2.5s')&&
                            nodes.every(n=>getComputedStyle(n).animationName==='v17-active-neural-node')&&
                            halos.every(n=>getComputedStyle(n).animationName==='v17-active-guide-endpoint')&&
                            getComputedStyle(energy).animationName==='v17-active-secondary-core'&&getComputedStyle(el,'::after').animationName==='v17-active-secondary-face');
                }""")
                for mode_button in page.locator('#v17DrivingModeDock [data-drive-mode]').all():
                    expect(mode_button).to_have_attribute('data-v17-light-path-ready','true')
                    assert mode_button.evaluate("""el=>{
                        const a=el.getBoundingClientRect(),lights=[...el.querySelectorAll('.v17-mode-particle')];
                        const rim=el.querySelector('.v17-mode-rim'),rimLights=[...rim.querySelectorAll('.v17-mode-rim-particle')];
                        if(lights.length!==2 || rimLights.length!==2 || [...lights,...rimLights].some(l=>getComputedStyle(l).opacity!=='0') ||
                            getComputedStyle(rim).maskImage==='none' || Math.abs(rim.getBoundingClientRect().width-a.width)>1 ||
                            Math.abs(rimLights[0].getBoundingClientRect().width/lights[0].getBoundingClientRect().width-2/3)>.02)return false;
                        const light=lights[0],other=rimLights[0],old=light.style.offsetDistance,oldRim=other.style.offsetDistance;
                        const points=[0,25,50,75,100].map(p=>{
                            light.style.offsetDistance=p+'%';other.style.offsetDistance=p+'%';
                            const b=light.getBoundingClientRect(),c=other.getBoundingClientRect();
                            return [b.x+b.width/2-a.x,b.y+b.height/2-a.y,Math.hypot(b.x+b.width/2-c.x-c.width/2,b.y+b.height/2-c.y-c.height/2)];
                        });
                        light.style.offsetDistance=old;other.style.offsetDistance=oldRim;
                        return points.every(p=>p[2]<1)&&points.every(([x,y])=>x>=-.5&&x<=a.width+.5&&y>=-.5&&y<=a.height+.5) &&
                            Math.abs(points[0][1]-.5)<1 && Math.abs(points[1][0]-(a.width-.5))<1 &&
                            Math.abs(points[2][1]-(a.height-.5))<1 && Math.abs(points[3][0]-.5)<1 &&
                            Math.hypot(points[0][0]-points[4][0],points[0][1]-points[4][1])<1;
                    }""")
            command.click()
            expect(command).to_have_attribute('aria-pressed','false' if initial=='true' else 'true')
            expect(lighting).to_be_hidden()
            if normal_motion:
                assert command.evaluate("""el=>{
                    const icon=el.querySelector('.v17-guide-active-trace'),on=el.getAttribute('aria-pressed')==='true';
                    if(!icon)return false;
                    const paths=[...icon.querySelectorAll('path')],nodes=[...icon.querySelectorAll('circle')],halos=[...icon.querySelectorAll('ellipse')];
                    const label=el.querySelector('[data-v17-guide-label]'),energy=el.querySelector('.v17-guide-energy');
                    return label&&label.textContent.endsWith(on?'On':'Off')&&paths.length===6&&nodes.length===3&&halos.length===3&&
                        icon.querySelectorAll('.v17-trace-soft').length===3&&icon.querySelectorAll('.v17-trace-core').length===3&&
                        getComputedStyle(el,'::before').animationName==='none'&&
                        (getComputedStyle(icon).display!=='none')===on&&
                        (!on||paths.every(p=>getComputedStyle(p).animationName==='v17-active-guide-trace'&&getComputedStyle(p).animationDuration==='2.5s')&&
                            nodes.every(n=>getComputedStyle(n).animationName==='v17-active-neural-node')&&
                            halos.every(n=>getComputedStyle(n).animationName==='v17-active-guide-endpoint')&&
                            getComputedStyle(energy).animationName==='v17-active-secondary-core'&&getComputedStyle(el,'::after').animationName==='v17-active-secondary-face');
                }""")
            command.click()
            expect(command).to_have_attribute('aria-pressed',initial)
            # Actual startup and repeated label updates must retain the SVG.
            expect(command.locator('.v17-guide-active-trace')).to_have_count(1)
            expect(command.locator('[data-v17-guide-label]')).to_have_count(1)
            prediction=page.get_by_role('button',name='AI prediction only — no motor control')
            assert not runtime._app.config['pisd_services']['ai_drive'].status()['model_ready']
            prediction.click()
            expect(prediction).to_have_attribute('aria-pressed','false')
            expect(prediction).to_have_class(re.compile(r'\bv17-refused-glow\b'))
            expect(prediction).to_have_attribute('aria-busy','false')
            # The responsive header reparents this notice. Verify actual
            # rendered geometry, not merely its visually-hidden class.
            notice=page.locator('#v17ManualPredictionNotice')
            expect(notice).to_contain_text('no AI model deployed')
            expect(notice).to_have_css('clip-path','inset(50%)')
            hidden=notice.evaluate("""el=>{const r=el.getBoundingClientRect();return {width:r.width,height:r.height,overflow:getComputedStyle(el).overflow}}""")
            assert hidden['width']<=1 and hidden['height']<=1 and hidden['overflow']=='hidden',hidden
            expect(prediction).to_have_attribute('title',re.compile('no AI model deployed'))
            report['checks'].append({'case':'prediction_refusal_text_clipped','viewport':[w,h],'geometry':hidden,'accessible_notice':True,'refusal_animation':True})
            expect(prediction.locator('.v17-prediction-icon circle')).to_have_count(4)
            if not page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches || matchMedia('(forced-colors: active)').matches"):
                feedback=prediction.evaluate("""el=>({
                    ripple:getComputedStyle(el,'::after').animationName,
                    duration:getComputedStyle(el,'::after').animationDuration,
                    shake:getComputedStyle(el.querySelector('.v17-prediction-icon')).animationName})""")
                assert feedback=={'ripple':'v17-prediction-double-ripple','duration':'2s','shake':'v17-prediction-shake'},feedback
            expect(page.locator('.v17-manual-prediction-guide')).to_be_hidden()
            page.wait_for_function("""s=>{const f=document.querySelector(s),i=f.querySelector('img'),o=f.querySelector('.mdrv-drive-overlay');
                const a=i.getBoundingClientRect(),b=o.getBoundingClientRect();return a.height>0&&['x','y','width','height'].every(k=>Math.abs(a[k]-b[k])<=2)}""",arg=frame)
            info=page.evaluate("""({frame,indicator,record,snapshot,mode})=>{
                const f=document.querySelector(frame),d=document.querySelector('.v17-capture-dock'),r=document.querySelector(record),s=document.querySelector(snapshot),i=document.querySelector(indicator);
                const rect=e=>{const a=e.getBoundingClientRect();return [a.x,a.y,a.width,a.height]};
                const hit=e=>{const a=e.getBoundingClientRect(),t=document.elementFromPoint(a.x+a.width/2,a.y+a.height/2);return !!t&&e.contains(t)};
                return {frame:rect(f),stage:rect(document.querySelector('#v17CameraStage')),modeDock:rect(document.querySelector('#v17DrivingModeDock')),joystick:rect(document.querySelector('#v17JoystickDock')),dock:rect(d),record:rect(r),snapshot:rect(s),indicator:rect(i),hits:[hit(r),hit(s)],
                    layout:document.querySelector('#v17CameraStage').dataset.v17CaptureLayout,names:[r.getAttribute('aria-label'),s.getAttribute('aria-label')],unique:[document.querySelectorAll(record).length,document.querySelectorAll(snapshot).length],
                    dot:getComputedStyle(i,'::before').content,overflow:document.documentElement.scrollWidth>innerWidth+1,
                    predict:rect(document.querySelector('.v17-predict-button')), readout:d.querySelector('.v17-capture-readout').textContent};
            }""",{'frame':frame,'indicator':indicator,'record':record,'snapshot':snapshot,'mode':mode})
            assert all(x>=44 for key in ('record','snapshot') for x in info[key][2:]),info
            assert info['names']==['Stop recording','Capture snapshot'] and info['unique']==[1,1],info
            assert not info['overflow'] and info['dot'] not in ('none','normal'),info
            # Owner-approved unified dock is stage-relative rather than
            # image/adjacent-rail-relative. Preserve actual containment,
            # hit testing, non-overlap, order and keyboard accessibility.
            f=info['frame'];r=info['record'];s=info['snapshot'];i=info['indicator'];d=info['dock'];stage=info['stage']
            # Floating controls must not reserve a full icon-height strip.
            # Width/height remain tied to the decoded aspect ratio.
            camera_space=page.evaluate("""()=>{const s=document.querySelector('#v17CameraStage'),i=document.querySelector('#aiPreviewFrame img'),c=getComputedStyle(s);return {layout:s.dataset.v17ControlLayout,top:parseFloat(c.paddingTop),edge:parseFloat(c.getPropertyValue('--v17-edge')),bottom:parseFloat(c.paddingBottom),width:s.clientWidth-parseFloat(c.paddingLeft)-parseFloat(c.paddingRight),height:s.clientHeight-parseFloat(c.paddingTop)-parseFloat(c.paddingBottom),image:[i.clientWidth,i.clientHeight],ratio:i.naturalWidth/i.naturalHeight}}""")
            assert camera_space['top']<=camera_space['edge']+1,camera_space
            desired=camera_space['width'] if camera_space['layout']=='flow' else min(camera_space['width'],camera_space['height']*camera_space['ratio'])
            assert camera_space['image'][0]>=desired-4,camera_space
            report['checks'].append({'case':'maximized_live_frame','viewport':[w,h],'geometry':camera_space})
            def overlaps(a,b):
                return min(a[0]+a[2],b[0]+b[2])>max(a[0],b[0])+1 and min(a[1]+a[3],b[1]+b[3])>max(a[1],b[1])+1
            # Match the approved responsive dock: horizontal in the
            # narrow stage, vertical in the wide stage. Both retain order,
            # non-overlap, full hit targets and the same keyboard sequence.
            assert info['layout'] in ('horizontal','vertical'),info
            if info['layout']=='horizontal':
                assert abs(r[1]-s[1])<=1 and s[0]>=r[0]+r[2],info
            else:
                assert abs(r[0]-s[0])<=1 and s[1]>=r[1]+r[3],info
            assert not overlaps(r,s),info
            for button in (r,s):
                assert button[0]>=d[0]-1 and button[1]>=d[1]-1 and button[0]+button[2]<=d[0]+d[2]+1 and button[1]+button[3]<=d[1]+d[3]+1,info
            assert d[0]>=stage[0]-1 and d[1]>=stage[1]-1 and d[0]+d[2]<=stage[0]+stage[2]+1 and d[1]+d[3]<=stage[1]+stage[3]+1,info
            assert not overlaps(d,info['modeDock']) and not overlaps(d,info['joystick']),info
            assert i[0]>f[0]+f[2]/2 and i[1]<f[1]+50,info
            assert all(info['hits']),info
            page.locator(record).focus()
            page.keyboard.press('Tab')
            expect(page.locator(snapshot)).to_be_focused()
            assert status()['running']
            neutral()
            report['checks'].append({'case':'capture_placement','mode':mode,'viewport':[w,h],'placement':expected,'geometry':info,**screenshot(f'v17-m03-placement-{mode}-{w}-{len(report["checks"])}.png')})
        page.evaluate('window.scrollTo(0,0)')
    try:
        assert not status()['running']
        page.goto(origin+'/drive?mode=manual',wait_until='domcontentloaded')
        expect(page.locator('#aiLive')).to_have_count(0)
        expect(page.locator('#aiPreviewFrame')).to_have_attribute('data-preview-mode','live',timeout=15000)
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','off')
        held=[]
        page.route('**/api/recording/start',lambda route:held.append(route))
        page.locator('#aiRecordToggle').click()
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','pending')
        assert page.locator('#aiRecordingState').evaluate("(el)=>getComputedStyle(el).clipPath!=='none' && el.getBoundingClientRect().height<=1")
        wait_for_route_callbacks(page,held)
        assert len(held)==1
        held.pop().fulfill(status=503,content_type='application/json',body=json.dumps({'ok':False,'code':'PISD-REC-002','message':'Synthetic capture failure.'}))
        page.unroute('**/api/recording/start')
        expect(page.locator('#aiRecordingNotice')).to_contain_text('not confirmed',timeout=15000)
        expect(page.locator('#aiRecordingNotice')).to_have_attribute('data-state','error')
        assert page.locator('#aiRecordingNotice').evaluate("(el)=>getComputedStyle(el).clipPath==='none' && el.getBoundingClientRect().height>1")
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','off',timeout=15000)
        report['checks'].append({'case':'capture_pending_error_recovery'})
        page.locator('#aiRecordToggle').click()
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','active',timeout=15000)
        expect(page.locator('#aiRecordingNotice')).to_have_attribute('data-state','ok')
        assert page.locator('#aiRecordingNotice').evaluate("(el)=>getComputedStyle(el).clipPath!=='none' && el.getBoundingClientRect().height<=1")
        expect(page.locator('#aiRecordingNotice')).to_contain_text('Recording start acknowledged.')
        state=status();sid=state['active_session']['session_id']
        page.wait_for_function("/REC [0-9]+:[0-9]{2}/.test(document.querySelector('#aiRecordingState').textContent) && document.querySelector('#aiRecordingState').textContent !== 'REC 00:00'",timeout=15000)
        placement('manual')
        report['checks'].append({'case':'manual_start','session_id':sid,**screenshot('v17-m03-manual.png')})
        # A lost read cannot retain a confirmed active indicator; no new mutation.
        def lost(route): route.abort()
        page.route('**/api/ai/status',lost)
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','unknown',timeout=15000)
        expect(page.locator('#aiRecordToggle')).to_be_disabled()
        assert status()['running']
        page.unroute('**/api/ai/status',lost)
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','active',timeout=15000)
        report['checks'].append({'case':'unverified_then_recovered'})
        page.locator('#aiStopAll').click()
        assert status()['running']; neutral()
        expect(page.locator('body')).to_have_attribute('data-pisd-v17-transition','confirmed')
        page.goto(origin+'/drive?mode=ai',wait_until='domcontentloaded')
        expect(page.locator('body')).to_have_attribute('data-pisd-v17','ai',timeout=20000)
        expect(page.locator('body')).to_have_attribute('data-v17-unified','true')
        expect(page.locator("#v17DrivingModeDock [aria-pressed='true']")).to_have_count(0)
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','active',timeout=15000)
        assert status()['active_session']['session_id']==sid
        snapshot=page.locator('#aiSaveSnapshot')
        report['checks'].append({'case':'snapshot_idle',**screenshot('v17-m03-snapshot-idle.png')})
        held=[]
        page.route('**/api/recording/capture',lambda route:held.append(route))
        snapshot.click()
        expect(snapshot).to_have_attribute('aria-busy','true')
        expect(snapshot).to_be_disabled()
        expect(snapshot).not_to_have_attribute('data-v17-snapshot-success','true')
        expect(snapshot).not_to_have_attribute('data-v17-snapshot-failure','true')
        wait_for_route_callbacks(page,held)
        assert snapshot.evaluate("(el)=>getComputedStyle(el,'::after').animationName==='v17-request-spin'")
        report['checks'].append({'case':'snapshot_pending',**screenshot('v17-m03-snapshot-pending.png')})
        held.pop().fulfill(status=503,content_type='application/json',body=json.dumps({'ok':False,'code':'PISD-REC-002','message':'Synthetic snapshot failure.'}))
        page.unroute('**/api/recording/capture')
        expect(snapshot).to_have_attribute('data-v17-snapshot-failure','true',timeout=15000)
        expect(snapshot).to_have_attribute('aria-label','Snapshot not confirmed')
        expect(snapshot).not_to_have_attribute('data-v17-snapshot-success','true')
        assert snapshot.evaluate("""el=>{
            const warning=getComputedStyle(el.querySelector('.v17-snapshot-warning'));
            const ring=getComputedStyle(el.querySelector('.v17-snapshot-ring'));
            return warning.animationName==='v17-snapshot-shake' && ring.animationName==='v17-snapshot-double-pulse'
                && warning.animationDuration==='0.9s' && ring.animationDuration==='0.9s';
        }""")
        report['checks'].append({'case':'snapshot_failure',**screenshot('v17-m03-snapshot-failure.png')})
        expect(page.locator('#aiRecordingNotice')).to_contain_text('Snapshot not confirmed',timeout=15000)
        expect(page.locator('#aiRecordingNotice')).to_have_attribute('data-state','error')
        expect(snapshot).not_to_have_attribute('data-v17-snapshot-failure','true',timeout=3000)
        expect(snapshot).to_be_enabled(timeout=15000)
        assert status()['active_session']['session_id']==sid
        # Real backend save after failure; no synthetic success response.
        before=snapshot.bounding_box()
        snapshot.click()
        expect(snapshot).to_have_attribute('data-v17-snapshot-success','true',timeout=15000)
        expect(snapshot).to_have_attribute('aria-label','Snapshot saved')
        motion=snapshot.evaluate("""el=>{
            const names=['check','wave','rays','surface','ring'];
            const effects=names.map(n=>{const x=el.querySelector('.v17-snapshot-'+n),s=getComputedStyle(x);
              return [s.animationName,s.animationDuration,s.pointerEvents]});
            return {effects,shutter:getComputedStyle(el,'::before').animationName,transform:getComputedStyle(el).transform};
        }""")
        assert motion=={'effects':[['v17-snapshot-'+n,'0.8s','none'] for n in ('check','wave','burst','surface','ring')],
                        'shutter':'v17-snapshot-shutter','transform':'none'},motion
        after=snapshot.bounding_box()
        assert before and after and all(abs(before[k]-after[k])<=1 for k in ('width','height')),(before,after)
        report['checks'].append({'case':'snapshot_success_animation','motion':motion,**screenshot('v17-m03-snapshot-success.png')})
        expect(page.locator('#aiRecordingNotice')).to_contain_text('Snapshot saved:',timeout=15000)
        expect(page.locator('#aiRecordingNotice')).to_have_attribute('data-state','ok')
        assert page.locator('#aiRecordingNotice').evaluate("(el)=>getComputedStyle(el).clipPath!=='none' && el.getBoundingClientRect().height<=1")
        expect(snapshot).to_have_attribute('aria-label','Capture snapshot',timeout=2000)
        expect(snapshot).not_to_have_attribute('data-v17-snapshot-success','true')
        expect(snapshot).to_be_enabled()
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','active',timeout=15000)
        assert status()['active_session']['session_id']==sid
        report['checks'].append({'case':'snapshot_success_label_and_restore','session_id':sid,'recording_retained':True})
        neutral()
        placement('ai')
        report['checks'].append({'case':'stop_and_mode_transition_preserve_recording',**screenshot('v17-m03-ai.png')})
        page.locator('#aiRecordToggle').click()
        expect(page.locator('#aiRecordingState')).to_have_attribute('data-v17-capture-state','off',timeout=15000)
        state=status();assert not state['running'] and not state['active_session']
        folders=api.get(origin+'/api/recording/items').json()['collections']['recordings']
        item=next(x for x in folders if x['id'].endswith(sid))
        root=Path(state['root_dir'])
        folder=Path(item['path'])
        relative=folder.relative_to(root)
        assert len(relative.parts)==2 and relative.parts[1]==sid and root.name=='recordings',item
        assert re.fullmatch(r'\d{4}-\d{2}-\d{2}',relative.parts[0]),relative
        assert (folder/'frames').is_dir() and all((folder/n).is_file() for n in ('manifest.json','records.jsonl','labels.jsonl'))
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
            for name in z.namelist():
                if not name.endswith('/'):
                    assert z.read(name)==(folder/name.split('/',1)[1]).read_bytes(),name
            saved_physical=api.get(origin+'/api/settings').json()['settings']['manual_drive']['physical_overlay']
            assert manifest['overlay_settings']['physical_overlay']==saved_physical
            for row in rows:
                assert row['control_label_source']=='manual_command'
                assert row['steering']==0 and row['throttle']==0
                assert row['overlay_settings']['physical_overlay']==saved_physical
                with Image.open(io.BytesIO(z.read(prefix+'/'+row['frame']))) as im: im.verify()
        report['checks'].append({'case':'finalised_zip','frames':len(rows),'file':p.name,'sha256':hashlib.sha256(data).hexdigest()})
        # Create a snapshot in the cockpit, then use the V17 Settings > Saved Data
        # controls for the shared recording-library filter/download/delete flow.
        page.emulate_media(reduced_motion='reduce')
        snapshot=page.locator('#aiSaveSnapshot')
        snapshot.click()
        expect(snapshot).to_have_attribute('data-v17-snapshot-success','true',timeout=15000)
        assert snapshot.evaluate("""el=>{
            const s=getComputedStyle(el.querySelector('.v17-snapshot-check'));
            return s.animationName==='none' && s.opacity==='1'
                && getComputedStyle(el.querySelector('.v17-snapshot-wave')).display==='none'
                && getComputedStyle(el,'::before').opacity==='0';
        }""")
        report['checks'].append({'case':'snapshot_reduced_motion',**screenshot('v17-m03-snapshot-reduced.png')})
        expect(snapshot).to_have_attribute('aria-label','Capture snapshot',timeout=3000)
        page.emulate_media(reduced_motion='no-preference')
        expect(page.locator('#aiRecordingNotice')).to_contain_text('Snapshot saved:',timeout=15000)
        expect(page.locator('#aiRecordingNotice')).to_have_attribute('data-state','ok')
        assert page.locator('#aiRecordingNotice').evaluate("(el)=>getComputedStyle(el).clipPath!=='none' && el.getBoundingClientRect().height<=1")
        expect(page.locator('#aiRecordingNotice')).to_contain_text('Snapshot saved:')
        assert not hidden_scans, hidden_scans
        report['checks'].append({'case':'no_hidden_classic_inventory_scan','requests':len(hidden_scans)})
        with page.expect_response(lambda r:r.url.endswith('/api/recording/items?view=catalog'),timeout=15000) as catalog_response:
            page.get_by_role('link',name='Saved recordings and snapshots').click()
        assert catalog_response.value.ok and catalog_response.value.json()['catalog_only'] is True
        expect(page.locator('#v17SettingsStatus')).to_contain_text('Saved settings loaded.',timeout=15000)
        expect(page.locator('#v17FilesPanel')).to_be_visible()
        inventory=api.get(origin+'/api/recording/items').json()
        expect(page.locator('#v17FileRoot')).to_have_text(inventory['root_dir'],timeout=15000)
        expect(page.locator('#v17FileCounts')).to_have_text(f"{len(inventory['collections']['recordings'])} recordings · {len(inventory['collections']['snapshots'])} snapshot folders")
        latest=inventory['last_saved_collection']
        assert latest and latest['kind']=='snapshot',inventory
        saved=next(x for x in inventory['collections']['snapshots'] if x['id']==latest['id'])
        saved_folder=Path(saved['path'])
        rel=saved_folder.relative_to(root)
        assert len(rel.parts)==2 and rel.parts[0]=='single_captures' and re.fullmatch(r'\d{4}-\d{2}-\d{2}',rel.parts[1]),saved
        assert any((saved_folder/'frames').glob('*.jpg'))
        report['checks'].append({'case':'approved_storage_layout','recording_id':relative.as_posix(),'snapshot_id':rel.as_posix(),'root':str(root),'zip_matches_files':True})
        expect(page.locator('#v17FileKind')).to_have_value('snapshot',timeout=15000)
        expect(page.locator('#v17FileSelect')).to_have_value(latest['id'])
        expect(page.locator('#v17FileSummarySize')).not_to_have_text('Not scanned',timeout=15000)
        page.get_by_role('navigation',name='Settings categories').get_by_role('button',name='Saved Data',exact=True).click()
        expect(page.locator('#v17FilesPanel')).to_be_visible()
        # Exercise the existing saved-data UI, not merely the download API.
        page.locator('#v17RefreshFiles').click()
        expect(page.locator('#v17FileSelect')).to_have_value(latest['id'],timeout=15000)
        expect(page.locator('#v17DownloadZip')).to_be_enabled(timeout=15000)
        report['checks'].append({'case':'latest_snapshot_discovery','collection':latest,'initial_selected':True,'refresh_preserved':True,'download_enabled':True})
        page.locator('#v17FileKind').select_option('recording')
        expect(page.locator('#v17FileSelect option[value="'+item['id']+'"]')).to_have_count(1,timeout=15000)
        page.locator('#v17FileSelect').select_option(item['id'])
        expect(page.locator('#v17DownloadZip')).to_be_enabled()
        with page.expect_download(timeout=15000) as event:
            page.locator('#v17DownloadZip').click()
        downloaded=output/'v17-m03-browser-download.zip'
        event.value.save_as(str(downloaded))
        with zipfile.ZipFile(downloaded) as a, zipfile.ZipFile(io.BytesIO(data)) as b:
            assert a.testzip() is None
            assert {n:hashlib.sha256(a.read(n)).hexdigest() for n in a.namelist()}=={n:hashlib.sha256(b.read(n)).hexdigest() for n in b.namelist()}
        page.locator('#v17FileKind').select_option('snapshot')
        page.locator('#v17RefreshFiles').click()
        expect(page.locator('#v17FileSelect option').first).not_to_have_attribute('value','',timeout=15000)
        expect(page.locator('#v17DownloadZip')).to_be_enabled()
        with page.expect_download(timeout=15000) as snapshot_event:
            page.locator('#v17DownloadZip').click()
        snapshot_zip=output/'v17-m03-snapshot-download.zip'
        snapshot_event.value.save_as(str(snapshot_zip))
        with zipfile.ZipFile(snapshot_zip) as archive:
            assert archive.testzip() is None
            images=[n for n in archive.namelist() if n.endswith('.jpg')]
            assert images, 'Snapshot archive contained no JPEG files'
            for name in images:
                with Image.open(io.BytesIO(archive.read(name))) as im: im.verify()
        report['checks'].append({'case':'snapshot_browser_zip','file':snapshot_zip.name,'sha256':hashlib.sha256(snapshot_zip.read_bytes()).hexdigest()})
        page.locator('#v17FileKind').select_option('recording')
        page.locator('#v17FileSelect').select_option(item['id'])
        expect(page.locator('#v17DeleteFolder')).to_be_enabled()
        page.locator('#v17DeleteFolder').click()
        confirm=page.get_by_role('group',name='Confirm destructive action')
        expect(confirm).to_contain_text(item['id'])
        confirm.get_by_role('button',name='Cancel').click()
        assert any(x['id']==item['id'] for x in api.get(origin+'/api/recording/items').json()['collections']['recordings'])
        page.locator('#v17DeleteFolder').click()
        with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/api/recording/delete')) as response:
            confirm.get_by_role('button',name='Delete permanently').click()
        assert response.value.ok and response.value.json()['ok']
        expect(page.locator('#v17FileSelect option[value="'+item['id']+'"]')).to_have_count(0,timeout=15000)
        report['checks'].append({'case':'saved_data_ui_download_filter_cancel_confirm_delete','file':downloaded.name,'sha256':hashlib.sha256(downloaded.read_bytes()).hexdigest()})
        neutral(); assert not errors,errors
    finally:
        try:
            if status()['active_session']: api.post(origin+'/api/recording/stop',data={})
            api.post(origin+'/api/control/stop',data={})
        finally:
            ctx.close()
            report['page_errors']=errors
            (output/'v17-m03-capture.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
