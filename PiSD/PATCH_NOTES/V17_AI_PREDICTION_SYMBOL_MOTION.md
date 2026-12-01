# V17 reviewed AI prediction symbol and animations — candidate checkpoint

Date: 2026-12-01. Owner: "review done, update it". Scope: only existing unified cockpit AI prediction button (V17-D05/D06/D09; BR-D09/D12). No merge, physical test, release promotion, or deployment authorized. Base main 7278955535e600eb555fcc1ba8827e363105cec8, tree 4125f1cf4321920d54a27b147cb3c350ed2201f2; no open PRs at baseline inspection. PiSD 1.0.0 candidate unchanged. Baseline workflow metadata: 46569767447 regression, 46569767452 browser acceptance, 46569767459 AI/replay, 46569767477 cross-platform browser diagnostics all success on base; not evidence for this candidate.

## Owner design
B2 taller organic left brain, F1 folds, P4 exposed right circuit, N2 four solid terminals radius 4, stroke 3.5, proportions 100%, 56% glyph ratio and zero horizontal offset; no central chip. Rounded finishing and clean junctions retained from restored preview (temporary defaults, not separately selected).
- Hover brightness 1.6 and press glyph scale .8/opacity .5, 230ms.
- Actual outstanding initial visual prediction: circuit signal and orbit ring, 2s loop (existing 1500ms request timeout unchanged).
- First validated prediction: trace plus outward ring, 1s once.
- Explicit off from confirmed prediction: reverse trace plus inward ring, 1s once; controller stops immediately.
- Refusal: red, icon-only shake and double warning ripple/glow, 2s once per refusal. Existing refusal class and cancellation retained.
- Stable confirmed state remains amber; no repeated confirmation from periodic samples. Pending is neutral with amber signal; aria-busy adds truthful pending cue while existing pressed intent semantics remain unchanged. Reduced motion and forced-colors preserve static feedback.
- No new polling, request, controller, model, calibration, motor, recording, settings or version change. STOP, generation fence, abort, freshness, authority and existing route preserved. Shared PiSD assets are used by emulator; no copied emulator UI.

## Changed files
- PiSD/pisd/web/static/js/v17_cockpit.js
- PiSD/pisd/web/static/css/v17_cockpit_shell.css
- PiSD/scripts/test_v17_prediction_refusal.cjs
- this note

## Status
Implementation candidate; integration and software qualification NOT RUN at commit preparation. Local git clone blocked by DNS. Source inspected through GitHub connector; exact-context transformations and focused fixture assertions added; no local browser/emulator, before/after actual screenshots, artifact inspection or physical test performed. The preview review is authorization to implement, not actual deployed browser visual acceptance. Original V17 D01–D10 denominator and existing evidence unchanged. Relevant notes inspected: V17_ACTION_AUTHORIZATION_OWNER_CORRECTION, V17_DC5_DESIGN_EVIDENCE_INDEX, V17_DC3_MINIMAL_HUD_CAPTURE_GUIDES, V17_RETIRED_OVERLAY_METERS_CLEANUP. Next: exact candidate CI, actual responsive emulator imagery and real confirmed/pending/refused/retry/STOP journeys; inspect artifacts and resolve actual failures before requesting merge. No new version allocated.

## Added integrated verification coverage

Extend the registered AI/replay scenario and M03 capture probe to assert exact SVG identity, four terminals, realized minimum hit geometry, 56% glyph ratio/centering, removal of old masked glyph, confirmation and no repeat on subsequent genuine samples, explicit-off and STOP motion states, pending accessibility and refusal animation identity/duration. All prior assertions retained. These tests are authored, not locally executed; exact candidate CI and actual image inspection remain pending.
