const {test}=require('node:test');
const assert=require('node:assert/strict');
require('../pisd/web/static/js/recording_reader.js');
const {createCaptureState,createRecordingGate}=globalThis.PiSDRecordingReader;
const active={running:true,active_session:{session_id:'r1'},elapsed_seconds:65.8};
const off={running:false,active_session:{}};
test('backend-only elapsed, no optimistic start or stale red indicator',()=>{
  const s=createCaptureState();
  assert.equal(s.view().phase,'unknown'); assert.equal(s.can('start'),false);
  s.observe(off); assert.equal(s.begin('start'),true);
  assert.equal(s.view().phase,'pending'); assert.equal(s.begin('snapshot'),false);
  s.observe(active); assert.equal(s.view().phase,'pending'); s.finish();
  assert.equal(s.view().text,'REC 01:05'); assert.equal(s.needsStop(),true);
  s.unverified(); assert.equal(s.view().phase,'unknown'); assert.equal(s.can('stop'),false);
  s.observe(active); assert.equal(s.view().phase,'active');
});
test('failed finalisation is not idle or saved; allow stop retry, not capture',()=>{
  const s=createCaptureState(); s.observe({...active,running:false,finalising:true});
  assert.equal(s.view().phase,'finalising'); assert.equal(s.can('snapshot'),false);
  assert.equal(s.needsStop(),true); assert.equal(s.begin('stop'),true);
  s.observe(off); s.finish(); assert.equal(s.view().phase,'off');
  s.observe({running:true}); assert.equal(s.view().phase,'unknown');
});
test('old status replies cannot overwrite a newer mutation',()=>{
  const g=createRecordingGate(); const old=g.read(); assert.equal(g.begin(),true);
  assert.equal(g.accept(old),false); const during=g.read(); g.finish();
  assert.equal(g.accept(during),false); assert.equal(g.accept(g.read()),true);
});