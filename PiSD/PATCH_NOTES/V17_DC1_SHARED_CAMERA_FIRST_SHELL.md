# V17-DC1 shared camera-first shell — 2026-11-30

Status: initial shell source commit `0b7a35c18df77d2dc74e17d848a56ac8072b8ccc`; latest source/test candidate `d9fbc9e25f8c6084688e1238fe8db8ecb7a51cbf` passed the local full frame-browser suite. PR #128 is open; exact CI and independent review for the updated PR candidate remain pending. DC0 visual baseline is complete. DC2 and DC3 implementation candidates exist from parallel coding but are not integrated or software-qualified; DC4/DC5 and D01–D10 design acceptance remain open. PiSD version remains `1.0.0`; no release, hardware acceptance, deployment, or production cutover is claimed.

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
- `PiSD_Emulator/scripts/v17_m02_browser_ai_probe.py`
- `docs/roadmaps/PiSD_V17_Cockpit_Design_Completion_Plan.md`
- `docs/evidence/v17-dc/before/` and `after-shell/` screenshot evidence and manifests
- This checkpoint note

## Behavior changed

- Both V17 routes now use a shared viewport-height camera stage with the original decoded image and overlay nodes retained. The intrinsic image stays `object-fit: contain`; the shell uses scoped Graphite tokens, responsive layout, light-theme support, keyboard focus indication, and reduced-motion handling.
- The primary mode selector contains Manual and AI only. One contextual Settings link sits in the common header. Classic Manual Drive and Classic AI Mode remain available from Settings > Diagnostics.
- Existing manual and AI controller markup is extracted into mode-specific partials. The original joystick/pad, live-camera, recording, screenshot, guide, readiness, and authority controls are relocated as original DOM nodes; IDs, event bindings, existing controller scripts, API services, and guarded transition ownership are preserved. No node is cloned and no second motion handler is added.
- AI Start, Stop, camera preview, re-arm, and motor-consent controls are shown according to current model, live camera/frame, visibility, safety latch, and readiness state. The original authorization and STOP transition guard remains in force; the confirmation checkbox must still be explicitly selected before Start AI drive.
- The manual raw-prediction visibility preference is independent from the confirmed-command guide toggle.
- The emulator shell probe now checks the two-mode navigation, moved joystick, Settings diagnostics fallback, retained controller IDs, Classic routes, and guarded STOP acknowledgement. The matched comparison probe now checks no document scrolling on V17 and the two-link mode contract.
- Existing evidence captures use the local virtual camera with hardware disabled. The committed manifest revision is stated below.

## Verification performed

- `python -m compileall -q PiSD/pisd PiSD_Emulator` — passed.
- `node --check PiSD/pisd/web/static/js/v17_cockpit.js` — passed.
- `node --check PiSD/pisd/web/static/js/ai_mode.js` — passed.
- `PiSD_Emulator/scripts/test_emulator.py` — 15 tests passed.
- Live `capture_v17_shell` probe — passed Manual and AI at 1440x900 and 390x844, Settings > Diagnostics Classic fallback, both Classic routes, same-generation emulator iframe transition, failed neutral acknowledgement and acknowledged retry, virtual neutral, and hardware-disabled authority checks.
- Live candidate browser capture — eight Manual/AI screenshots at 1440x900, 1024x768, 390x844, and 844x390. Checks passed for image decode/contain fit, image/overlay alignment within 2 CSS px, no page scroll, 44px STOP and joystick targets, two mode links, one Settings link, no Classic selector entry, and no browser JavaScript errors.
- `git diff --check` — passed.
- Integrator exact full browser suite on `7d74f197ecbc50eec475c3694ee8d13eb9be4c11` passed in 347.371s before the active-output primary Settings probe was added. Exact full CI for the latest probe follow-up remains pending.
- Final unmodified `PiSD_Emulator/scripts/test_frame_browser.py` run on source/test HEAD `12211e8d36349155486000339ce408bdb3828b42` — passed, `Ran 1 test in 347.789s` / exit 0, hardware disabled. This exact run exercised M0–M06 and the integrated 12-case Settings/Classic transition guard; the guard report recorded 12/12 cases and `failure: null`. Four M01 comparison pairs each have four samples, one stream per sample, no browser errors, and zero quiet-count deltas. M03 browser-download and recording ZIPs have matching SHA-256; M02–M06 reports and artifacts completed. The run produced 10 JSON, 51 PNG, and four ZIP artifacts: JSON parsed with no nonempty failure/error fields, PNGs decoded, ZIP CRC checks passed, and the paired M03 archives matched SHA-256 `e554dcd64e18b929cc97b6078c3c220eb0ba88caa2a84b7a2e47fba1c71a0f56`. The test process ran with `git rev-parse HEAD` equal to the full SHA above; generated JSON revision labels were normalized from its unambiguous seven-character environment prefix to that exact SHA without changing binary artifacts. These generated full-suite artifacts are local verification output, not files committed in this checkpoint.

