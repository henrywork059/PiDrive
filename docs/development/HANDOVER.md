# Development milestone and handover template

Copy this template into a new component patch note, PR description or development log entry as appropriate. Do not overwrite this template or historical notes. Fill unknown fields with NOT VERIFIED / NOT RUN rather than guessing. Keep a source-backed handover short enough for another developer or coding agent to use immediately.

## 1. Task and authorization

- Date / owner request:
- Workstream and requirement IDs:
- Requested outcome and completion criteria:
- Authorized scope (components, branch, merge, stable, deployment — separately):
- Explicit exclusions / inactive components:

## 2. Starting state

| Item | Exact value |
| --- | --- |
| Live main SHA | |
| Working branch and HEAD | |
| Base/parent SHA | |
| Related PRs and their HEADs | |
| Current and proposed component versions | |
| Latest four patch notes reviewed | |
| Immutable benchmark/visual baselines (if relevant) | |
| Last exact fully qualified source and CI | |

## 3. Changes and regressions

| Requirement | Changed paths and behavior | Status (complete/partial/blocked) | Evidence |
| --- | --- | --- | --- |
| | | | |

| Issue | Observed symptom and cause/hypothesis | Failing run/test | Corrective commit | Passing evidence or remaining blocker |
| --- | --- | --- | --- | --- |
| | | | | |

For each change, specify what previous behavior must be preserved and what was actually verified. Include migration or config safety effects. Avoid a file-count-only summary.

## 4. Verification record

| Gate | Exact source SHA / run link / command | Outcome | Evidence or limit |
| --- | --- | --- | --- |
| Relevant deterministic tests | | NOT RUN | |
| Linux component and manifest/package gate | | NOT RUN | |
| Windows/native Qt | | NOT RUN | |
| Browser/emulator | | NOT RUN | |
| Visual artifact review (requested vs realized geometry, hashes, fonts) | | NOT RUN | |
| Performance paired measurements and parity | | NOT RUN | |
| Forward package dry run | | NOT RUN | |
| Physical P0 | | NOT RUN | |
| Owner visual/functional acceptance | | NOT VERIFIED | |

Use only applicable gates; justify N/A. Include actual run attempt, failed job ID, artifact ID and hash when available. Mark cancelled/skipped/missing separately. A prior green SHA does not qualify newer code. Do not claim independently inspected artifacts unless bytes were actually inspected.

## 5. Anti-rollback and status

- Prior accepted fixes/layout/settings/data/security preserved:
- Concurrent branches reconciled:
- Historical patch notes and baseline identity retained:
- Current candidate and latest fully qualified SHA:
- Exact CI pending/failed and first corrective task:
- Merge status / owner acceptance / stable / deployment (distinct):
- Known limitations, untested hardware/OS/workflows:
- Next substantial milestone, ordered by dependency and risk:

## 6. Copy-ready next task

Continue PiDrive [workstream] from exact HEAD [SHA] on [branch/PR]. Verify live main and related concurrent branches; verify exact [CI run IDs] and resolve real failures first. Prioritize [functional requirement IDs and observable completion criteria]. Preserve [specific previous fixes, safety, configuration, data, UI and benchmark contracts]. Add focused regressions and independently inspect applicable artifacts. Publish candidate [version only if justified and available]. Follow [AGENTS.md](../../AGENTS.md), [integration playbook](INTEGRATION.md) and [stabilization gate](../stabilization_acceptance.md). Do not merge, promote or deploy without separate authorization.

## V17 DC3 integration checkpoint — 2026-11-30

- Owner-authorized workstream: PiSD V17 DC3 after sequential merge of DC2. Preserve the original DC0–DC5 denominator and D01–D10 design IDs. No physical test, stable promotion, release or deployment.
- Live main is DC2 merge `f1ccb93b5721706be6a81c82974e327e0af88e1`; its tree matches the local DC2 follow-up tree `9af0e0c19e3aea52cabb7cfa9d981afd795745b4`. The DC3 code candidate is commit `786711150fe01e33c9a9d6dc39ab5596c0e9e731` (tree `89c5075f3cf1593da21515ff3c48993e2787683b`); the documentation checkpoint was recorded in local commit `5643f7fee1e983a1f8b859939417edf118399e34` (tree `f7641f59b01d9a5f3d1f995e74d3c071d61aff66`). These commits are on `integrate/v17-dc3-on-dc2`; the code candidate is based on integration commit `b0d8b1a8b063113dc31373a0994d791ea3270fc6`, tree `3858af2a6b1d5410eb45b5eab6b055c1241402c0`. Base local DC2 commit `b93f304d87a80fd7dc0180fa3ffeb455f602bf79` has the same tree as merged main. The old DC3 source candidate `9a4ee631c26c7911cba5cb288656a525cf4c1e74` was based on stale `0b7a35c1`; only its DC3-owned file delta was transferred. Latest DC2 patch note and preceding V17 M07/M06/M05 notes were reviewed, along with the approved design-completion plan.
- DC0–DC2: integrated/software-qualified on main, 3/6. DC3: implementation and local integration candidate present; exact-head software qualification pending. DC4/DC5: open. D05 (independent corridors and source/stale/reverse/STOP semantics) and D06 (capture status, archive/download and recovery) remain PARTIAL/UNVERIFIED pending browser CI, actual artifact inspection, and trainer import. D01–D10 design and owner acceptance remain OPEN.
- Integrated local changes: V17 hides detailed legacy HUD clutter, adds accessible independent icon corridor controls, keeps command/prediction sources explicit, relocates truthful capture status into the existing dock, and exercises Saved Data UI. DC2 guarded Settings transition and its corrected status wait are preserved. No schema/API/recording format/labels/AI cadence change intended.
- Local checks PASS: JS syntax, Python compilation, `git diff --check`, DC2 STOP transition unit test, and emulator unit test 15/15 with the project venv. Initial system-Python unit attempt lacked Flask; project-venv retry passed.
- M03 now pumps Playwright callbacks for up to one second in 10 ms steps before asserting exactly one held recording-start route. Python compilation and source/unit checks pass after this correction. Re-attempted frame-browser and AI/replay scripts still stop before browser cases because Chromium Headless Shell revision 1161 is missing; trainer import remains NOT RUN. Do not count these as product failures or passes; exact PR CI and its artifacts are required. No CI runs/artifacts for the integrated candidate exist yet.
- Files are listed in `PiSD/PATCH_NOTES/V17_DC3_MINIMAL_HUD_CAPTURE_GUIDES.md`; PiSD version markers remain unchanged. Next: publish the local candidate, await applicable exact-head CI, and inspect artifacts including capture ZIP/manifest/labels and the real piTrainer import path. No DC4 work starts before DC3 PR/merge.

## V17 DC3 post-merge qualification checkpoint — 2026-11-30

- Authorization/order: DC3 was the next previously authorized milestone after DC2. PR #130 merged; no DC4/DC5 work started. No physical test, version promotion, release, deployment or owner acceptance was authorized or performed.
- Main/PR: DC2 base `f1ccb93b5721706be6a81c82974e327e0af88e1`; exact DC3 PR head `30773bf312d3e4ec287b23c098b0fb1358361fe1`, tree `dcfd79992e37e430475f72b5850f89a9b4fbe504`; merge `b3074c30d8de80fafbf5b171cf797ea8ddfca662`. PR #130 closed merged, and `main` compares identical to the merge SHA. PiSD version markers unchanged.
- Milestone counts: DC0–DC3 integrated and software-qualified, 4/6. DC4/DC5 open. Original D01–D10 denominator remains 10; all design and owner acceptance remain OPEN. D05/D06 are PARTIAL at requirement level because AI-origin recording label parity, across-mode parity, trainer GUI import and visual/owner acceptance remain unverified. Physical/release gates remain OPEN/NOT RUN.
- Exact-head PASS on `30773bf`: Windows native Qt 46324888145; emulator AI/replay 46324888213; emulator browser/frame-browser 46324888126; cross-platform browser diagnostics 46324888296; hardware-free regression 46324888242. SKIPPED: performance Update 1 46324888210 and RC06–08 46324888115 (branch guards); do not count as PASS.
- Artifact: frame-browser artifact 15336315186, digest `sha256:9701121d8c9dbab22e0b11516b93e20150379c8de44fdb5e71c0e914ce3e2ee1`. Reports and M03 JSON bind to exact head; hardware disabled. M03 API/UI capture ZIPs hash to `25ffd938aef670da631ddaa415303274bab9c33e0c45ab72497b381973cbd6c3`; CRC passed; 37 members include 32 JPEG frames. Screenshot report hashes matched and images decoded.
- piTrainer service-level import PASS: `session_service.list_sessions` and `record_loader_service.load_records_dataframe` consumed an isolated extraction; 32/32 rows came from labels, frame paths/sequences mapped, steering/throttle matched labels and nested training labels, and JPEGs existed/decoded. These are zero-steering/zero-throttle Manual `manual_command` labels from a recording that continued through a switch to AI; this does not verify AI label semantics. GUI import NOT RUN: PySide6 unavailable in both system and project Python environments.
- M02 artifact records owner-bound renewal, exclusive command sequencing, stale-after-STOP neutral output, and timeout/no-replay neutral output. M04 records draft discard/reset/apply/reload, rollback/retry, Saved Data, conflict reload and correction destination. Scoped browser evidence is not design acceptance. Visual findings remain for owner review.
- No PR review threads/submitted reviews were open at merge. No version marker or scope outside DC3 changed. See the amended DC3 plan and patch note for requirement-level limits and exact evidence.


## V17 DC4/DC5 post-merge checkpoint — 2026-11-30

