# V17 action-based motor authorization — code-only candidate

Date: 2026-11-30. Owner requested removal of the persistent motor confirmation checkbox and automatic neutral readiness; explicitly requested code without tests/checking. Stacked on camera auto-start PR #135 head `53ffd8e6e5883c54828af92e1d2f2c1191a0c006`. PiSD 1.0.0 candidate.

## Implementation
- Hide the persistent V17 consent card and retain its internal controller state; Classic unchanged.
- Healthy camera/backend status makes the joystick available to request authority. First intentional trusted joystick/arrow input requests the existing backend claim; subsequent fresh input is required for motion. No replay of held input or automatic claim on load/recovery.
- Start AI drive explicitly requests authority; preserve a separate non-motion Preview AI action. Physical hardware still requires explicit safety acknowledgement via a one-time dialog per claim; virtual output does not. Backend claim, sequence, renewal, STOP, latch and watchdog contracts unchanged. No physical motor actuation on entry.
- No config/version/migration changes.

## Limits
Code-only, untested and unqualified. Existing browser tests that interact with the removed visible checkbox must be adapted and all original safety assertions retained before qualification. No new test execution, independent review, visual inspection, merge, physical test, or stable promotion. Requires integrated negative/STOP/held-input/recovery/AI/virtual browser checks before use outside isolated development. D04 remains PARTIAL/UNVERIFIED.

### Owner UI refinement

Remove the successful authority acknowledgement line beneath Manual/AI. Preserve refusal, STOP, transition, and authority-loss feedback; the existing fresh-input requirement and backend authority logic are unchanged. Code-only; not tested.

### Owner refinement: remove routine mode-selector messages

Remove the status node from the mode selector. Suppress routine release, confirmed STOP and confirmed transition messages; keep actual refusal, lost/unknown feedback and pending/unconfirmed STOP visible in the existing readiness header. No changes to authority, input reset, STOP, lease or recovery logic. Code-only; not tested. Existing browser assertions targeting the former navigation status location need adaptation.

### Owner correction: acquire emulator authority on mode entry

Source cause: the first pointerdown only requested a claim, and ordinary pointer release revoked the claim through the emergency STOP endpoint. One initial neutral virtual claim now uses existing readiness observations after the camera is live. The server verifies the actual emulator runtime and motor adapter with hardware disabled; physical hardware still requires explicit consent. No motion or AI start on entry. Ordinary emulator pointerup submits a sequenced zero manual command, verifies neutral readback and no active manual lease/AI output, and preserves the session claim only on success; failure falls back to full STOP. Cancel, explicit STOP, visibility/blur, faults and navigation continue to revoke authority. No automatic reclaim after these events within the document. Code-only, untested; no merge/promotion. Existing checkbox and STOP-on-release probes require scoped adaptation without removing safety assertions.

### Owner refinement: corridor icon alignment

Center both corridor button glyphs using absolute 50%/50% positioning relative to their existing buttons, avoiding inline text/flex positioning offsets. Replace the amber raw AI guide's dashed-road symbol with a symmetric microchip mask. Preserve toggle behavior, accessible labels, active colors, forced-colors text fallback and Classic. Code-only; visual browser verification not performed.

### Owner refinement: prediction action icon

Replace the separate prediction action's asterisk with the same microchip glyph as the AI guide visibility control. Center the shared V17 capture-action pseudo-elements (record, snapshot and prediction) relative to their buttons; preserve their existing sizes, colors, accessibility fallback and handlers. CSS-only, untested.

### Owner-selected PCB brain A1

Replace both microchip masks with the selected A1 angular PCB brain outline, symmetric circuit traces and four outlined terminal nodes. Trace ends meet the nodes without filling their hollow centers. Preserve existing centering, sizes, active colors, accessibility fallback and functionality. CSS-only; no browser or regression tests run.

### Owner refinement: maximize responsive live camera

