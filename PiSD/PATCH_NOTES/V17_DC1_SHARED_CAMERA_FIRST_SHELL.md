# V17-DC1 shared camera-first shell — 2026-11-30

Status: initial shell source commit `0b7a35c18df77d2dc74e17d848a56ac8072b8ccc`; navigation-safety follow-ups are based on `a307d440b4e921b71f2b6a3d4522d091bd1d99fc`, `7d74f197ecbc50eec475c3694ee8d13eb9be4c11`, and `5864cb5ba282b9d5512340d6ccef9129f314c9c2`. Exact-head CI and PR review for the latest focused probe remain pending. DC0 visual baseline is complete. DC2–DC5 and D01–D10 design acceptance remain open. PiSD version remains `1.0.0`; no release, hardware acceptance, deployment, or production cutover is claimed.

## Request and cause

Implement the first approved V17 cockpit completion part on top of the merged DC0 emulator baseline, then submit and merge it before starting the next part. The prior V17 routes rendered long, stacked controller pages, included Classic in the primary mode selector, and forced scrolling to reach controls. Preserve the current controller/runtime contracts while giving Manual and AI the same camera-first surface.

## Files changed

- `PiSD/pisd/web/templates/v17_cockpit.html`
- `PiSD/pisd/web/templates/v17_cockpit_navigation.html`
- `PiSD/pisd/web/templates/v17_manual_controller.html` (new)
- `PiSD/pisd/web/templates/v17_ai_controller.html` (new)
- `PiSD/pisd/web/templates/v17_settings.html`
- `PiSD/pisd/web/static/css/v17_cockpit_shell.css` (new)
- `PiSD/pisd/web/static/js/v17_cockpit.js`
- `PiSD/pisd/web/static/js/ai_mode.js`
- `PiSD_Emulator/scripts/v17_shell_probe.py`
- `PiSD_Emulator/scripts/v17_m01_comparison.py`
- `docs/roadmaps/PiSD_V17_Cockpit_Design_Completion_Plan.md`
- `PiSD/PATCH_NOTES/evidence/v17-dc/before/` and `after-shell/` screenshot evidence and manifests
- This checkpoint note

## Behavior changed

- Both V17 routes now use a shared viewport-height camera stage with the original decoded image and overlay nodes retained. The intrinsic image stays `object-fit: contain`; the shell uses scoped Graphite tokens, responsive layout, light-theme support, keyboard focus indication, and reduced-motion handling.
- The primary mode selector contains Manual and AI only. One contextual Settings link sits in the common header. Classic Manual Drive and Classic AI Mode remain available from Settings > Diagnostics.
- Existing manual and AI controller markup is extracted into mode-specific partials. The original joystick/pad, live-camera, recording, screenshot, guide, readiness, and authority controls are relocated as original DOM nodes; IDs, event bindings, existing controller scripts, API services, and guarded transition ownership are preserved. No node is cloned and no second motion handler is added.
- AI Start, Stop, camera preview, re-arm, and motor-consent controls are shown according to current model, live camera/frame, visibility, safety latch, and readiness state. The original authorization and STOP transition guard remains in force; the confirmation checkbox must still be explicitly selected before Start AI drive.
- The manual raw-prediction visibility preference is independent from the confirmed-command guide toggle.
- The emulator shell probe now checks the two-mode navigation, moved joystick, Settings diagnostics fallback, retained controller IDs, Classic routes, and guarded STOP acknowledgement. The matched comparison probe now checks no document scrolling on V17 and the two-link mode contract.
- Existing evidence captures use the local virtual camera with hardware disabled. The committed manifest revision and remaining rebinding requirement are stated below.

## Verification performed

- `python -m compileall -q PiSD/pisd PiSD_Emulator` — passed.
- `node --check PiSD/pisd/web/static/js/v17_cockpit.js` — passed.
- `node --check PiSD/pisd/web/static/js/ai_mode.js` — passed.
- `PiSD_Emulator/scripts/test_emulator.py` — 15 tests passed.
- Live `capture_v17_shell` probe — passed Manual and AI at 1440x900 and 390x844, Settings > Diagnostics Classic fallback, both Classic routes, same-generation emulator iframe transition, failed neutral acknowledgement and acknowledged retry, virtual neutral, and hardware-disabled authority checks.
- Live candidate browser capture — eight Manual/AI screenshots at 1440x900, 1024x768, 390x844, and 844x390. Checks passed for image decode/contain fit, image/overlay alignment within 2 CSS px, no page scroll, 44px STOP and joystick targets, two mode links, one Settings link, no Classic selector entry, and no browser JavaScript errors.
- `git diff --check` — passed.
- Integrator exact full browser suite on `7d74f197ecbc50eec475c3694ee8d13eb9be4c11` passed in 347.371s before the active-output primary Settings probe was added. Exact full CI for the latest probe follow-up remains pending.

## Evidence and limits