- Authorization/order: DC4 and DC5 were owner-authorized after DC3. PR #132 merged as `10354e7c6ae5ec14826fe5394727e4aa5a247c6e`; PR #133 merged as `bb74701ac607e8b0f4e80fe087173aecfdc0f405`, now live `main`. No version promotion, physical test, release, or deployment.
- Stage counts: implementation checkpoints DC0–DC5 integrated, 6/6. DC4 and DC5 scoped exact-head software suites PASS. Original D01–D10 denominator remains 10; D01–D10 design/owner acceptance remains OPEN, with D05 and D06 PARTIAL. Physical/release gates are NOT RUN.
- DC4 exact candidate: `f5a9fd4b9391d8a9ef3edcdd32415c200e80fc37`. Its earlier PR head `8c7aa7b9c4bd80acc8ec9428742f443b933b0c85` failed geometry (7 tracks near 156px; selected label 172px vs 154px control). Corrective source commit `4bb5bd8e0e58220b1a5311b9f33299332268598a` scoped an important override to V17 Settings. Exact corrected-head PASS: browser acceptance 46330508034, AI/replay 46330508081, cross-platform diagnostics 46330508026, hardware-free regression 46330508035, Windows Qt 46330508123. SKIPPED: performance 46330508076 and RC06–08 46330508105. Reviewer inspected artifact 15337937109 (SHA-256 `a37bdbb55f32425ae39766c1bdb6aae6cb3f26013beda018e169a83684a42338`): 4 desktop columns near 280px, mode text/control 172/278px, categories 220×44px, no clipped labels; mobile wraps without horizontal clipping; Apply contrast 6.23:1 dark, 5.26:1 light, 8.84:1 contrast. Theme screenshots set theme data directly; focus appearance is not captured. These checks do not establish owner acceptance.
- DC5 source candidate `f85128ece68834ebaf2847cc16942e979ee8bd3a`; exact PR head before merge `66f78f9302489cbc71b9a7e47cfc2634a9dd4df7`. It adds a source-bound D01–D10 evidence index and integrity tests, integrates generation into the browser suite, leaves design/owner statuses OPEN, and records D05 PARTIAL because separate AI/replay evidence is not bundled. Independent source and artifact reviews found no code/traceability blocker.
- DC5 exact-head PASS: browser acceptance 46331818309, browser diagnostics 46331818322, AI/replay 46331818306, Windows Qt 46331818304, hardware-free regression 46331818316. RC06–08 46331818338 SKIPPED; performance qualification was not triggered for this DC5 candidate. Artifact 15338547174, SHA-256 `150aa4eb36f6626bce3fa8426a2474cd7f45a35aa3ddc9899589f55bf27417e7`, independently inspected: manifest/index bind to exact head with hardware disabled; 9 reports, 54 PNGs, and 4 ZIPs matched indexed hashes; PNG formats/dimensions and ZIP CRC/member lists verified; D01–D10 retained, D05 PARTIAL. The index organizes evidence but does not interpret pixels or establish design acceptance.
- Local DC5 code-candidate checks: focused tests 9/9 PASS, Python compilation PASS, diff check PASS. Full local browser execution was unavailable because pinned Playwright was absent; exact combined-source GitHub CI above passed.
- No physical tests, stable promotion, release, deployment, or owner acceptance. Next authorized work must address remaining D05/D06 evidence and owner design/functional acceptance; do not infer acceptance from the index or green scoped CI.

## 7. Required completion addendum for new milestones (2026-11-29)

Use [Functional completion](FUNCTIONAL_COMPLETION.md) for status semantics. Add this requirement-level table (replaces ambiguous complete/partial shorthand for new records, not historical records):

| Original ID / owner source | Observable workflow and result | Implemented | Integrated | Software | Design/UX | Owner | Physical/release | Evidence / blocker |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | |

Report separate counts with original denominator and unresolved IDs; justify N/A. Include actual before/after visual comparison and remaining requirements, source/tested SHA vs documentation HEAD, pending CI and independent useful work performed while it ran, and next substantial authorized batch. State whether further milestones are already authorized and whether a real blocker requires a decision. Do not infer owner acceptance, merge, promotion or deployment. Keep a single canonical progress tracker and link evidence rather than duplicate inconsistent status snapshots.

## V17 owner camera startup correction — 2026-11-30

- Owner request: no Start live button; automatically connect camera when entering V17 Manual/AI. Base `e8388b7435d6b045b30369f0fde8c4eca9b8f930`, PiSD 1.0.0 candidate. Scope is V17-D01 camera-first UX, not new authority or release policy. Classic and Camera settings controls remain intact.
- Candidate removes the buttons, starts once on cold entry, reuses warm camera, reports refusal, and retains explicit motor/AI authorization and safety latches. Updated existing browser probes and added refusal/reload/warm-reuse assertions. See `PiSD/PATCH_NOTES/V17_CAMERA_AUTOSTART_OWNER_CORRECTION.md`.
- Implementation candidate only; exact CI, screenshot inspection, design and owner acceptance remain pending. No physical tests, merge, stable promotion, release or deployment.

- Qualification checkpoint for exact candidate `7b064078eb4dba079fdd82c5dc0182c57abce17d`, tree `4d9d9f738affe78ffd87e41704afcb6e168e710f`: five applicable CI runs succeeded (46410713843 browser, 46410713836 diagnostics, 46410713976 AI/replay, 46410713899 Windows Qt, 46410713904 regression); performance 46410713845 and RC06–08 46410713910 skipped, not PASS. Independently downloaded artifacts 15374266437 and 15372439968; outer SHA-256 matched GitHub digests, all outer/nested ZIP CRC checks passed, all PNGs decoded, and browser index hashes for 9 reports, 54 screenshots and 4 ZIPs matched. AI/replay authority reports bind to test-merge revision `0a6af767daa7b3e62c0bb2bfa30b259565c06b46`, whose tree equals the candidate tree. Shell report confirms cold failure visible, single attempt, reload recovery, no authorization, and all four Manual/AI desktop/portrait cases reuse a warm camera with one stream. Reviewed selected actual Manual/AI desktop, portrait, iframe, capture, AI-drive/fault/takeover/stop screenshots; portrait unused space and authority/status overlays remain visual limitations, not design acceptance. No physical operation. Reconcile documentation-only main advancement through #138/#126/#127 by preserving their text and identical candidate runtime blobs; exact successor CI pending. No merge/release/design acceptance claim.

## V17 action-based motor authorization owner correction — 2026-11-30

- Code-only candidate, stacked on camera auto-start PR #135 head `53ffd8e6e5883c54828af92e1d2f2c1191a0c006`; persistent V17 checkbox hidden, trusted deliberate input requests the existing fenced claim, fresh manual input required after acknowledgement, explicit Start AI drive and separate non-motion preview. Physical safety consent retained via dialog, not automatically asserted on page entry. Neutral readiness only; no auto-motion. Classic/backend/versions unchanged.
- Owner requested no tests/checking for this edit. Existing checkbox-driven browser probes need adaptation and complete safety regression qualification before merge. D04 PARTIAL/UNVERIFIED, no design/owner/physical/release acceptance. See `PiSD/PATCH_NOTES/V17_ACTION_AUTHORIZATION_OWNER_CORRECTION.md`.

- Follow-up owner refinement: suppress the successful authority acknowledgement line under the mode selector only; retain refusal and safety/transition feedback. Code-only, untested; no promotion or merge.

- Follow-up UI refinement: routine release/confirmation messages suppressed; exceptional authority and STOP uncertainty feedback moved from the mode selector to the readiness header. Code-only, untested; existing browser status-location assertions need adaptation. No merge or promotion.

- Follow-up: automatic one-shot neutral emulator claim on ready mode entry, server-verified virtual runtime, ordinary virtual pointer release uses sequenced neutral command with STOP fallback, no automatic physical consent or recovery after STOP/fault. Code-only and unqualified. D04 remains PARTIAL/UNVERIFIED; regression and visual review outstanding.

- UI-only corridor icon refinement: center both glyphs; amber AI prediction guide uses a microchip symbol. Existing toggle semantics and safety unchanged. Untested; visual acceptance remains open.

- UI follow-up: prediction action uses a centered microchip; common capture-action glyphs centered. No behavior change or visual qualification.

- Owner selected PCB brain A1 for both AI guide and prediction action icons. Both CSS masks updated; centering and existing behavior preserved. Code-only; no visual acceptance, test execution, merge or version change.

- Owner camera-size refinement: maximize uncropped V17 live image against real stage dimensions instead of fixed large bottom reservation, with responsive top control band and existing capture-placement logic. CSS-only, untested; desktop/mobile/iframe geometry and overlap remain unverified.

- Owner recording-timer update: existing backend elapsed_seconds drives upper-right camera indicator in both modes; hide confirmed off, keep pending/fault states, bound local display interpolation without new requests. Code-only, untested; real recording, reload/mode-switch, responsive position and fault checks outstanding. No merge or promotion.

- Owner selected Graphite color/state refinement and expressive animation. Shared V17-only CSS, actual pending state attributes for capture and AI predict-once, fixed targets and immediate STOP/joystick. No merge, version allocation or promotion. Source-only; browser/contrast/focus/motion/accessibility qualification remains unverified.

- Owner requested removal of routine capture textbox below S/T. V17 successful capture notices visually hidden, failure notices retained; no recording or control behavior change. Browser verification outstanding.

- Owner capture feedback: fix CSS token specificity, neutral idle record / red confirmed recording, actual saved snapshot triggers 500ms teal checkmark pop and ring in both modes. No optimistic success, Classic unchanged. Source-only; browser and recording qualification outstanding. No merge/version change.

- Owner requested removal of the separate prediction readiness textbox. Prediction notice visually hidden, explanation retained in tooltip and accessible status; no readiness or inference policy change. Browser verification outstanding.

- Owner requested Physical V1-only calibration settings, explicit Save, and collapsible icon settings sidebar. Implemented settings UI with existing transaction/camera lifecycle; saved legacy keys and runtime driving renderer retained. Source-only; responsive, keyboard, persistence and regression gates unverified. No merge/version change or physical cutover.

- Owner requested perspective guiding grid. Physical V1 calibration now has default-on independently toggleable ground lattice and calculated horizon/vanishing point, using the existing projection in live preview and Image diagram. Chosen 0.5m grid, 6m × 10m illustrative extent; source-only, untested. Physical driving cutover unchanged. No merge/version change.

- Owner authorized reviewed settings/Overlays redesign. Graphite V17 settings, grouped physical controls, grid-preserving four-region calibration, concise status, single category-scoped Save/Discard and verified-save animation. Other drafts preserved, runtime renderer unchanged. Source-only; all new browser, settings, responsive and visual gates unverified. No merge/version change.

- Owner approved simplifying Overlays: 9 main physical parameters, 2 collapsed advanced parameters, one saved-draft guide visibility checkbox, independent grid, no repeated title/idle/diagram labels. Existing saved keys and runtime renderer retained. Source-only; browser/persistence qualification outstanding. No merge/version change.