Remove the fixed 246/226/170px viewport deductions and joystick-height bottom padding. Size the shared V17 live frame against the actual stage content height (container units, dynamic-viewport fallback), width and decoded camera ratio. Keep a compact top control band (two rows on narrow screens), safe-area spacing, original camera image and coincident overlays, existing floating joystick/authority controls and capture overlay/rail observer. No cropping or stretching intended; portrait letterboxing can remain due to camera aspect ratio. CSS-only; actual browser geometry, short/portrait/iframe and recording-control overlap not verified. No runtime, config or version change.

### Owner update: recording timer

Use the existing backend monotonic elapsed_seconds and confirmed session state, with a display-only 250ms clock refresh bounded by a 4.2s freshness window. No additional API polling. Keep the original indicator attached to the actual camera upper-right even in narrow capture rail layout; hide confirmed off, preserve pending/finalising/unknown and red active dot. Reload and mode switch reconcile actual session elapsed from backend; no fabricated start time. Visibility/pagehide clears local confirmation. Code-only; browser/recording regressions not executed. No change to recording storage, format or motor authority.

### Owner-selected Graphite colors and expressive animation

Unify visible V17 control colors across Manual/AI, neutral inactive controls, teal confirmed-command guide and Start AI, amber raw guide/confirmed Manual prediction, red recording and Stop AI, solid original emergency STOP. Keep A1 PCB glyphs, fixed hit areas, 230ms spring-like icon hover/press motion (110%/88%), semantic hover glow, pending ring based on actual capture/prediction request, recording-dot-only pulse, light-theme variants, forced-colors fallback and reduced-motion override. Emergency STOP and joystick remain immediate; no motion authorization, capture format or layout changes. Source-only update; no browser, interaction, contrast or regression test execution. Exact visual/owner acceptance remains OPEN.

### Owner refinement: remove routine capture textbox

Visually hide successful snapshot and recording acknowledgements in the V17 capture dock in both modes, retaining the existing accessible status text and diagnostic details. Error notices remain visible; S/T readouts, recording timer, capture controls and stored files unchanged. CSS-only; no browser tests executed.

### Owner refinement: recording color and snapshot success feedback

Correct the overly specific base control token reset by moving defaults to the stage/header containers; state-specific tokens now override inherited defaults. Idle recording icon uses neutral ink; confirmed active uses red square and red tint, with existing pending/unknown/disabled handling retained. Both real snapshot success branches trigger one 500ms teal checkmark pop and outward ring only after existing HTTP/payload and saved-file identity checks. No success effect on failed requests; reduced motion retains the static confirmation, and accessible success text remains. Existing fixed hit areas, recording timer, file persistence and motor safety unchanged. Source-only; no browser or regression tests run.

### Owner refinement: remove prediction status textbox

Visually hide the separate Manual visual-prediction notice, including model/camera readiness messages, while retaining its accessible status and linking the current explanation to the prediction button tooltip. Existing readiness checks, inference cancellation, overlays, capture errors and motor safety are unchanged. Source-only; no browser tests executed.

### Owner refinement: Physical V1 overlay settings and icon sidebar

Remove the legacy selector/editor from V17 Overlays, preserve saved legacy keys and the qualified driving renderer. Physical V1 remains an experimental settings preview, with real neutral-checked camera lifecycle and physical controls. Move the existing Save settings action beside overlay controls when active; same changed-key CAS apply/readback transaction. Add a 56px icon rail with seven category icons, mouse hover expansion, click pin/collapse, touch support, outside-click/Escape dismissal, accessible labels and reduced-motion support. Expanded menu floats above content; STOP header retains higher z-index. Source-only, no browser or persistence tests run. Older tests expecting the legacy selector/editor require updated coverage. Physical driving cutover remains unqualified and unchanged.

### Owner refinement: vanishing-point calibration grid