## Evidence and limits

- Before screenshots and metrics: `docs/evidence/v17-dc/before/manifest.json`, captured from `409606bae662e40c3e121334faf818033daa86f9`.
- `docs/evidence/v17-dc/after-shell/manifest.json` keeps the capture revision `12211e8d36349155486000339ce408bdb3828b42` for its eight hardware-disabled screenshots; each manifest image SHA-256 was rechecked against its PNG. The images were recaptured after the 44px target correction on `7d74f197ecbc50eec475c3694ee8d13eb9be4c11`. The later `d9fbc9e` candidate changes probes only; the full suite passed on that exact source/test SHA, and the served presentation/runtime assets match the screenshot capture revision. Evidence is kept under repository-level `docs/evidence/`, outside PiSD install-package paths; the evidence/docs commit is separate from the tested source/test SHA.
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
- The predecessor full browser suite on `a307d44` completed before this follow-up. The initial PR #128 CI later exposed package-scope and stale-selector probe failures; the final local candidate addresses those findings. Exact updated PR-head CI and independent review remain pending.

### Limits

- A second Settings page is direct-loaded only as a fixture for outbound gesture checks while another page holds virtual output. The probe does not cover typed/direct URL navigation or global cross-tab transition coordination.
- This follow-up adds no hardware, release, or physical-motion claims. The after-shell screenshot manifest remains bound to its capture revision `12211e8d36349155486000339ce408bdb3828b42`; its served UI/runtime tree matches `d9fbc9e25f8c6084688e1238fe8db8ecb7a51cbf`, which changes probes only.

## Active-output primary Settings transition probe — based on `7d74f197ecbc50eec475c3694ee8d13eb9be4c11`

Added the missing ordinary Settings-link transition case without changing production code or the existing alternate-gesture and STOP failure/retry coverage.

- Re-enter Manual V17, explicitly claim motor authority, and produce active virtual output using fresh keyboard input.
- Capture the Settings navigation's `POST /api/control/stop` response in a route handler before navigation. Record the page URL while the response is held; after fulfilling it, assert that the recorded URL was still Manual, the HTTP response succeeded, and the payload confirmed neutral/idle before requiring the destination `/settings?layout=v17&return=manual`.
- The hardware-disabled focused Chromium + `PiSDRuntime` probe passed all 12 cases, including the new `manual_active_primary_settings_confirmed_ack` case. The previous 11 alternate-gesture, Classic destination, and failed-ack/retry cases remain in the probe unchanged.
- This is a probe-only update; the exact local full-suite run on final source/test HEAD `12211e8d36349155486000339ce408bdb3828b42` passed as recorded above. Typed/direct URL navigation and global cross-tab coordination are not covered.

### STOP response capture correction — based on `5864cb5ba282b9d5512340d6ccef9129f314c9c2`