- Owner requested tighter technical diagram, improved drawings and persistence while scrolling. Compact fitted side/top geometry, exact-aspect image diagram, measurement strip and sticky right calibration workspace with independent controls scroll implemented. Short-height fallback deliberately allows page scrolling. No motor/config/engine changes; source-only, browser qualification outstanding. No merge/version change.

- Overlays integrated source review from fe237d5: synchronized Image guide visibility/opacity, correct idle/decoded dimensions, bounded sticky workspace based on measured viewport budget, compact grid legend, changed/invalid field cues and concise status. Physical V1 remains calibration-only; no driving cutover. No exact base workflow runs found. Code-only; browser, scroll, persistence and regression verification outstanding. No merge/version change.

- Physical V1 equation/visibility correction: original strict geometry API preserved; separate calibration-only projected full ribbon for tight/capped turns, labelled reference for stationary/pivot/off-frame, reverse hides. Verified actual pure JS and existing/new assertion source in JS isolate (assert adapter): Physical V1 analytic, clipping, scale and extreme cases: 729; Calibration-only corridor visibility cases: 1296; 157843 assertions. No Node CI/browser/physical qualification, merge, version or renderer cutover. No measured wheel-speed claim.

- Owner requested review/update all settings pages. Grouped editable fields, shared compact Graphite form and service panels, dirty/invalid cues, real readback summaries and model selection gating, persistent explicit STOP outcome. Existing physical calibration and service/data contracts retained. Source-only; no browser/persistence/CI qualification or merge/version change.

- Owner approved arrows, removal of V17 Predict once and relocation of eight AI output fields to guarded cockpit panel. Explicit neutral pause and scoped save/readback; Manual prediction preserved. V17 Start no longer replays hidden Classic config. JS syntax parsed only; browser/persistence/safety regression outstanding. No merge/version change.

- AI output refinement: three driving modes, mode cards and conditional controls. Manual-throttle mode is an isolated emulator-only candidate, with fenced held input, zero release and authority watchdog expiry; physical/Classic drive explicitly refused. No physical activation or acceptance. JS syntax only; Python/backend/browser/safety/restart gates outstanding. No merge/version change.

- Follow-up: enforced zero acknowledgement before re-press; added focused manual-throttle negative and unit tests (not run). JS syntax checked; emulator integration and full CI remain unverified.

- Owner requested AI Activate/Deactivate. Existing primary action remains visible, with explicit blocked/active/unknown state and neutral-fenced deactivation. Separate STOP unchanged. JS syntax only; browser and safety qualification outstanding. No merge/version change.

- Owner reported missing AI settings update. Added explicit cockpit AI settings entry and deep links from AI Model/Driving, visible locked panel on STOP failure with retry, V17 asset revision and no-store HTML. Actual local cause unverified; JS syntax only, browser/runtime qualification outstanding. No merge/version change.

- Owner approved unified driving cockpit: one AI controller/camera, manual input when idle, top-left prediction-only brain, two capture actions, bottom-centre three mode icons with guarded persisted selection, independent activation and STOP. Both old /drive mode URLs retained, Classic unchanged. JS syntax parsed; browser/recording/safety verification outstanding. No merge/version change.

- Follow-up: retained original manual snapshot label/rate fallback, mode-confirmation gate and visible prediction errors. JavaScript syntax only; original safety/physical restrictions unchanged.

- Owner replaced separate Activate AI with direct bottom-centre toggles. Confirmed active-state highlight, same mode stops, different mode uses neutral/CAS/fresh authority and readback; STOP/focus cancellation and stale poll guard. Existing safety and emulator-only manual throttle retained. JS syntax only; no runtime qualification or merge/version change.

- Owner reported missing overlay after cockpit consolidation. Corrected forward-only legacy visibility gate, restored stationary reference and saved legacy calibration/initial visibility, retained reverse/unknown/camera-error suppression and prediction isolation. JS syntax and extracted guide checks only; no browser/physical qualification or merge/version change.

- Owner reported legacy corridor still visible. Unified emulator now uses exact Physical V1 calibration engine and saved settings for both guide and visual-only prediction, full decoded frame, existing physical guard. 96 isolated adapter/projection cases passed; browser/runtime/physical qualification outstanding. Legacy physical driving remains unchanged. No merge/version change.

- Owner reported elevated AI buttons, opaque surfaces and slow overlay. Bottom pin with measured narrow clearance, translucent control styling, immediate acknowledged manual feedback and stale-timestamp rejection, cached Physical V1 rendering, existing polling 100ms active/500ms idle. Actual rendered layout and latency remain unverified; no physical cutover or merge/version change.

- Owner requested all button positions reviewed. Unified stage-relative anchors, measured joystick and mode-dock sizing, compact header, narrow/short responsive placement and stable capture parent implemented. Syntax only; actual integrated screenshots, hit testing and acceptance outstanding. No merge/version change.

- Removed conflicting older narrow breakpoint and added exceptional narrow/short viewport scroll fallback with sticky STOP. Existing qualification limits retained.

- Owner-approved D04/D09 middle-button design implemented: B/D/A, 20% opacity, 44×44, 8px gap, 14px radius, 500ms confirmed-only glow. Scope: v17 cockpit template, shell CSS and mode presentation; 19 isolated controller presentation assertions and syntax PASS. Real browser/visual, backend and physical gates remain unverified. Base e235224; main f9d1101 and PRs #135/#137 reviewed for overlap; no integration/merge/version change.

### 2026-11-30 — V17 acknowledged-command overlay audit

Scoped fix on fix/v17-action-authorization from 14bff25b; live main observed 1925cf43 (diverged). D07/D09 remain partial: actual-command wheel pair vs remapping regression reproduced, existing analytical and calibration suite plus focused adapter checks executed in isolated V8 (157860 assertions); browser, visual, full CI and owner/physical/release gates unverified. No new motor behavior, config/version, Classic renderer or main merge. See PiSD/PATCH_NOTES/V17_ACTION_AUTHORIZATION_OWNER_CORRECTION.md. Reconcile concurrent cockpit work before combined qualification.

### 2026-11-30 — V17 compact refusal feedback

From 77e71c6e on fix/v17-action-authorization: owner requested removal of normal corridor and generic readiness captions; selected button red refusal glow, accessible reason retained, safety/STOP warnings visible. Source syntax and 19 isolated controller assertions PASS; browser/visual/full CI NOT RUN. No motor, settings, overlay equations, version or merge changes. D04/D09 remain partial; see V17 action authorization patch notes.

### 2026-11-30 — V17 stationary-reference calibration parity

From 8d9d4c67 on fix/v17-action-authorization: reproduced owner screenshot discrepancy and actual minimum-length plateau, removed the reference length floor and changed default local simulated throttle to zero. Source geometry/adapter regression suite 157923 assertions PASS in isolated JS; real browser/persisted-settings and combined-main qualification pending. No schema, motor or physical renderer change. D07/D09 remain partial.

### 2026-11-30 — V17 corridor sensitivity and rejection feedback follow-up

Base b0551dec0 on fix/v17-action-authorization; live main 1925cf43. D04/D07/D09 partial: corrected misleading off-frame fallback, settings/live parity and ground-interval/diagram readouts; matching header heights and red failure presentation for prediction and mode. 156247 isolated JS assertions PASS, source syntax PASS; actual browser/saved settings restart, visual and mandatory CI qualification NOT RUN. Preserve safety and physical restrictions. No merge/promotion.

### 2026-11-30 — V17 top-left prediction refusal

From a7ddded6: solid red button and independent pulse ring for missing deployed model; 24 isolated controller assertions PASS. Browser visual and full CI unverified; no motor/config/version change or merge.

### 2026-12-01 — V17 compact stationary guide

Base a85281ae on fix/v17-action-authorization; main 1925cf43. D07/D09 partial: shorten stationary/pivot guide to 25% of saved full-speed horizon, preserve calibrated width and shared Settings/live projection. 156204 isolated JS assertions PASS including unchanged nonneutral results; actual browser/settings persistence and mandatory CI NOT RUN. No version, motor, schema or merge changes. See PiSD action authorization patch notes.


### 2026-12-01 — Owner-tested V17 integration, PR #140

Owner reports all latest cockpit changes tested and explicitly authorizes main integration and stable promotion. Owner-reported tested candidate fbe7d7eed9a3c6af1fbd0906f390667554c14916; main 1925cf43a75e16940e1e748be6c5259956bdbdc0; merge base 53ffd8e6e5883c54828af92e1d2f2c1191a0c006. Preserve 20 main-only blobs and 22 candidate-only blobs; reconcile eight overlapping paths. Unified cockpit supersedes the split V17 UI; preserve main's explicit Physical V1 emulator-only route guard, no legacy engine on that explicit route, retired meter removal, stale frame suppression, STOP render barrier and path clearing. The separate old physical adapter remains in source but is not a second active controller. Main's prior split-route browser probes remain unchanged and require migration to the actual unified workflow, without deleting safety or behavioral assertions. D01–D10 original denominator unchanged; owner-reported acceptance applies to tested cockpit candidate, not unverified combined source or physical P0. DC0–DC5 historic scoped qualification retained; exact combined software/visual/physical/release gates OPEN. PR #120 separate draft not included. No version change, promotion or deployment. Mandatory CI and actual artifact inspection required before main merge.

### 2026-12-01 — PR #140 CI repair phase 1

Exact 1b0348a integration: four failed workflows (see component patch notes), native Qt PASS. First source and default-iframe/observer fixture corrections; add blocked-mode STOP recovery safety gate and actual no-model browser assertions. 24 isolated mode-controller assertions and focused guard/recording checks PASS. D01–D10 denominator unchanged, owner-tested pre-reconciliation revision accepted; combined source remains PARTIAL/FAIL pending full migrated AI/browser probes and exact CI/artifact inspection. Main remains 1925cf43; no merge/stable promotion or physical acceptance. Preserve separate PR #120.

### 2026-12-01 — V17 activation STOP race repair

Base f640060a; explicit emergency STOP failure could be replaced by activation's automatic cleanup STOP after held CAS. Reproduced in actual extracted controller; repaired by separate STOP generation, preserving other cleanup; 15 focused isolated assertions PASS. No motor/safety latch bypass. Observer and native Qt previous head PASS; frame and AI probes FAIL on retired split UI assumptions. Exact successor CI/visual/release remain unverified. PR #140 remains open; main unchanged.

### 2026-12-01 — Owner cockpit and capture refinements