- Before screenshots and metrics: `PiSD/PATCH_NOTES/evidence/v17-dc/before/manifest.json`, captured from `409606bae662e40c3e121334faf818033daa86f9`.
- The committed after-shell manifest records source revision `0b7a35c18df77d2dc74e17d848a56ac8072b8ccc`; it predates later DC1 changes and does not bind to the current candidate. Refresh its revision and screenshot hashes against the final integrated candidate before review.
- The camera stage is smaller at 844x390 because the short viewport reserves space for the header, camera actions, and joystick. Keep this responsive tradeoff visible for the later design review.
- The original detailed controller/HUD and advanced settings markup remain in the per-mode partials; this checkpoint does not complete the minimal HUD, full settings redesign, integrated joystick/authority workflow, or the remaining D01–D10 review.
- No hardware motor output, physical measurement, release qualification, version promotion, production deployment, or owner visual acceptance was performed.

## Non-primary navigation safety follow-up — based on `a307d440b4e921b71f2b6a3d4522d091bd1d99fc`

The original click-only STOP guards did not cover middle-click, context-menu, link dragging, or modified-click navigation. These browser gestures can open a route outside the normal STOP acknowledgement flow. Preserve normal click and keyboard activation, and give an accessible status message when an alternate gesture is blocked.

### Files changed

- `PiSD/pisd/web/static/js/v17_cockpit.js`: block auxiliary, context-menu, drag, and modified-click navigation on guarded mode/Home/Settings links.
- `PiSD/pisd/web/static/js/v17_settings.js`: apply the same block to links that require the Classic STOP transition.
- `PiSD/pisd/web/templates/v17_settings.html`: mark Classic Manual, Classic AI, Classic settings, and Motor tuning destinations for the STOP transition.
- `PiSD_Emulator/scripts/v17_shell_probe.py`: add hardware-disabled active-output navigation probes; retain failed-ack and acknowledged retry cases.
- This checkpoint note.

### Behavior and verification

- The normal unmodified primary click still waits for backend STOP confirmation and neutral/idle acknowledgement before navigation. Keyboard link activation uses that same path.
- Middle-click, Ctrl/Command/Shift/Alt-click, context-menu open, and drag-start are blocked on guarded links. The live status area explains that a normal click is required.
- With virtual output active, the emulator probe verified that middle-click on Settings, Classic Manual, Classic AI, Classic settings, and Motor tuning left the page in place and kept the virtual command active. It also verified `contextmenu.defaultPrevented`, blocked drag-start, and preserved failed-STOP blocking plus successful Manual/AI retry acknowledgements. Primary clicks to Classic settings and Motor tuning issued STOP and reached their original routes.
- Focused probe executed in an in-process Chromium + `PiSDRuntime` harness with `hardware_enabled=false`; all 11 cases passed. `node --check` passed for `v17_cockpit.js` and `v17_settings.js`; Python compilation and `git diff --check` passed.
- The predecessor full browser suite on `a307d44` completed before this follow-up. Exact full CI for the follow-up candidate remains pending.

### Limits

- A second Settings page is direct-loaded only as a fixture for outbound gesture checks while another page holds virtual output. The probe does not cover typed/direct URL navigation or global cross-tab transition coordination.
- This follow-up adds no hardware, release, or physical-motion claims. The after-shell screenshot manifest still needs to be rebound to the final integrated candidate.

## Active-output primary Settings transition probe — based on `7d74f197ecbc50eec475c3694ee8d13eb9be4c11`

Added the missing ordinary Settings-link transition case without changing production code or the existing alternate-gesture and STOP failure/retry coverage.

- Re-enter Manual V17, explicitly claim motor authority, and produce active virtual output using fresh keyboard input.
- Capture the Settings navigation's `POST /api/control/stop` response in a route handler before navigation. Record the page URL while the response is held; after fulfilling it, assert that the recorded URL was still Manual, the HTTP response succeeded, and the payload confirmed neutral/idle before requiring the destination `/settings?layout=v17&return=manual`.
- The hardware-disabled focused Chromium + `PiSDRuntime` probe passed all 12 cases, including the new `manual_active_primary_settings_confirmed_ack` case. The previous 11 alternate-gesture, Classic destination, and failed-ack/retry cases remain in the probe unchanged.
- This is a probe-only update; the exact full browser suite on the resulting follow-up head remains pending. Typed/direct URL navigation and global cross-tab coordination are not covered.

### STOP response capture correction — based on `5864cb5ba282b9d5512340d6ccef9129f314c9c2`

The integrated full browser attempt at `5864cb5ba282b9d5512340d6ccef9129f314c9c2` failed in the probe when Chromium released the response body after Settings navigation. The backend STOP returned HTTP 200 and Settings loaded; this was a probe ordering failure, not a production STOP failure, and the attempt is not a full-suite pass. Capture the HTTP response and JSON in a route handler with `route.fetch()`, record that the page is still on Manual, then fulfill that same response before asserting status, location, and neutral state. If JSON parsing fails, record the error and still fulfill the fetched response. Assertions run after fulfillment so a failed check cannot leave the browser request hanging.

- Focused hardware-disabled Chromium + `PiSDRuntime` probe passed all 12 cases with the pre-navigation response capture, HTTP 200 assertion, Manual-still-visible ordering assertion, and confirmed neutral/idle payload. Exact full CI for this correction remains pending; the earlier 5864 full browser attempt is not counted as a pass.