Add independently toggleable, default-on Perspective grid in Physical V1 settings and Image diagram. Reference lattice uses existing camera intrinsics, ground transform, frustum clipping and normalized SVG projection, 0.5m spacing over a 6m-wide by 10m-forward illustrative flat-ground region. Amber dashed horizon and cross mark the calculated forward vanishing point only when inside the image; no fabricated point if outside. Invalid/unsupported camera calibration hides the grid. Updates with draft camera geometry and decoded image size independently of simulated steering/throttle and corridor visibility. Preview-only, no config schema, settings transaction, motor, recording or driving-renderer change. No physical measurement/scene inference claim. Source-only; browser visual and geometry tests not executed.

### Owner refinement: dedicated Graphite settings and overlay workspace

Apply Graphite theme to V17 settings while preserving light theme and Classic. Compact category header, four calibration regions (camera with grid, simulation, technical diagram, grouped Camera/Vehicle/Prediction controls), editable numbers and immediate sliders, collapsible native groups, fixed category rail, responsive single column, one sticky overlay action bar. Shorten copy while preserving explicit experimental/simulation and fault/STOP distinctions. Save and Discard now affect only active category; other raw drafts retained on confirmed save/readback; Reload remains global with confirmation. Single save transaction and status, confirmed 500ms checkmark animation. Preserve all eleven physical fields, existing saved keys and guarded camera lifecycle, preview-only Physical V1 and unchanged actual driving renderer. Source-only; browser/persistence/contrast/animation/accessibility tests and actual screenshot inspection outstanding; legacy UI tests need revised selectors and scope expectations.

### Owner refinement: simplify overlay parameters and remove duplicate controls

Keep nine primary physical parameters grouped under Camera, Vehicle and Prediction; Optical centre Y and Turn correction remain editable under collapsed Advanced calibration. Remove duplicate Overlays title, visible diagram title and idle caption; retain accessible diagram label and camera status. Consolidate preview Show guide and persisted Manual guide into one checkbox bound to the existing manual_drive.overlay.enabled draft: immediate preview, explicit Save to persist manual driving overlay visibility, Discard/Reload restore saved value. Perspective grid remains independent and preview-only. No schema, engine math, saved value or motor changes. Source-only; browser/persistence checks not executed.

### Owner refinement: compact persistent technical diagrams

Replace the fixed square technical drawing with compact fitted side/top views, equal-axis geometry scaling, local camera-mount/FOV ray extent independent of predicted travel distance, translucent FOV wedges, visible mount/axle/wheels, trajectory boundaries and centreline, and compact measurement readouts outside the SVG. Image view retains the exact projected paths/grid and decoded aspect ratio. Right calibration workspace uses a viewport-bounded sticky column with independently scrolling controls and fixed diagram/save bar on sufficient-height screens; short-height fallback leaves all controls reachable. No physical geometry engine, draft values, runtime driving renderer, settings transaction or safety changes. Schematic marker sizes and local FOV ray length chosen for legibility, not measured vehicle dimensions. Source-only; browser/visual/responsive regression and scroll behavior unverified.

### Owner refinement: integrated Overlays review

Source review at fe237d5 identified inconsistent Image diagram guide visibility/opacity, fixed idle canvas aspect, stale decoded dimensions after close, side reference ray excluded from fit, sticky workspace with a fixed height threshold, and stale save acknowledgement on subsequent edits. Synchronize projected guide visibility/opacity in the Image diagram, use configured dimensions while idle and decoded dimensions only during visible preview, fit the side reference ray, measure header/diagram/save heights before enabling bounded sticky controls, and retain normal page scroll when insufficient height. Add concise grid legend, dirty/invalid row cues, accessible slider descriptions, and persistent visible distinction between calibration and actual driving renderer. No projection engine, camera authorization, config schema, saved values, motor or transaction change. Source review and exact base CI metadata checked (no runs on base); code-only branch, no browser/runtime/visual testing executed. D07/D09 design and persistence qualification remain unverified.

### Owner correction: calibration corridor continuity and equation audit