Base 81685cda; main 1925cf43; PR #140. D03/D04/D06/D07/D09/D10: proportional stage controls (7%, 44px floor), compact neutral-gated model/limit popup with outside/Escape dismissal, saved physical calibration extension in existing per-frame overlay metadata plus relocated trainer-import check. Source implementation PARTIAL; JS syntax PASS, full software/visual/owner/release gates UNVERIFIED. Owner decisions: keep min 44px; use 7% smaller stage dimension; explicit Load; preserve saved model/limits and separate full Settings; nested metadata rather than schema/label changes. Existing mandatory browser/AI probe migration remains incomplete; do not promote or merge on partial evidence.

Follow-up evidence: c48e44b source checkpoint, actual browser assertions for proportional controls, popup dismissal/empty state, real model load and unchanged limits added to mandatory suites. Existing legacy probes retained. No independent browser execution or artifact inspection yet; no release or merge.

### 2026-12-01 — PR #140 authority browser fixture reconciliation

Base b95626a9, main 1925cf43. Owner reiterates merge/promotion authorization. Three exact workflows PASS; AI/replay and frame browser FAIL, exact logs inspected (component patch notes). Migrated real unified authority/STOP scenario and cold camera probe; preserve historical results, no mandatory suite removal. Source edits only; Python/browser execution and evidence inspection unverified. Remaining split-route probes and original D01–D10 gates OPEN. Stable release requires exact combined CI, artifact review and physical P0 per release plan. No merge, promotion, hardware test or version allocation.

### 2026-12-01 — PR #140 prediction SVG STOP visibility repair

Base a6f788b; real CI 46466748957 job 142017391552 demonstrated SVG hidden attribute without hidden computed presentation. Add explicit CSS rule and strengthen existing browser assertion with computed display and empty paths. Scope PiSD cockpit presentation only. Native Qt prior exact revision PASS, other suites pending/skipped; latest revision browser and release qualification unverified. D01–D10 denominator unchanged. No merge/promotion.

### 2026-12-01 — PR #140 shell cohort and visual epoch readback

Base 71219e9; main 1925cf43. Three mandatory suites PASS, AI/replay and frame FAIL (exact logs inspected, see patch notes). Add visual epoch diagnostics and post-STOP readback parity check without accepting stale results; migrate shell cohort from split navigation to unified routes and guarded Settings. JS syntax PASS. Browser/Python validation and further legacy probes remain open; D01–D10 original denominator preserved; no merge/promotion.

### 2026-12-01 — PR #140 refusal assertion and downstream capture fixture

Base 3b017c2; main 1925cf43. AI/replay actual failure 46468716919 is overescaped regex; observed red class present. Fix assertion. Update downstream M03 and M04 for unified real controls, retain actual capture/ZIP/library/settings/STOP and geometry checks. Tests not executed locally; remaining M01 paired counts, M05/M06 migration, full CI and release gates OPEN. No merge/promotion.

### 2026-12-01 — PR #140 M07 visual-only and physical alias fixtures

Base a6b5ec9, main 1925cf43. Exact AI/replay failure 46469376081 at retired Manual frame after migrated authority scenario returned. M07 and explicit Physical V1 alias checks reconciled to real unified UI; preserve recording isolation, fresh samples, reverse suppression, independent actual guide, backend inference concurrency and STOP. Source-only edits; real browser and artifacts pending. Native Qt/diagnostics prior exact PASS; original release/physical and mandatory gates open. No merge/promotion.

### 2026-12-01 — Motor tuning guarded transition locator

From 6b4df97, fix the two Motor tuning accessible-name selectors against live template; exact predecessor a6b5ec9 frame job 142026759094 observed timeout after unified shell cohort. Retain navigation and active-output/STOP assertions. Prior exact regression/native/diagnostic PASS; full successor CI unverified. Main 1925cf43; PR #140 unmerged; no release change.

### 2026-12-01 — Physical calibration probe reconciliation

Base e88232f; main 1925cf43; PR #140. Reconcile M06 browser expectations with actual sole calibration renderer, compact reference, reverse/clipping and draft/save controls. Retain 6 cases, 11 pairs, numerical rays, mobile STOP, replay and settings roundtrip; add 3 stationary sensitivity checks. Source-only, not run. M05 historical legacy obligations and M01 matched measurement reconciliation remain open; no changed thresholds, version, merge or stable promotion.

### 2026-12-01 — Model library prediction journey

From 6d3350c5; observed predecessor e88232f AI/replay 46470575195 failed on retired Settings prediction control after earlier migrated scenarios progressed. Preserve real upload/load/predict/delete sequence via supported cockpit and guarded Settings navigation. Source-only change, full exact CI/artifacts unverified; main 1925cf43 unchanged, PR #140 open. No release or version change.

### 2026-12-01 — M01 matched comparison and adaptive readiness

Base f426275; prior AI/replay, native Qt and cross-platform browser diagnostics exact PASS; frame comparison migration and confirmed-idle 1400ms pacing, 500ms other readiness retained; 33 isolated source assertions PASS. Original measurement windows/count envelope retained by equivalent status function, raw endpoint deltas and no duplicate FPS. Full successor browser/performance/physical qualification unverified. No merge, stable marker or motor-control change.

### 2026-12-01 — Unified header actual touch geometry

Base 94dc942, main 1925cf43. Exact four core workflows PASS; frame browser 46472430372 fails actual 40.48px AI settings target. Correct legacy scaling only within unified header and add real iframe target evidence; preserve 44px threshold, equal sizes, STOP and Classic. Source correction, new browser results pending. M01 paired gate, M05 and physical/release gates remain open. PR #140 unmerged, version unchanged.

### 2026-12-01 — M03 responsive placement and scoped Settings checks

Base ef9f06e, main 1925cf43. Four exact core workflows PASS; M01 matched comparison verified in actual artifact 15434160272, frame failed at M03 intentional mobile row. Reconcile orientation-specific assertion and retain containment, hit and keyboard checks. M04/M06 fixture updates to actual grouped category-scoped save/readback; add preservation of invalid draft in another category. Source-only; successor CI and artifacts pending. M05 Classic legacy calibration preservation and physical/release gates remain open. No merge or promotion.

### 2026-12-01 — Snapshot transient feedback and Classic calibration reconciliation

Base 70100d5; main 1925cf43. Four exact core CI workflows PASS, frame failed at M03 temporary Snapshot saved accessible label. Verify success and restoration explicitly. M05 replaced retired dual-preview fixture with 41 original input cases rendered by retained Classic controllers using read-only simulated observations, plus actual seven-field save/readback, draft/restore, camera, recording and steering-mode journeys. Evidence type explicitly separates simulated geometry from real persistence and physical safety. Source-only; exact successor qualification pending. D01–D10 unchanged; no version, merge or stable release change.

### 2026-12-01 — M04 occupied-column geometry

Base 347b113, main 1925cf43. Four exact core workflows PASS; actual AI artifact 15437705182 and frame artifact 15437362724 independently inspected (76 AI labels/images, 20 authority cases, M03 13 checks/28 frames, no reported page errors). Frame reached M04 and failed on unused auto-fit 0px tracks; keep 250px occupied-column gate, raw tracks and actual row geometry/containment. Source-only correction. Release workflow skipped by branch restriction, not passed. M04–M06 and final software/visual/physical/release qualification remain open. No merge/promotion.


### 2026-12-01 — Physical Pi parity request

Base e11aec348f11d082a522449d9ef38ec7348ae149. Owner requests both Physical V1 driving guide and AI steering with manual throttle on physical Pi. Bounded experimental visual preview candidate only (process opt-in + explicit URL, actual adapter/confirmed state guard, persistent experimental warning); ordinary physical/Classic defaults unchanged. 156270 isolated actual-source JS assertions PASS; Python/browser/full candidate CI and M06 physical evidence NOT RUN at preparation. Manual throttle physical activation BLOCKED by unresolved D01/D02 and supervised P0; existing motor/authority guards preserved. PR #142/#143 remain independent and overlap must be reconciled. See [candidate note](../../PiSD/PATCH_NOTES/PHYSICAL_PI_FEATURE_PARITY_CANDIDATE.md). No merge, version, stable, hardware test or deployment.


### 2026-12-01 — Owner physical Pi feedback

Base 37d147d28ba0a5fd473da160fb13866fba1e41a0; user log confirms physical camera, login and capture endpoints HTTP success, repeated claim/STOP/release 409; persisted Pi files not independently inspected. Experimental process flag now defaults unified cockpit to Physical V1; replace focus-stealing modal with explicitly labelled trusted input authorization (fresh subsequent joystick action, all backend gates unchanged); expose visible capture result and direct guarded Files link to existing Saved Data readback/download. JS syntax PASS; new route/browser tests authored, not run. Physical M06/actuator gates remain open; no physical throttle activation, merge or promotion. See component note.


### 2026-12-01 — Owner-authorized main integration and release qualification

#144 merged at 96ad17f2b37d6e1bce2baca865e67bb7b4efe572 (exact candidate 91e506ac, identical tree 3e4294435480d7ccf10b75d0133b128d48c572bc), #143 included and reported merged. Five scoped CI workflows passed; independently audited actual frame and AI archives, nested ZIP CRC and decoded JPEGs, 13 capture/20 authority cases and six sampled screenshots. Main CI pending at inspection. Reconcile #142 b375208834198ec7ca3c6531bd9458c6cb5a8f8e onto current main, preserving qualification history and component source. Add explicit qualification-document trigger to existing strict/workload workflows; no thresholds changed. Next approved stable 1.0.0 remains candidate; physical P0, full release and remaining visual/native gates not established. See RC06_RC08_QUALIFICATION.md. No stable tag, deployment or physical motor activation.


### 2026-12-01 — 1.1.0 owner-selected target

1.0.0 was not promoted. Owner explicitly selects unified 1.1.0 instead. Main 96ad17f2b37d6e1bce2baca865e67bb7b4efe572 postmerge four workflows PASS. Parent qualification 97407fc86523c366e51c7f21f9b29ebe58306234 five scoped workflows PASS; strict, workload and archive/frozen in progress at inspection. Preserve running qualification; separate stacked candidate for 1.1.0, no release waiver. Version markers, exact packaging migration declaration and candidate manifest only; keep earlier access minimum and allowed versions. Full exact successor qualification and supervised P0 still required. See RELEASE_1_1_0.md.