The integrated full browser attempt at `5864cb5ba282b9d5512340d6ccef9129f314c9c2` failed in the probe when Chromium released the response body after Settings navigation. The backend STOP returned HTTP 200 and Settings loaded; this was a probe ordering failure, not a production STOP failure, and the attempt is not a full-suite pass. Capture the HTTP response and JSON in a route handler with `route.fetch()`, record that the page is still on Manual, then fulfill that same response before asserting status, location, and neutral state. If JSON parsing fails, record the error and still fulfill the fetched response. Assertions run after fulfillment so a failed check cannot leave the browser request hanging.

- Focused hardware-disabled Chromium + `PiSDRuntime` probe passed all 12 cases with pre-navigation response capture, HTTP 200 assertion, Manual-still-visible ordering, and confirmed neutral/idle payload. The unmodified exact local full suite on `12211e8d36349155486000339ce408bdb3828b42` then passed in 347.789s. The earlier `5864cb5` full-browser attempt failed in probe response-body retrieval and is not counted as a pass. Exact PR-head CI/review remains pending.

### Latest PR qualification follow-up — source/test `d9fbc9e25f8c6084688e1238fe8db8ecb7a51cbf`

- Preserved negative: the full browser run on `6cbc6e256a0b5291bb37252f2e7450bd8ad2b357` failed at the Settings > Diagnostics assertion because the probe clicked before `#v17SettingsStatus` reported “Saved settings loaded.” The focused Settings check confirmed this was a probe synchronization race; it now waits for settings readiness and asserts Diagnostics is selected before checking Classic links. The final exact-source run below passed.
- The initial PR-head AI workflow reported stale V17 selectors: `#aiRunMode` and the hidden `#aiWorkflowSettingsPopup`. The probe now asserts the visible V17 refusal status and public AI state (`preview`, inference still running, drive output disabled, motors neutral). It stops preview through the relocated V17 `#aiStop` control before requesting fresh motor consent, then verifies held input rejection and fresh input acceptance.
- The Settings scenario now exercises the actual guarded Settings link during active virtual output. A per-request route capture records the Manual URL before `route.fetch()`, stores status and JSON, always fulfills, then asserts a successful neutral/idle STOP acknowledgement after Settings is ready. On return, the probe verifies AI did not resume, explicitly restarts live preview, waits for advancing frames and a fresh frame age, and only uses the visible safety rearm if a camera latch remains. The later injected camera fault still asserts that motor consent stays hidden while latched, then confirms explicit rearm restores unchecked consent at zero output.
- Focused real-Keras `AIBrowserScenario.test_actual_ai_page_and_relocated_trainer_import` passed locally on this candidate: `Ran 1 test in 38.830s` / exit 0, hardware disabled, eight recorded cases and no report errors. TensorFlow `2.16.1` was installed in the local verification environment for this run.
- Unmodified `PiSD_Emulator/scripts/test_frame_browser.py` passed on exact source/test HEAD `d9fbc9e25f8c6084688e1238fe8db8ecb7a51cbf`: `Ran 1 test in 347.469s` / exit 0. M01 completed all four comparison pairs with four samples each, no browser errors, one stream per sample, and zero quiet-count deltas. M0–M06 reports completed.
- Artifact audit: all 10 generated JSON reports parse and carry the full `d9fbc9e25f8c6084688e1238fe8db8ecb7a51cbf` revision with no nonempty failure/error fields; all 51 PNGs decode at their recorded viewport dimensions; all four ZIPs pass CRC. The M03 browser-download and recording ZIPs have matching SHA-256 `7455619ff7f78ffe3a263d44539ff6149fef2ea6efd8e358987a0ada7ebc1696`. These generated full-suite artifacts remain local verification output, not committed checkpoint files.
- The eight after-shell screenshots remain bound by their manifest to capture revision `12211e8d36349155486000339ce408bdb3828b42`; the `d9fbc9e` changes only probe scripts and requalified the same served presentation/runtime assets. PR #128 exact updated-head CI and independent review remain pending.