Compared the live Physical V1 equations against M6 and actual MotorService mapping: right-positive differential drive, exact constant-twist arc with stable straight limit, perpendicular constant-width offsets, pitched pinhole transform, FOV/optical-centre intrinsics, horizon and frustum clipping are consistent under flat-ground, square-pixel, zero-roll/yaw assumptions. Command speed is estimated, not measured. The old strict geometry API intentionally suppressed stationary/pivot and tight-turn surface. Added separate calibrationGeometry: retain full clipped ribbon on capped turns; split tight-turn ribbon at the instantaneous turn centre into same-winding clipped polygons; for stationary/pivot or off-frame forward path draw labelled straight reference in the analytically visible forward ground interval. Reverse hides the corridor, as do explicit visibility/zero opacity, invalid/unsupported camera settings and genuinely no visible forward ground (no fake projection). Grid independent. No runtime driving renderer, motor authority or configuration change. Existing analytic assertions retained and new visibility/extreme tests added. Executed inspected JS and complete assertion source in isolated JS with assert adapter (not Node CI/browser). Results: Physical V1 analytic, clipping, scale and extreme cases: 729; Calibration-only corridor visibility cases: 1296; 157843 assertions. Browser, full CI, physical measurement and cutover not verified.

### Owner refinement: all seven V17 settings pages

Review live c01ec6a settings source and allowed field inventory. Group Camera into capture/preview, exposure, colour and advanced; Driving into manual, AI, correction and motor calibration; Diagnostics into appearance, layout and panel weights; keep every visible existing editable field via explicit groups plus remaining-fields fallback. Remove redundant titles, mark changed categories/groups/rows and invalid fields, improve the icon rail pin action, keep the scoped Save toolbar accessible and hide irrelevant save/reset/discard on categories without fields. AI model library/upload separated, empty list and selection/file gating, explicit runtime model status; Camera and Recording readback summaries and runtime diagnostics summary based on existing APIs, raw responses retained. Keep Classic links and existing guards, separate persistent STOP pending/unconfirmed header from routine status. Preserve Physical V1 calibration, all underlying data, APIs and actual motor safety. No schema/version/merge or physical cutover. Source-only; full browser, template rendering, persistence and CI qualification outstanding.

### Owner refinement: joystick arrows and AI output ownership

V17 direction words replaced by vector arrows, retaining pad semantics and accessible help. Remove Predict once from V17 AI and Settings, retain Manual live visual prediction and Classic. Move eight AI output fields from Driving settings to guarded AI cockpit panel with neutral pause, inert stage, blocked authority/shortcuts, explicit scoped CAS save and readback. No automatic resume or hidden Classic limiter replay on V17 Start. Existing whitelist, config and Classic access retained. Floating topbar-accessed panel is chosen layout. JS syntax parsed only; browser, persistence and safety regression unverified; no merge/version change.

### Owner refinement: three AI driving modes and readable output settings

Mode selector distinguishes AI steering/AI throttle, AI steering/manual throttle, and AI steering/fixed throttle (existing steering_only value retained). Compact mode cards, sliders with editable numeric values, conditional fixed-throttle field, advanced smoothing/timeout and explicit scoped Save/readback. New steering_manual_throttle candidate is fenced and server-restricted to isolated emulator; no Classic or physical drive activation. AI raw steering, operator-held signed throttle fraction limited by saved max_throttle, independent authority watchdog uses min of existing AI and manual timeouts; zero release synchronously stops motor, no pivot or throttle smoothing residual; fresh start/authority required after expiry or fault. Existing Manual/AI settings preserved. New vertical held-input pad replaces normal joystick only in selected mode; keyboard up/down held, no automatic replay. Source-only; JS syntax validation performed, Python/backend, actual browser, safety race/expiry, settings persistence and integration qualification not executed; candidate is not approved for physical use. No merge or version allocation.