### 2026-12-01 — Exact frozen executable failure and correction

Owner explicitly requests all PRs merged to main. Main 96ad17f2, #142 parent 97407fc8 all eight workflows PASS; #145 exact 3871584dc7e0fbbbdd7ad1374b95c7dddfc2d8e0 eight workflows PASS, RC06–08 46634620465 FAIL. Full source job 142597743059 PASS; frozen job 142597743500 built executable and verified transfer archive, then exited 1. Independent downloaded actual functional artifact 15481044279 (SHA256 3b95499789d69d87fc1bd5dcc06d43928f3b255a0df65fadd0b4fd221f30a03f, CRC clean, exact revision) report complete=false, frozen=true, platform=windows, version=1.1.0, gate_source=online, error 'Expected frozen native Windows 1.0.0 executable'. Root cause is hardcoded obsolete version in qualification_probe.py, not reported training failure; training never reached. Keep negative evidence and archive 15480854318. Compare native app version to compiled APP_VERSION; workflow independently compares report to checked-out canonical APP_VERSION and checks Windows, complete, frozen, online, executable hash. No relaxed training/export assertions or bypass. Exact successor CI required. No stable label, physical approval, deployment or new motor authorization.


### 2026-12-01 — Documentation reconciliation (live main)

Main `97407fc86523c366e51c7f21f9b29ebe58306234`, tree `fe64831dcc18583aaf7c33612db67f8273022a71`; #142 now merged, 1.0.0 source markers unchanged. #145 owner-selected 1.1.0 candidate remains open at `13d6bb912d145d638e6b553839b247e4534cbb16`. See [live integration and release checkpoint](../roadmaps/README.md#live-integration-and-release-checkpoint--2026-12-01) for PR statuses, exact CI and retained predecessor frozen-executable failure. Main push and #145 successor CI pending at review; artifacts, physical P0 and stable promotion not independently established. Historical requirement counts and rollback baselines unchanged. Documentation only; no runtime, tests, workflows, version markers or release metadata changed. No new application tests run. Next release work: verify actual successor qualification and remaining gates, without weakening assertions or repeating failed evidence as PASS.


### Final 1.1.0 integration checkpoint — 2026-12-01

Owner requests a single final version and integration of all remaining PRs. #145 exact 13d6bb912d145d638e6b553839b247e4534cbb16 all nine CI workflows PASS: 46636784381 regression, 46636784439 diagnostics, 46636784311 browser, 46636784296 AI, 46636784332 native Qt, 46636784297 native visual, 46636784383 strict, 46636784396 camera, 46636784467 release. Merged to main f3f073e0d1f98e3291e14c579d4678f2434644ea, identical tested tree e9ebd22c3971ff94d293b8454b23dfbab67c684f. 1.1.0 markers for all three active components; emulator shares PiSD. Retain historical 1.0.0 candidate and prior rollback baselines. Independently downloaded six exact artifacts: source 15480684172 (outer SHA256 cb784211dfc5036bf46304450b9486ddafea615d078bd3435fc65f486182f4e2), frozen functional 15484385322, frame 15483096122, AI 15482032104, native Linux 15483785460 and Windows 15483380388; all outer digests and CRC verified. Three source ZIPs contain 409/240/362 tracked files, all 1011 file sizes, content SHA256, Git blob identities and modes recomputed against included manifests, 66 excluded paths recorded. Frozen report exact 1.1.0 native Windows online gate, two finite training epochs (12 train / 4 validation), two exported artifacts and manifests hash matched, four Keras/TFLite comparisons, no deployment. Actual executable transfer ZIP 15483960661 not independently downloaded in this inspection; workflow verifies transfer and exe identity. Frame index nine report and 54 screenshot hashes checked; nested recording ZIP CRC and 144 JPEG entries decoded across frame and AI artifacts, including repeated archives. Seven actual screenshot samples inspected at reduced size (two cockpit, two Classic AI, frozen window and two native workspace captures); limited visual review, not full owner design acceptance. Windows native display report qualified at exact candidate. No measured real-Pi physical P0, validated overlay accuracy, physical manual-throttle expansion or stable publication. Concurrent #146 documentation-only head 695e4d1ffd5243c46bf1c1eced53f0b7cd9bf405 five scoped PASS; reconcile four docs with both parent histories, keep dated older snapshot and current version distinction, rerun exact combined documentation qualification. No production/runtime/test/workflow/version changes in reconciliation. No new feature or version allocation. Stable promotion remains gated by physical and remaining acceptance.


### 2026-12-02 — Main consolidation checkpoint

Owner requests consolidation into one main. Observed main `6f20c4c442991cdb332c6562d254344faf3d8845` (tree `03ded6287b4c9edb49e7af92c594ece8bf7e843f`): #149 responsive sizing, #151 combined AI03/sizing, #148 unified AI lifecycle and #147 design plan are reported merged by GitHub. #151's previous qualification-only restriction is retained as historical context; merge status is not owner/physical/release acceptance. The exact #151 head b4dc8f3a79adaae970a405e12d5a7d4f715e3712 had nine successful workflow conclusions (46775161812, 46775161632, 46775161497, 46775161488, 46775161474, 46775161466, 46775161453, 46775161444, 46775161411); this checkpoint did not independently inspect those artifacts or numerical gates. Main push runs [46778095348](https://github.com/henrywork059/PiDrive/actions/runs/46778095348), [46778095309](https://github.com/henrywork059/PiDrive/actions/runs/46778095309), [46778095272](https://github.com/henrywork059/PiDrive/actions/runs/46778095272), [46778095236](https://github.com/henrywork059/PiDrive/actions/runs/46778095236) were in progress at inspection, not PASS. Unified 1.1.0 remains a development candidate. No change to physical safety, thresholds, release gates or version policy.

#146 reconciliation: exact old head `34661532c4c7101600faf4b79d00db4180c183dd`, five successful scoped workflows and one skipped release workflow. All four documentation paths in main matched their common ancestor; retain all four updated documents, dated snapshots and original requirement counts, and qualify the reconciled candidate against current main. #150 is a diagnostic-only workflow pinned to historical commits, not production functionality: [run 46774794738](https://github.com/henrywork059/PiDrive/actions/runs/46774794738) completed successfully, artifact `15555295938` was listed unexpired with SHA256 `0418b691cada2cc415dab0240e6109cd991b948e8953381dea23b8d738a4f154`. Artifact bytes and trial values not independently inspected in this checkpoint; diagnostic success is not a performance acceptance claim. Preserve the PR, workflow history and negative evidence; exclude its one-off workflow from production main. Historical branches are not automatically replayed or deleted. No physical testing, deployment or stable promotion.


### 2026-12-02 — Actual Pi cockpit four-issue follow-up

Base `24a4f5ed5047fc4afa4efa0b34839ddb674fa543` (main). Partial candidate only: routine successful capture text and pending camera/enable instructions visually clipped, real warnings retained; Saved Data exposes verified root/counts; M03 probe extended for root/count and browser snapshot ZIP. D05 renderer mismatch identified (normal hardware legacy vs Physical V1 Settings); default physical cutover remains gated. D04 first gesture consumed by explicit claim, ordinary physical release revokes; automatic physical authority not introduced. D06 actual Pi storage failure not reproduced; no path change. Local checkout blocked by DNS; no local browser, physical operation or qualification. See [component note](../../PiSD/PATCH_NOTES/V17_ACTUAL_PI_FOLLOWUP_20261202.md). Original requirements and version 1.1.0 candidate preserved. Draft-only, no merge/promotion.


Continuation of PR #152: previous exact head 000db94f693126ad32a0ed0a09806260969e4a15 five workflows successful, two skipped; no local checkout (DNS). Fix missing emulator identity in periodic AI status; experimental-only hardware overlay gate unchanged. Add recording root error/readback and storage diagnostics, longer cancellable V17 inventory refresh, asynchronous capture failure feedback; no path migration. Add guarded ordinary physical neutral release retaining previously explicit authority only on verified readback, with STOP fallback and no automatic physical arming. First gesture authorization, physical storage diagnosis and measured overlay/physical gates remain open. Source candidate; exact successor CI required, no merge/promotion/deployment.

PR #152: exact 58f9803 regression CI 46782826127 failed in R36 extracted JS fixture (missing unified context); fixed fixture, retained assertions and added worker-error notice regression. Prepared successor 3736e35 preserved as parent. Actual artifact 15557138124 CRC and SHA verified; Classic screenshot sample inspected, unified screenshot qualification pending. No hardware test or merge/promotion.

PR #152 continuation: prepare verified last-saved collection discovery (V17 first Files read selects real snapshot/recording identity, persisted timestamp fallback, refresh preserves chosen filter) and suppress redundant visual-only prediction warning prose while retaining accessibility/refusal cue. Physical fresh-input/no-auto-claim contract unchanged. Tests added, JS syntax/pure selector checked; exact CI, actual Pi and owner acceptance outstanding.

PR #152: fresh unified joystick pointer ownership/cancel hardening and Settings sidebar Saved Data entry refresh. Preserve explicit first authorization and subsequent fresh gesture; automatic physical authorization still blocked. Existing b95432b five executed CI workflows passed, R36 19/19. Actual artifacts 15559300128,15558322568,15557534170,15558640897 verified CRC/SHA, 76 decoded PNGs and 9 replay JPEGs; representative images inspected. Test merge e98ad31 tree matches b95432b; not physical acceptance. Exact successor CI required.

PR #152 da4e892: 5/5 executed workflows passed (46785323264/259/265/245/268), two skipped. Actual browser artifact 15559725980 10 reports, 135 screenshots, 5 archives independently hash/CRC/dimension checked; 30 recording JPEGs and 1 snapshot JPEG decoded; latest collection browser assertions passed. Representative actual cockpit inspection exposed prediction prose still visible after RS05 header reparenting. Correct higher-specificity CSS override and add real computed geometry/tooltip assertion. Mandatory JS list missed new pointer test; add without reducing existing coverage. M03 explicit latest-discovery evidence and M04 automatic sidebar inventory regression added. Additional four actual diagnostic artifacts verified (76 PNGs; 74 AI archive JPEGs). No product completion, actual-Pi/physical acceptance, merge or promotion. Exact successor qualification pending.

### 2026-12-02 — PR #152 bounded software qualification closure

