'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const css = fs.readFileSync(path.join(__dirname,'../piserver/web/static/styles.css'),'utf8');
const html = fs.readFileSync(path.join(__dirname,'../piserver/web/templates/index.html'),'utf8');
const ver = fs.readFileSync(path.join(__dirname,'../piserver/app.py'),'utf8');
const capture = fs.readFileSync(path.join(__dirname,'capture_responsive_r36.py'),'utf8');
let n=0;function test(name,fn){fn();n++;process.stdout.write('PASS '+name+'\n');}
test('existing dock square pad geometry preserved',()=>assert.equal(css.includes('.joystick-area {')&&css.includes('aspect-ratio: 1 / 1'),true));
test('R35 manual keyboard focus kept',()=>assert.equal(html.includes('id="joystickArea"')&&html.includes('tabindex="0"'),true));
test('emergency stop remains a real button',()=>assert.equal(html.includes('id="estopToggle"'),true));
test('status and Save controls still exist',()=>assert.equal(html.includes('id="saveRuntimeBtn"')&&html.includes('id="saveStyleSettingsBtn"'),true));
test('phone dialog width is viewport-bounded',()=>assert.equal(css.includes('.style-modal-card {\n    width: calc(100vw - 16px)'),true));
test('dialog body has explicit scroll region',()=>assert.equal(css.includes('.style-modal-body {\n    min-height: 0;'),true));
test('Save footer remains visible while body scrolls',()=>assert.equal(css.includes('.style-modal-head, .style-modal-foot {')&&css.includes('flex: 0 0 auto'),true));
test('action labels wrap on narrow screens',()=>assert.equal(css.includes('.estop-toggle,')&&css.includes('overflow-wrap: anywhere'),true));
test('resizable square pad not overwritten at mobile',()=>assert.equal(!css.includes('.joystick-area {\n    aspect-ratio: auto'),true));
test('screenshot runner records required four widths',()=>assert.equal(capture.includes('WIDTHS = (390, 768, 1024, 1440)'),true));
test('screenshot runner does not press motor buttons',()=>assert.equal(!capture.includes('click("#estopToggle")')&&capture.includes('non-mutating presentation dialogs'),true));
test('version is 0_4_22 or later in an authorized version family',()=>{const m=ver.match(/APP_VERSION\s*=\s*"(0_4|1_0|1_1|1_2)_(\d+)"/);assert.ok(m&&((m[1]==='1_0'||m[1]==='1_1'||m[1]==='1_2')||Number(m[2])>=22));});
test('stacked STOP overrides theme sizing without changing its handler',()=>{
  assert.match(css,/#workspace #estopToggle\s*\{[^}]*min-height: 44px !important;[^}]*min-width: 44px !important;[^}]*transform: none !important;/);
});
test('extracted operator format preserves display contract and script order',()=>{
  const m=require('../piserver/web/static/operator_format.js');
  assert.equal(m.normalizeHexColor(' #AbC '),'#aabbcc');
  assert.equal(m.normalizeHexColor('bad','#123456'),'#123456');
  assert.equal(m.hexToRgbTriplet('#abc'),'170, 187, 204');
  assert.equal(m.parseNumericStyleValue('-2.5px'),-2.5);
  assert.equal(m.parseNumericStyleValue('none',8),8);
  assert.equal(m.shortLastSaveLabel('C:\\private\\frame.jpg'),'frame.jpg');
  assert.equal(m.shortLastSaveLabel(''),'none');
  assert.equal(m.shortLastSaveLabel('abcdefghijklmnopqrstuvwxyz'),'abcdefghijklmnopqrstu…');
  assert.equal(m.formatElapsed(61.9),'01:01');
  assert.equal(m.formatElapsed(-1),'00:00');
  assert.equal(m.formatDateTime(null),'--');
  assert.equal(m.formatDateTime('invalid'),'invalid');
  assert.equal(m.formatDateTime('2026-01-01T00:00:00Z'),new Date('2026-01-01T00:00:00Z').toLocaleString());
  assert.ok(html.indexOf("filename='operator_format.js'")<html.indexOf("filename='app.js'"));
});
test('style dialog actions retain touch target size in stacked mode',()=>{
  const rule=css.match(/:is\(#saveStyleSettingsBtn, #resetStyleSettingsBtn, #closeStyleSettingsBtn\)\s*\{([^}]+)\}/);
  assert.ok(rule);
  assert.match(rule[1],/min-height:\s*44px !important/);
  assert.match(rule[1],/min-width:\s*44px !important/);
  assert.match(rule[1],/transform:\s*none !important/);
});
console.log(n+'/15 PiServer R36 responsive checks passed');