- Follow-up source review: release is now a mandatory zero-acknowledgement barrier before fresh held input; stale diagnostic publication after neutral is suppressed; pad percentage is explicitly requested fraction, not measured speed. Added hardware-free unit/route assertions for source selection, limits, neutral and expiry, and unguarded/non-emulator refusal. Assertions added but not executed; JS syntax only. Do not use candidate on physical hardware.

### Owner refinement: persistent AI Activate/Deactivate button

Reuse V17 AI primary action above the joystick. Keep visible even when readiness blocks activation; concise status gives reason. Activate uses existing fresh authority and AI Start; Deactivate uses existing fenced neutral pause and status readback, including uncertain status recovery. Separate preview and emergency STOP controls remain. No auto-resume, new motion API or physical-manual-throttle permission. JavaScript syntax checked; actual browser, integration and safety qualification outstanding. No merge/version change.

### Owner report: AI settings update not visible

Verified the current branch contains three-mode AI driving editor; separate entry had no link from AI Model settings and initial failed neutral pause returned with the panel still hidden. Rename cockpit entry AI settings with glyph, link AI Model and Driving settings to the same guarded editor via /drive?mode=ai&output=1, show locked panel immediately with visible STOP acknowledgement/failure and retry, retain transaction and motor authorization. V17 page asset URLs include file mtime/size revision without version allocation; V17 HTML no-store. Actual local cause remains unverified (Classic/old checkout/cache/STOP failure possible). JS syntax checked; browser and runtime validation outstanding. No merge/version/physical activation.

### Owner refinement: unified Manual/AI driving cockpit

Both existing /drive mode query values now render a single AI-controller-backed cockpit with manual joystick when AI drive is inactive, three bottom-centre driving mode icons (AI throttle, held manual throttle, fixed throttle), explicit independent Activate/Deactivate, and top-left brain running the existing bounded visual-only inference path without motor writes/authority requests. Remove Manual/AI navigation and bottom-left duplicate prediction; keep record/snapshot and actual-command guide. Mode shortcuts require idle/neutral, fence STOP and scoped CAS save/readback; never activate AI; physical manual throttle stays blocked. Manual capture labels/rate selected when AI output inactive; actual-command recording source retained. Narrow-screen dock moves above joystick. Existing Classic routes preserved. Source-only JS syntax check; integrated browser, recording semantics, settings/prediction/motor safety qualification outstanding. No merge/version change.

- Follow-up preserves exact historical manual_capture snapshot label and 6 FPS fallback, blocks AI activation while selected mode is unverified, and surfaces exceptional prediction failures by the top-left brain. Syntax checked only; no local runtime/browser qualification.

### Owner correction: direct AI driving toggles

Remove separate Activate/Deactivate button. Bottom three mode icons activate from trusted user click, show pressed only on confirmed running AI motor output, same active mode toggles off, other mode performs confirmed STOP then scoped save/readback and fresh explicit authority before start. Header/space STOP and focus loss cancel pending activation, no automatic retry. Saved mode alone never lights an activation icon. Keep prediction-only brain, manual joystick, capture, settings and emulator-only restriction. Source-only JavaScript syntax validation; browser, backend integration, STOP-race and physical qualification not performed. No merge/version change.

### Owner report: unified cockpit overlay regression

Source inspection at 78ecde5 shows the unified page inherited the former AI renderer's throttle >= .02 visibility gate and fixed guide values. Restore neutral/pivot reference and forward guide from confirmed command, honor saved legacy Manual calibration and initial visibility, apply calibrated opacity at rest, keep reverse hidden and unknown/offline/error states suppressed. Fresh startup may show reference only when all four intended/reported outputs are verified zero and no manual lease/AI output exists. Prediction-only endpoint and independent toggle remain unchanged except camera-error invalidation. No Physical V1 production cutover, configuration/motor changes, or mode-toggle redesign. JS syntax and isolated extracted guide regression checks performed; no actual browser or physical test. D07/D09 integration and owner acceptance remain open.