Runtime/test candidate 7d2eedd0006cf29f143aee77d22b8e72e9f4c20b tree ade187f02bf938aa01464c282b73573930e1a8e9, main 24a4f5e unchanged, draft PR. Five exact workflows PASS (46786897405/421/404/343/46786898919); two skipped. Actual log confirms storage 6/6, authority 19/19, R36 19/19, latest selector and mandatory fresh pointer fixture. Downloaded frame artifact 15560118596 independently verifies 10 reports, 135 indexed PNGs, 5 archives, 31 recording JPEGs, one snapshot; six actual 1x1 refusal geometries and representative visual inspection confirm corrected header. Latest snapshot discovery and automatic Saved Data category inventory passed. Four further exact-run artifacts verified; test merge 8ebd2cdf tree matches candidate. A/B/C/D bounded software slices qualified only, all four original product issues still PARTIAL with actual Pi and owner acceptance 0/4; auto physical authorization not implemented and M06 actual measurements remain unapproved. See component note for precise evidence, scope and open gates. Documentation-only closure, no runtime/test/version edits, merge, physical action, deployment or promotion. Exact closure-documentation CI required before integration.

PR #152 reopened bounded recording/visual scope on owner actual-Pi screenshots: folder inventory timeout, not confirmed missing files; camera excessive reserved top area. Implement lightweight V17 catalog + selected-folder exact detail, truthful unverified states, no path/data migration; enlarge aspect-preserving camera with full-width scroll fallback. Existing Classic/API and safety contracts retained. New backend/browser assertions; JS parse/selector checks only at preparation. Exact CI and physical verification pending. No merge or promotion.

PR #152 follow-up: remove hidden Classic library refreshes from unified cockpit startup/capture/stop; bind V17 Files status code to actual inventory notice, no stale green success. Browser request regression added. Source/pure check only; exact qualification pending.

PR #152 follow-up: 623d77a four executed workflows PASS; hardware-free failed standalone AI source contract (explicit Classic folderReader.read() changed). Restore real Classic call; preserve new catalog, hidden scan suppression, status badge and camera sizing. Actual browser artifact 15562292651 hash/CRC and 10 reports/127 PNG hashes/5 archives checked; representative images inspected, 33 recording JPEGs and 1 snapshot, six maximized geometry cases. Add approved root/date/session/single_captures assertions and ZIP byte parity with real isolated files. Actual Pi storage and camera verification still open. No merge/promotion. Exact successor CI required.

PR #152 1aeb888: hardware-free compile failed due to malformed added storage-path test; downstream dependencies absent. Repair test syntax/duplicate tail only, keep all assertions. Four other workflows PASS; two skipped. Successor exact qualification pending; no runtime, data, safety, version or main change.

### PR #152 — reopened recording inventory and camera sizing: bounded software closure

Exact runtime/test 05d2114490ea889f64232f950dc191c6f101d2be tree 01cf1d1716b6285ccb7f8793b3eeb45c877f951c; main unchanged. All five executed workflows PASS (46807195653/714/651/706/661), two skipped. Storage 8/8, authority 19/19, R36 19/19, standalone 63/63 and mandatory joystick PASS. Actual artifact 15569816488 SHA/CRC, 10 reports, 127 indexed PNGs, five archives and 80 JPEG entries independently checked; approved layout, ZIP-to-disk byte parity, zero hidden inventory scans, latest snapshot and sidebar refresh PASS. Six camera geometry cases PASS; representative screenshots inspected, portrait whitespace remains a UX observation. Reopened two scoped software fixes qualified 2/2; original owner acceptance remains 0/4, physical persistence, Pi timeout resolution, overlay/motor and visual acceptance open. No new runtime work, merge, deployment or promotion. Documentation-only successor CI required before integration.

### 2026-12-02 — authorized 1.2.0 target

Owner reports latest actual Pi test seems OK and requests stable 1.2.0. PiSD exact qualified runtime/test 05d2114; closure 0b63284d0c560541d1c954ba0dfac4e97caaebc7 five executed workflows PASS (46808306199,46808306164,46808306154,46808306148,46808306218). Strict performance and RC06–08 not qualified for that source. Create separate unified 1.2.0 qualification branch from closure, preserve PR #152 and main; version markers, precise 1.1.0→1.2.0 transition, branch gates and candidate manifest only. Keep physical P0, actual overlay measurement, native/full release evidence distinct. Owner feedback is general acceptance of Pi test, not individual recorded P0 evidence. No stable tag, deployment or data changes. See release plan.

PR #153 1.2.0 initial 237e13a571bf6eed43ce76b5f2c943fd6accce7f: 9/10 workflows PASS, regression FAIL only two trainer version-family predicates (actual job 143219231561); reconcile prepared f68613b03296d36105b4dc51310581f9d5b5c0c6 correction. Initial full-source artifact 15570678298 independently verified 1020 files, 313 Python compile, matched live blob inventories/exclusions; RC09 native 60 screenshots inspected, 125% 1440 blocked. UI2 both OS PNGs verified, strict trainer/cache/request reports audited; remaining measured targets and frozen/cockpit artifact audit incomplete (container ClientError after large download). All initial workflows complete; publish forward successor without cancellation. Exact successor gates and physical P0 remain open; no merge/promotion/deployment.

### 2026-12-02 — V17-D05 translucent AI prediction surface

Owner requests translucent fill. Separate source candidate from PR #153 8618a44c586200dbf725e81427f2aff95a5f5e9b; #154 remains independent. Both existing prediction SVGs reuse the production closed surface polygon, amber fill opacity .18, dashed edges and all visibility/STOP/authority guards unchanged. Version 1.2.0 unchanged. Existing real legacy and opt-in physical emulator browser assertions extended; JS syntax checked, local Git DNS blocked, no runtime or screenshot evidence yet. Mandatory exact candidate and combined release CI, visual review and owner acceptance pending. No merge, physical test, stable promotion or deployment. See PiSD/PATCH_NOTES/V17_PREDICTION_CORRIDOR_FILL_20261202.md.

### 2026-12-02 — owner-approved snapshot animation

V17-D06/BR-D08/BR-D14; all eight design choices approved, source implementation prepared on #155 2db3bed92bcf9c4b3debb8bb4ca786b919095dc2. Shared HUD and AI/Manual acknowledgement paths; 800ms shutter/teal 170% check/205% wave/radial burst/rotation, 900ms amber shake/double pulse, neutral pending and static reduced motion. M03 browser evidence expanded; JS syntax parsed; local checkout DNS blocked. Runtime qualification and actual design/UX evidence OPEN. No merge, promotion, deployment or physical test. See PiSD/PATCH_NOTES/V17_SNAPSHOT_ANIMATION_20261202.md.

## V17 continuous button lighting checkpoint — 2026-12-02

Owner approved update of natural lighting hierarchy; recording red glow only, secondary contained circuit/core, premium three-mode dual-colour outline lighting. Exact parent #156 0f5a7eca905bae4ef8d92b40adf223e928e65f80, main 24a4f5ed5047fc4afa4efa0b34839ddb674fa543, 1.2.0 candidate unchanged. Original D04/D05/D06 and BR-D07/09/10/12/13 tracked in [continuous lighting note](../../PiSD/PATCH_NOTES/V17_CONTINUOUS_BUTTON_LIGHTING_20261202.md); BR-D11 deferred. Seven comparison designs are not seven simultaneous unified cockpit controls. No new authority or visibility controller. Source candidate implementation only, JS syntax parsed; prior five #156 runs metadata success not successor evidence. Actual emulator, visual, mandatory exact-head and combined qualification NOT RUN at preparation, local Git DNS failure. No merge, owner acceptance of runtime, physical test, deployment or stable promotion. Next verify new exact-head mandatory suites and actual rendered desktop/narrow/iframe states and performance; retain pending/refusal/fault/STOP evidence and prior snapshots.

## Follow-up: owner reports no visible animation — 2026-12-02

Parent c58febb2f2915fcff4d836dfc79d777eaaa54fc7. Exact regression 46899924269, job 143526389644: existing prediction-refusal fixture failed at predict.prepend(core), because its element double exposes append but not prepend. Real AI/replay 46899924413, Qt 46899924379 and diagnostics 46899924489 passed by metadata; browser 46899924928 still running at inspection. Change the decorative core insertion to existing append API, preserving original icon as first child and all refusal/STOP assertions; position core below icon explicitly in CSS. JS parse and unchanged prediction refusal fixture executed in connector (assert compatibility shim), passed. This is a fixture/API compatibility repair, not proof of owner's symptom. Asset revision URLs use stat mtime/size in V17; actual served source, active state, media-query preference and screenshot remain unverified on owner's machine. No settings/authority changes; no merge/promotion/deployment/physical operation. Local Git DNS still blocked.

## Shared physical Pi / emulator animation fidelity — 2026-12-02

Owner explicitly requests the animation in actual PiSD and emulator, not an emulator preview. Parent ad66cad6a8a02830ba91ca3692c48e9dd5fc9987, main 24a4f5ed5047fc4afa4efa0b34839ddb674fa543, unchanged candidate 1.2.0. Verified /drive renders the same v17_cockpit.html and loads the same revision-bound v17_cockpit.js and v17_cockpit_shell.css with no hardware/emulator condition on lighting. The browser tab inspection shows model not loaded, actual guide off, recording inactive/unconfirmed; this explains inactive-state presentation but does not establish rendered pixel fidelity. No deployment or physical tests performed. Replaced provisional mask sweep with path-following trace and transient endpoint highlights on existing actual/raw glyph coordinates. Added continuous brain fold tracing to the existing confirmed Visual AI branch/node/core effects, independent of the existing pending signal and one-shot activation trace. Idle/static icon masks and all original controller and authorization states remain unchanged. No preview page, new control, network request, model dependency or mode admission change. Actual unified cockpit reuses visual prediction rather than adding a duplicate raw toggle. Retain reduced motion, forced colours, STOP and snapshot behavior. Extended M03 active/idle guide assertions and AI browser brain trace assertions; JS syntax and unchanged refusal fixture passed in connector with assertion shim, new browser checks not yet run. Parent CI metadata at inspection: AI/replay 46901473844, Qt 46901474212, diagnostics 46901474203 success, browser 46901473823 and regression 46901473803 still in progress (PiSD regression job success); successor gates required. Local git checkout DNS blocked; actual pixel comparison, owner visual acceptance, performance and physical/release remain unverified. D04/D05/D06 PARTIAL, D01–D10/M00–M07 denominator unchanged, BR-D11 deferred. No merge, promotion, deployment or hardware actuation.

## Owner-rejected visual match: restore approved layered reference — 2026-12-02

Owner explicitly reports the running animation does not match the Complete button animation preview. The original interactive preview is the source for the lighting layers/parameters, with the later Recording glow-only decision taking precedence. Parent 40bd5656dfec2df2256e7acc56154d0449ef72da, tree 93cfc0bf2ed8e75ab7bb7a218550c5b6ba8be370, main 24a4f5ed5047fc4afa4efa0b34839ddb674fa543, candidate 1.2.0 unchanged. Parent CI: hardware-free regression 46902982728, AI/replay 46902982710, Qt 46902982692, diagnostics 46902982698 PASS by metadata; browser 46902982709 FAIL, job 143537370753, M03 line 60 icon null. Root cause in actual source: ai_mode.js setOverlayEnabled replaces button.textContent at startup and every toggle, deleting the appended animation SVG. A dedicated visually hidden label child now receives existing label updates; Classic falls back to its original text-only button; no changes to guide visibility/persistence/authority.

Previous effect implementation was not visually equivalent. Replace single hard trace with the preview's paired diffuse coloured and pale core strokes (.24/.76, -1 per 2.5s, .35s stagger; 3/1.3 guide widths, 7.8/3.38 visual AI widths), distinct breathing face/expanding core, matching node halo radii and pulse phases; complete original brain plus four branches. Keep pending transmission and activation/refusal feedback separate. Recording uses its separately approved red glow only (.3→1, 17px outer/12px inset peak), white square unchanged. Restore two coincident radial light layers per AI mode colour (18px ambient/12px masked rim at 66px; proportional at real dimensions; 2px border-centre mask; white centre, 12/35/70/100% colour/opacity stops); same 2500ms orbit with 1250ms separation, breathing glyph/face/bloom. Existing geometry, theme/opacity tokens, static masks and accessibility preferences retained rather than copying the demo background, grid or catalogue state. Existing unified cockpit shares the prediction button; no new button. CSS radial gradients and masked span implementation reproduce the reference SVG layers rather than introduce persistent SMIL animation on inactive controls. This is source-level design matching, not measured pixel equivalence. No changes to model, motor, API, capture, STOP, authorization or hardware admission logic.

Tests: added actual startup/toggle label and decoration retention assertions to M03, exact active trace/halo/core/face checks, two-layer rim geometry and inactive assertions; AI browser verifies both pairs and STOP cleanup, captures all three actual active mode screenshots, and verifies full brain trace. Existing pending/refusal and geometry checks retained; older shown-state signal assertion replaced by dedicated approved continuous layer and hidden old signal. Three authored JS sources parsed in connector, PASS. Local Git DNS still blocks full runtime/screenshot inspection; new exact browser/mandatory CI and independent visual comparison NOT RUN at preparation. Owner's visual rejection remains FAIL until actual rendered review; do not equate old green CI or source similarity with acceptance. D04/D05/D06 PARTIAL; original D01–D10/M00–M07 unchanged, BR-D11 deferred. No merge, stable promotion, deployment or physical test.


# V17-D05 corridor overlay animation — 2026-12-02