### Owner correction: latest Physical V1 corridor in unified emulator

The previous neutral fix still used the old heuristic renderer. Load the same physical_overlay_geometry.js and calibrationGeometry/paths API as Settings, using saved Physical V1 fields, effective camera crop/flip, decoded dimensions and current confirmed command. Use full-frame SVG, matching calibration colors/opacity, reference on stationary/pivot and reverse hidden. Prediction-only amber guide uses the same engine in the emulator. Emulator adapter/hardware guards are explicit; do not switch production/Classic renderer or write engine settings. No fallback to heuristic geometry on invalid emulator calibration. Source-level JS syntax and 96 isolated adapter/projection cases passed, including exact calibration path parity, reverse, nonreverse, saved parameter changes and runtime/crop/flip guards. Actual browser/emulator integration, physical accuracy and release gates unverified. No merge/version change.

### Owner report: bottom AI modes, translucent controls and slow corridor

At 8e02771 the narrow-width rule moved mode dock 154px above the bottom, and manual command feedback was not forwarded to the guide until 1400ms readiness poll. Remove elevated mode dock; pin bottom centre, reserve measured bottom-row clearance for side controls on narrow screens. Translucent control surfaces with fully legible icons, distinct red STOP, no video backdrop blur; forced-color styling preserved. Reuse confirmed manual command/neutral acknowledgements immediately; reject older motor timestamps, coalesce drawing to animation frames and cache exact Physical V1 inputs/paths. Existing one-owner polling targets 100ms active AI and 500ms idle (previous 250/1400); no additional parallel poll, no altered inference rate, watchdog or motor send cadence. Source-level JS syntax and cache-key checks only; actual browser geometry, latency/FPS, STOP races and full qualification not measured. No physical cutover/version/merge.

### Owner follow-up: unified control positioning audit

All normal cockpit controls now use a single stage coordinate system: guides upper-left, recording indicator inside image upper-right, capture and S/T lower-left, AI toggles bottom-centre, joystick lower-right, fault rearm above joystick or upper-right in short stage, header settings/STOP outside stage. Capture no longer moves between image and stage in the unified route. Stage-relative measured joystick and dock sizes and narrow stacking preserve hit targets without lifting mode buttons; compact header wraps without hiding STOP. Translucency and prior control, overlay and polling behavior retained. JavaScript syntax checked; full real application browser and safety qualification not performed. No merge/version/physical cutover.

- Positioning follow-up removes stale 760px bottom-offset override, fixes guide-button hit boxes, prevents noninteractive camera messages from intercepting clicks, preserves compact fault recovery and allows scrolling only for exceptionally constrained narrow/short viewports with sticky STOP. No change to control semantics. Syntax only at commit; integrated verification open.

### Owner-approved middle-button redesign (D04/D09)

Owner confirmed rounded-square B, minimal steering-wheel icon D (AUTO, horizontal double arrow, equals), unified teal #57FFED, 20% backgrounds, 44×44 CSS px, 8px gaps, 14px radius, 148px bare group width, 500ms teal glow. Implement exact final prototype in existing cockpit template/CSS, retaining bottom-centre stage anchor and measured responsive dock; transparent group wrapper, inactive #EDF1F7 glyphs; reduced-motion and forced-color support. Glow is presentation-only and starts once after the existing guarded start has confirmed drive output/readback and final observed mode remains active, not from click, poll, save, STOP success, failure, offline or cancelled activation. STOP/focus/visibility loss cancels glow; no backend, safety, mode, overlay, recording, version or saved-config changes. Source JS syntax PASS; 19 assertions against the actual extracted mode controller in isolated DOM event fixture PASS (not real browser/backend). Full integration, visual comparison, DC5/D04/D09 acceptance and physical/release gates remain OPEN. Base e235224; main f9d1101 diverged (legacy meter cleanup); PR #135/#137 overlap separate cockpit workstreams and were not merged or overwritten. No promotion or merge authorization.