## Owner decision and implementation
Owner explicitly approves combined A+B+C, 50% intensity, 2500ms cycle; later clarifies manual/actual teal, visual AI amber, confirmed AI control combined teal/amber, and requests actual Pi and emulator implementation. Same shared production V17 /drive template, not a demo, emulator fork or additional control. Actual guide remains solid, raw prediction remains dashed amber. Dual actual-guide gradient plus both edge light channels, 1250ms phase difference; use exact existing actual/visual paths. A: paired soft 7px and pale 1.5px normalized-path edge strokes, .16/.84 dash. B: additional breathing surface alpha up to .04/.18 of existing effective fill, breathing edge glow. C: 46/215 projected-height gradient band, clipped to actual polygon, near-to-far, peak .55 times .5 times effective saved opacity. Existing static fill, source distinctions and geometry retained. Stationary/pivot/reference, unavailable, reverse, hidden, stopped, lost or invalid output do not receive new motion; reduced motion/forced colours static. No new animation loop, timer, poll, request, controls or actuator operations. Existing renderer passes exact paths to a sibling SVG, keeping existing path queries and geometry owners intact. Bounds read only when polygon changes; physical and legacy projections kept unchanged. Two hues on a single confirmed AI command corridor are not a second prediction. Dual requires confirmed adapter readback, AI-sourced command, known running AI drive output and recognized output mode, no safety/actuator/camera fault; inconsistent/unknown state never receives dual or animated layer. Existing static renderer/visibility decisions remain authoritative, including compatibility routes and physical opt-in policy. Source implementation choices: lateral gradient for dual static base; clip wave based on actual projected polygon bounds (not preview's illustrative fixed coordinates); scale animation by saved opacity; additive pulse rather than changing existing source path opacity. Existing prediction sample expiry and STOP fences unchanged. Preserve snapshot/button effects and Classic.

## Baseline, checks, restrictions
Parent 35749fe6e62e292528e8a04a7235acf28d8d25e1 tree ffb339676de0c2aeed40e14fa40b02f5d5cfe7c3, main 24a4f5ed5047fc4afa4efa0b34839ddb674fa543, inherited 1.2.0 candidate unchanged. PR #157 stacked on #156 0f5a7eca905bae4ef8d92b40adf223e928e65f80; #152–#155 heads unchanged from previous checkpoint, #154 remains independent. Parent five mandatory CI completed success by metadata: 46907649975, 46907649914, 46907650113, 46907650068, 46907649999. Prior button owner rejection not automatically closed. Added registered source-attribution cases to test_physical_overlay_geometry.cjs, live isolated AI drive/visual checks (exact paths, phase, strength, clip, registration and STOP) plus stationary/toggle checks to M03. New authored JS source syntax parsed in connector. Local git ls-remote DNS failure prevents full runtime or artifact inspection; new exact mandatory CI, measured performance and owner visual comparison pending. Original D01–D10, M00–M07 denominator unchanged, D05 implementation PARTIAL until software/design gates; D04/D06 prior partial visual status retained. No merge, stable promotion, physical test or deployment performed. Physical rollout remains separately gated.

## Owner correction: moving diffused edges, breathing surface, curved ribbon — 2026-12-02
Owner reports A/B missing and C must bend with the corridor; explicitly directs fix/update. Previous rectangle sweep is rejected. Keep 50%, 2500ms, teal/amber/confirmed dual colours and 1250ms separation. Parent b4a20138eb4c21062d1d15eb673fb1013689bdda, tree 5bae01506d0af37812868968fbd6c8ee02fbc858; live main 24a4f5ed5047fc4afa4efa0b34839ddb674fa543, PR #157 stacked on #156 0f5a7eca905bae4ef8d92b40adf223e928e65f80, 1.2.0 unchanged. Prior exact AI/replay CI 46913575658 failed job 143575305982: trajectory outside camera view with short .22 command, correctly hidden; reverse fixture captured in-flight forward response rather than injected reversal. Windows Qt 46913575326 and diagnostics 46913575455 passed metadata; browser 46913575332 and regression 46913575305 pending when inspected. No prior failures erased.

A: replace normalized dashed highlights (fragmented physical M/L path can restart dashes) with moving 7-point edge sections sampled from each actual path, diffuse 10px/4px blur and bright 2.2px/.8px core. B: distinct full-edge 6px/3.5px soft halo and additive surface pulse peak +.04 times effective opacity; previous legacy pulse was scaled by faint surface alpha twice. Existing base opacity and geometry retained. C: replace screen-space rectangle with wide and narrow soft closed ribbons of seven paired cross sections sampled from both edges, clipped to the exact surface; 25 fixed-topology keyframes from near to far, preserving curvature and taper. WAAPI interpolates path d, no new request/poll/timer or JS frame loop; keyframes updated only when source edges change, retain animation clock. No d interpolation across genuinely disconnected edge segments: retain breathing/static source guide rather than invent an edge; unsupported d-animation browsers retain non-travelling fallback. Saved opacity scales effects, no controls/safety/recording/motor mutations. Reference/hidden/STOP/offline cancellation retained. Styling constants and seven-point/25-frame sampling are engineering choices, not new owner-approved visual baselines. Local isolated Chromium d interpolation confirmed (midpoint M50 65 L50 55); authored module parsed and pure curved ribbon generation checked near/mid/far. Full runtime and visual parity unverified. Registered geometry regression extended with near/mid/far curved keyframe cases. Browser tests add moving path keyframes and phase assertions, use isolated saved/restored visible calibration (no change to pinned watchdog/model/motor profile); reverse fixture identifies injected response by test-only header, preserves original reversal/STOP assertions. Exact successor mandatory CI, performance and pixel/owner review pending. D05 PARTIAL, owner previous rejection remains, original denominator unchanged. No merge, physical test/deployment or promotion.

## Owner-reported missing effects: screen-space glow and independent clipped layers — 2026-12-02
Owner reports still not all effects. Parent 304cdb410149dc1862fed8136b37d22e849967fe, tree d1f52144847cd2d266012938f2435f3ce5712e0d, main 24a4f5ed5047fc4afa4efa0b34839ddb674fa543, PR #157 stacked on #156 0f5a7eca905bae4ef8d92b40adf223e928e65f80; inherited 1.2.0 candidate unchanged. Parent mandatory runs by metadata at inspection: 46915984110 Windows native Qt acceptance checks success; 46915984099 PiSD emulator browser diagnostics cross-platform success; 46915984071 Hardware-free regression gate success; 46915984096 PiSD emulator AI and replay scenarios success; 46915984119 PiSD emulator browser acceptance success. No old scoped qualification relabeled. No current live emulator tab accessible in connected browser; cannot confirm owner's exact case. Local Git DNS still blocked.

Confirmed isolated rendering mechanism: existing SVG normalized 0–100 viewBox scales CSS filter blur (e.g. 4 user units at 800x480 equals about 32x19 screen px). Chromium actual rendered isolated edge probe at phases 625/1250/1875ms confirmed path interpolation and weak diffuse halo; corrected blur produced clearly concentrated light. New SVG Gaussian filter probe normalized independently by actual CTM x/y scales (8,4.8); isolated comparison measured 29,058 pixels changing by >5 RGB levels across combined filter effects, and 87,738 pixels changing by >2 levels for additive .034 surface alpha at 85% saved opacity. These are illustrative isolated measurements, not full-cockpit parity evidence. Use 4px ambient, .8px core, 3.5px edge halo, 6px/3px wave blurs in actual screen pixels using SVG user-space filter deviations, updated by existing layout measurement and first visibility; no extra observers/polls/animation loop. Keep 50% intensity, 2500ms cycle, 1250ms phase, existing glow widths and source geometry. No change to button lighting or authority.

Found source-level coupling defect: one disconnected clipped edge caused both moving edges and ribbon to be suppressed. Parse physical M/L segments into continuous chains; traverse each actual visible chain without bridging gaps, butt caps for degenerate fragmented subpaths. Separate left/right/wave readiness. If paired continuous edges unavailable, use existing visible centerline (longest contiguous projected section) to derive tangent-oriented cross-sections and clip wide/narrow energy bands to the exact original polygon; not a new predicted trajectory or screen-space vertical sweep. No invented geometry where valid centerline and surface absent. Breathing remains independent. Normal paired ribbon unchanged; user-space center fallback orientation and screen-normalization are engineering choices, require actual rendered review. Hidden/reverse/stationary/fault/STOP/reduced-motion rules unchanged. Geometry cases and JS parse checked in connector, isolated Chromium mechanism tested locally; new source tests add independent chain traversal and center-clipped ribbon assertions; actual browser suite verifies each effect readiness and screen filter radii. Full runtime, performance and owner visual acceptance remain pending; do not claim all effects now match. D05 PARTIAL, owner rejection not closed; original D01–D10/M00–M07 denominator unchanged. No merge, physical test/deployment, stable promotion.

## Owner-approved synchronized particle timing — 2026-12-02
Owner explicitly approves particles at 2500ms, 25% fading trails, breathing at 4000ms, curved wave at 5000ms, 50% intensity on shared PiSD/emulator; subsequent clarification particles travel together. This supersedes earlier all-2500ms timing and particle colour offset. Three matching near-to-far pairs, evenly spaced by thirds; corresponding left/right heads and trails have identical progress, duration, delay and common animation clock. No speed variation or cross-edge phase offset. Normalized path progress is decorative, not actual vehicle speed or identical screen pixels/second on unequal-length edges. Dual confirmed AI uses teal-left/amber-right paired heads as in selected preview; manual actual teal both edges, visual-only AI amber both. Both edge halos breathe in phase with surface over 4000ms. Independent curved waves 5000ms, amber 2500ms half-cycle offset retained for dual colours. Particle timing does not change the driving-mode button animations. Four tapered, fading bands of 6.25% path length each form a 25% tail; broad soft head and pale inner core, existing screen-normalized filters, geometry, clip handling and saved opacity * .5 preserved. Engineering choices: 49 fixed-topology keyframes, four bands with .92/.55/.28/.09 opacity multipliers, 3.6px head stroke and .9% projected edge head segment, entry/exit fade; WAAPI reuses common clock and updates keyframes only when existing geometry changes. No new frame loop, poll, API, controls or authority mutation. Stationary/reverse/hidden/unknown/fault and reduced-motion behaviour retained; each valid edge remains independent when clipping removes another. No old global light timings overwritten.

Parent 62a914640dad45705b53ab01f3b80869266c5286, tree 567bedb7a4002b85da4cfe68313460435fbd340c; main 24a4f5ed5047fc4afa4efa0b34839ddb674fa543; #157 stacked on #156 0f5a7eca905bae4ef8d92b40adf223e928e65f80; #152–#155 unchanged; inherited version 1.2.0. Parent exact runs at inspection: 46917674151 PiSD emulator browser diagnostics cross-platform success; 46917674263 Windows native Qt acceptance checks success; 46917674052 Hardware-free regression gate failure; 46917674082 PiSD emulator AI and replay scenarios success; 46917674259 PiSD emulator browser acceptance success. Hardware-free regression FAIL 46917674052 job 143590090506, PiSD JavaScript suite line 290 duplicate const clipped from previous appended test. Rename only the local test variable, preserving all assertions. Full registered geometry regression parsed and executed using connector JavaScript with assertion/require shim and exact authored module sources; PASS, including 729 physical analytic, 1296 calibration visibility, 18 physical refusal and all existing/new D05 cases. Not native Node CI. Browser assertions updated for authorized new particle count, 4 trail bands, common start time, synchronized pair delays, exact source geometry, 2500/4000/5000ms, 2500ms wave colour phase, original screen filter and strength checks. Existing actual browser journeys, STOP, reverse/refusal, camera and ownership assertions retained. Current exact successor CI, performance and full pixel comparison pending; prior user visual rejection not closed; local Git DNS blocks actual full app inspection. D05 PARTIAL; original D01–D10/M00–M07 unchanged; no merge, physical test/deployment or stable promotion.

### 2026-12-02 — physical middle AI mode blocker

Owner requests fix; PR #153 base 8618a44c586200dbf725e81427f2aff95a5f5e9b, main 24a4f5ed5047fc4afa4efa0b34839ddb674fa543. Exact parent ten workflows PASS by metadata. Physical mode blocked by browser/API/service and isolated watchdog; no production safety policy or physical gate waiver. Separate AI06 diagnostic preparation only: camera/model timing tool with no motor service/drive/server, five sampler-only local tests and compilation PASS, no real runtime or ARM execution (Git DNS unavailable). AI06 BLOCKED; AI03 production policy open; AI07 NOT RUN. Preserve original denominators and prior evidence, version 1.2.0 candidate, PR #152/#153 and main. No button fix, merge, stable promotion, deployment or physical action. See [component note](../../PiSD/PATCH_NOTES/AI06_PHYSICAL_MANUAL_THROTTLE_BLOCKER.md) and canonical AI tracker.

### AI06 owner-selected software prerequisite implementation

All twelve decisions approved, see canonical AI tracker §16. Parent #154 3bbab93; main #152/#153 unchanged. Diagnostic-only shared create_app entry and Settings → Diagnostics workload UI, 180s actual preview inference/recording source path, JSON export and failure/cancel states, conservative config fingerprint. No physical driving routes, motor hardware, physical guard changes or approved numerical deadline. JS syntax PASS; actual app/browser/physical execution and mandatory CI NOT RUN. Full scope remains PARTIAL; no merge/deployment/promotion.

Source review refinement: bind cancel to the current run ID; render measurement summary, keep missing resource readings unknown; no idle status polling after terminal state; hash all shared Python source; distinguish wall-clock publication age from frame-progress age; include mean/median/P95/P99/max, process CPU and sampled RSS/temperature; handle partial recording start cleanup; verify iframe parameter consistency. Added real emulator browser scenario with a valid generated TFLite model/manifest, cancellation, fresh second run, actual full 180-second concurrent workload, no driving APIs, neutral virtual output, final report/screenshot desktop and mobile, and source settings/model integrity. Registered in existing AI/replay CI without shortening workload or deleting assertions. Test authored, NOT RUN locally. Browser JS syntax checked; exact candidate CI and independent artifacts still required.


### 2026-12-03 — owner-authorized main consolidation

Owner requests merge all to main. #152, #153, #155, #156 and #157 merged in dependency order; main ae7d8a75b4405e01e199732180955670fa3f6697. Version 1.2.0 remains candidate. Original #154 e0ac5318dcb79bd28abf055bbff1572d91c64f5a had five successful scoped workflows; independently inspected browser and AI artifacts 15601229120 and 15602513928, including 180.039s stationary emulator benchmark (14.97 camera FPS, 899 inference events, 712 recorded frames; hardware output not measured, qualification_granted=false). Reconcile exact #154 changes onto current main; only overlap is this append-only handover, both histories retained. No new runtime edits or safety changes in reconciliation. Combined candidate and mandatory CI/visual evidence pending; do not infer PASS from earlier branches. AI06 partial, physical admission remains blocked; no stable promotion, deployment or physical tests. Preserve original tracker denominators and physical gates.


### 2026-12-03 — combined AI06 forward-package ancestry correction

Owner reiterates main integration. Combined candidate 8f7939f775e54d7a824e8527e2a995cef988fe02: emulator browser 46928516487, diagnostics 46928516878, AI/replay 46928516457 and Windows Qt 46928516589 PASS; hardware-free regression 46928516594 FAIL in trainer-to-runtime manifest compatibility job 143630198576, step Verify actual forward candidate packages in baseline worktrees. Actual log confirms 7/7 manifest and 17/17 package unit tests PASS before forward-package check rejected PiSD baseline 0b63284d0c560541d1c954ba0dfac4e97caaebc7 as not first-parent ancestor. Cause: preceding main-first merges and combined candidate parent order displaced the declared immutable release baseline. Restore candidate-first lineage via original AI06 head e0ac5318dcb79bd28abf055bbff1572d91c64f5a as first parent and previous combined candidate 8f7939f775e54d7a824e8527e2a995cef988fe02 as second parent, retaining both histories and current main ancestry. Verified original first-parent chain includes the exact common declared baseline for all three 1.2.0 components. Only handover text changes; all runtime, test, workflow, package validator, version and historical note bytes preserved. Non-forced branch advance; exact successor CI required. Once qualified, integrate via non-forced fast-forward of main to the exact candidate (ordinary main-first merge commit would reintroduce the ancestry defect). AI06 physical admission remains blocked; no stable promotion, hardware operation or deployment. This is ancestry repair, not a package-gate waiver.


## 2026-12-03 — physical cockpit owner feedback (source preparation)

Owner requests BR01–BR04 fixes without testing first; STOP option A approved. Base 4dc0647dd590284adbed73eb91f8c89a8b3ff934; PiSD 1.2.0 unchanged. See [component note](../../PiSD/PATCH_NOTES/V17_PHYSICAL_COCKPIT_FOLLOWUP_20261203.md). BR02/BR03/BR04 source candidate only, physical preview admission unchanged, BR01 BLOCKED by AI06 physical safety gates. No tests, visual, owner acceptance, release, merge or deployment claim. Next: mandatory emulator and combined-source qualification, remaining parity/persistence and separate physical gates.

- Source follow-up: one-shot prediction visibility preference through confirmed Settings/Files and explicit Back to drive; stale/superseded STOP and changed model cancel visual resume. No testing/qualification performed. Existing physical gate preserved.
