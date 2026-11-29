# V17-DC2 integrated joystick and contextual authority — 2026-11-30

Status: local integration candidate on top of merged main `4ca04b3583b5695c9b7c0ec8872c88457cf3fce5` (tree `51f1b45c92a235bec884e78ad5dd0d562f8d326a`). The source DC2 commit is `21bb5a2f3937f24c0c6d23a23056e31fc5572a18`, originally based on DC1 source `0b7a35c18df77d2dc74e17d848a56ac8072b8ccc`. This integration transfers DC2-owned behavior only and retains merged DC1 review fixes. No push, PR, merge, version promotion, deployment, hardware test, or owner acceptance is included.

## Request, inspected state, and source scope

DC2 integrates the original Manual/AI joystick controls into the shared V17 shell and presents AI preview, drive, and stop through one contextual action. The backend authority, lease, epoch, fence, watchdog, STOP, consent and safe recovery contracts remain authoritative. Root authorized only local integration work from the exact merged DC1 main commit.

Inspected before integration:

- `AGENTS.md`, `INSTRUCTIONS.md`, and `project_sources/01-PiDrive_Development_Workflow.md` in the integration repository; the workflow’s exact-head, preserve-negative-evidence, integrated-browser, and separate software/visual/owner status requirements were followed.
- Original approved V17 requirements in `docs/roadmaps/PiSD_V17_Consolidated_Cockpit_Plan.md` and `docs/roadmaps/PiSD_V17_Cockpit_Design_Completion_Plan.md`, including authority, STOP, transition, release/cancel/blur/visibility/navigation, fault/refusal, and visual acceptance gates.
- Latest DC1 patch note `PiSD/PATCH_NOTES/V17_DC1_SHARED_CAMERA_FIRST_SHELL.md` and the three preceding qualification notes `V17_M07_QUALIFICATION_CHECKPOINT.md`, `V17_M06_PHYSICAL_OVERLAY_CHECKPOINT.md`, and `V17_M05_CALIBRATION_CHECKPOINT.md`; M04 was also read for its STOP guarded settings route.
- Live merged PR #128 final source head `372ee6981170cea0c8cf80a3bf4a46fc4c256151`, tree `51f1b45c92a235bec884e78ad5dd0d562f8d326a`; merge commit `4ca04b3583b5695c9b7c0ec8872c88457cf3fce5`, same tree. The local `origin/main` ref was still at pre-merge `a6b8aaef5822255bb3eb7df545eb728e831fa788`, so the explicit merged PR head and merge SHA supplied for this task were used.
- DC2 source commit `21bb5a2f3937f24c0c6d23a23056e31fc5572a18` and parent `0b7a35c18df77d2dc74e17d848a56ac8072b8ccc`. No open DC2/DC3 PR head was found in the live repository review. DC3 was not edited.

The integration worktree is `worktrees/pisd-v17-dc2-integration`, branch `integrate/v17-dc2-joystick`, based on exact merge `4ca04b3…`. M01 comparison already contains DC1’s corrected contract: Classic asserts `#manualDriveShell`; V17 asserts `body[data-pisd-v17-ready=true]` and visible camera stage/frame. It was preserved without a redundant edit.

## Conflict resolution and preserved DC1 fixes

The DC2 transfer conflicted in `ai_mode.js` and `v17_m02_browser_ai_probe.py` because the old DC2 branch predates merged DC1 follow-ups. Those conflicts were resolved manually:

- Kept DC2’s V17 contextual primary action and joystick lock/accessibility behavior.
- Preserved DC1’s `previewAllowsManualConsent`: during healthy, unarmed AI preview, the explicit Manual checkbox remains visible and unchecked; AI-drive, safety-latch, camera-fault, offline, and unsafe readiness states keep consent hidden. The existing first-input refusal while AI drive owns authority remains covered.
- Preserved the STOP guarded Settings > Driving route to Classic AI `#aiCorrectionTab`, including its selected correction state and neutral acknowledgement behavior.
- Preserved reverse prediction suppression through guide toggles until a fresh forward prediction.
- Removed DC2’s stale click on hidden `#aiManualDriveTab`; the probe checks the relocated active joystick instead.
- Kept the DC1 sizing, STOP-target and current `.v17-controller-support` changes. No DC1 P2 behavior was reverted or duplicated.

Review also found that Space STOP could race a pending `startAI()` config save: the former direct stop requests did not advance the V17 client generation, so a late `/api/ai/start` remained possible. V17 AI Space STOP now uses a separate transition `spaceStop()` path. It invalidates pending start generations, invokes AI STOP then submits the independent control STOP before awaiting either response, requires exactly one of each in browser scenarios, and confirms only after both acknowledgements (including neutral motors, no manual lease and AI idle/output disabled). Each acknowledgement has a 5 s timeout; unknown/refused feedback stays locked, pending motion is drained and followed by another STOP pair, and a fresh acknowledged Space STOP is required for recovery. The control STOP retains the `space-global-stop` diagnostic reason; guarded navigation/settings keeps its own `v17-navigation` reason. Space STOP remains independent when guarded navigation/settings is already active. Classic and other non-V17 routes keep their existing global Space STOP behavior. No backend endpoint or authority protocol changed.

## Files changed

- `PiSD/pisd/web/templates/v17_cockpit.html`
- `PiSD/pisd/web/static/css/v17_cockpit_shell.css`
- `PiSD/pisd/web/static/js/v17_cockpit.js`
- `PiSD/pisd/web/static/js/manual_drive.js`
- `PiSD/pisd/web/static/js/ai_mode.js`
- `PiSD/pisd/web/static/js/global_space_stop.js`
- `PiSD/pisd/web/static/js/v17_transition.js`
- `PiSD/scripts/test_v17_transition.cjs`
- `PiSD_Emulator/scripts/v17_shell_probe.py`
- `PiSD_Emulator/scripts/v17_m02_browser_ai_probe.py`
- `docs/roadmaps/PiSD_V17_Cockpit_Design_Completion_Plan.md` — current single V17 milestone tracker updated from merged DC1 status.
- This patch note

## Behavior changed

- Both V17 modes relocate the existing joystick DOM node to the shared bottom-right dock. Existing pointer, touch, keyboard, direction/reverse, release and blur handlers remain the controllers. The pad provides direction/release/STOP descriptions and `aria-disabled` state.
- The AI cockpit presents **Start AI preview** without drive consent, **Start AI drive** after explicit motor confirmation, and **Stop AI** during an active preview or drive. It retains existing readiness and safety-latch gates; legacy controls remain available on Classic routes.
- Manual joystick input remains locked until explicit motor authorization. AI preview remains motor-output disabled and does not implicitly grant Manual or AI drive authority.
- V17 Space STOP cancels a start waiting on config persistence, drains pending motion requests, checks backend neutral/AI idle acknowledgement, and remains independent of an in-flight guarded navigation STOP. A failed or unknown STOP leaves the transition locked and the AI start action visibly disabled. A new, acknowledged STOP explicitly recovers the client; no auto-resume occurs.
- Space STOP browser tests assert one AI STOP and one control STOP without relying on browser network-event order. During the held-AI-response case, the control STOP returns exact neutral/AI-idle acknowledgement while AI STOP is still held; the test releases/checks the AI response afterward, then releases held config and asserts no late `/api/ai/start`.

## Verification performed

- `node --check` for `ai_mode.js`, `manual_drive.js`, `v17_cockpit.js`, `global_space_stop.js`, and `v17_transition.js` — passed.
- `python -m py_compile` for `v17_m02_browser_ai_probe.py` and `v17_shell_probe.py` — passed.
- `node PiSD/scripts/test_v17_transition.cjs` — passed acknowledgement, pending drain, duplicate navigation, refusal/retry, unknown outcome, stale acknowledgement, scoped renewal, and Space STOP during an already pending guarded transition.
- `PiSD_Emulator/scripts/test_emulator.py` — 15 tests passed, with hardware/GPIO disabled.
- Focused real-Keras Chromium command: `PISD_EMULATOR_EVIDENCE=/tmp/pisd-v17-dc2-final-focused3 /workspace/scratch/775ceb888b0b/venv/bin/python PiSD_Emulator/scripts/test_ai_browser_scenarios.py` — `Ran 1 test in 46.299s` / OK. Its M02 report (`revision: null`, local-only, 20 cases, `errors: []`) includes separate no-consent preview and explicit-consent drive config-save races; both STOP endpoints, control neutral ack while AI STOP is held, no later `/api/ai/start`, AI/control STOP refusal and lost-feedback lockout, and explicit recovery. Contextual AI Stop response/readback, preview Manual consent, takeover refusal/fresh acceptance, Settings pause/no auto-resume, delayed manual request 409, recording/archive, camera fault/rearm and reverse manual-prediction assertions also passed. JSON and screenshots in `/tmp/pisd-v17-dc2-final-focused3` are local run artifacts, not commit-bound evidence.
- Final focused real-Keras rerun after preserving the legacy Space STOP diagnostic request reason and adding exact request-body assertions: `PISD_EMULATOR_EVIDENCE=/tmp/pisd-v17-dc2-final-focused5 /workspace/scratch/775ceb888b0b/venv/bin/python PiSD_Emulator/scripts/test_ai_browser_scenarios.py` — `Ran 1 test in 45.035s` / OK. M02 report `revision: null`, `hardware_enabled: false`, `errors: []`, `page_errors: []`; the held-config scenarios assert control STOP body `{reason:"space-global-stop",keep_ai_preview:false}`.
- Final focused rerun after the bounded route-callback event-pump helper was applied to all three held-config assertions: `PISD_EMULATOR_EVIDENCE=/tmp/pisd-v17-dc2-final-focused6 /workspace/scratch/775ceb888b0b/venv/bin/python PiSD_Emulator/scripts/test_ai_browser_scenarios.py` — `Ran 1 test in 45.401s` / OK. M02 report `revision: null`, hardware disabled, 20 cases, `errors: []`, `page_errors: []`; Playwright still emits the unresolved internal route-task cancellation described below.
- Final focused rerun after the same bounded event-pump helper was added before the Settings-pause held-STOP assertion: `PISD_EMULATOR_EVIDENCE=/tmp/pisd-v17-dc2-final-focused7 /workspace/scratch/775ceb888b0b/venv/bin/python PiSD_Emulator/scripts/test_ai_browser_scenarios.py` — `Ran 1 test in 43.414s` / OK. M02 report `revision: null`, hardware disabled, 20 cases, empty `errors`; the successful run still emits the unresolved internal Playwright route-task cancellation described below.
- The screenshot `v17-m02-ai-preview-manual-consent.png` (1440x1000; SHA-256 `33758dbb2238f767604f0109c976185862daf193c02d20e49f6a62b0cdcea081`) was visually inspected. The unchecked Manual consent card extends beyond the camera’s right edge and overlaps its lower-right boundary; contextual Stop AI also covers the camera boundary. A transient Space STOP status banner overlays the mode-selector area. The full-suite portrait capture shows substantial unused vertical space and the duplicate road-guide/distance caption. These are open visual findings, consistent with DC1’s prior overlap finding; no D01–D10 or owner visual acceptance is implied.
- `git diff --check` — passed on the final source/probe and note changes before commit.
- An earlier registered full run before the final M02 probe additions passed (`Ran 1 test in 347.499s` / OK, hardware disabled, report revision null). The settled-probe run before the shared route-callback helper also passed (`348.634s` / OK). Its 10 JSON reports all had `revision: null` and empty `errors`/`page_errors`; all 51 PNGs decoded and matched report SHA-256 references, and all four ZIP CRC checks passed. A full run after the bounded helper was applied to the three config-save cases passed (`350.791s` / OK); the same pump was then added before the Settings-pause held-STOP assertion. Final registered run: `PISD_EMULATOR_EVIDENCE_DIR=/tmp/pisd-v17-dc2-frame-final5 /workspace/scratch/775ceb888b0b/venv/bin/python PiSD_Emulator/scripts/test_frame_browser.py` — `Ran 1 test in 351.636s` / OK, hardware disabled. All 10 JSON reports have `revision: null` and empty `errors`/`page_errors`; all 51 PNGs decode and match SHA-256 references; all four ZIP CRC checks pass. These reports are local-only and not commit-bound evidence.

Preserved test-attempt negatives: earlier local probe runs exposed a stale “Start AI drive” assertion while healthy AI preview correctly displayed Stop AI, a Playwright route-callback wait that did not pump the sync event loop, missing live preview after an attempted reload-based recovery, an unsupported `browser.new_page()` context call, a repeated test STOP inside the intentional 300 ms Space de-duplication window, and a network-order-only assertion that observed control request before AI despite both being submitted concurrently. The first focused rerun after the final STOP request-body change also failed at the held-config count: `expect_request` had returned before its synchronous route callback populated the Python list. A bounded monotonic pump helper (1 s deadline, 10 ms Playwright wait steps) now waits for all three config-save route callbacks and the held Settings-pause STOP callback while retaining each exact `len(routes)==1` assertion; subsequent focused runs above passed. The failed run's `CancelledError` followed test abort with the deliberately held route still pending and is distinct from the unresolved trace after a successful workflow below. The final probe asserts exactly one endpoint request each and proves neutral control ack while AI response is held. These were test-contract/synchronization issues; no product assertion was removed. The old pre-merge DC2 M01 `#manualDriveShell` expectation is superseded by the merged DC1 M01 readiness/stage contract noted above.

The successful focused run console prints `asyncio.CancelledError` from Playwright’s internal `Page._on_route` task near the end of the workflow. JSON reports `revision: null`, `errors: []`, and `page_errors: []`. A separate diagnostic wrapper observed 25 route callbacks begin/return and none raise, but could not identify the canceled internal task. The failed first body-reason rerun also printed a cancellation after aborting with an intentionally held route; that aborted-run cleanup trace does not explain the trace from the successful run. Record the successful-run trace as an unresolved test-runner teardown limitation, not product PASS/FAIL; it was not suppressed.

## Milestone and acceptance status

Keep the original six-part DC denominator (DC0–DC5):

| Part | Software / integration state |
|---|---|
| DC0 | Baseline complete. |
| DC1 | Shared camera-first shell merged in PR #128 at `4ca04b3583b5695c9b7c0ec8872c88457cf3fce5`; software-qualified. |
| DC2 | Integrated local candidate; focused and registered full browser suites pass, awaiting PR/merge. |
| DC3 | Candidate remains separate and unintegrated. |
| DC4 | Open. |
| DC5 | Open. |

The overall DC denominator remains 6. DC0 and DC1 are integrated/software-qualified on main (2/6). DC2 is integrated/software-qualified on this local candidate but not merged; therefore 3/6 milestones have candidate software qualification while main remains at 2/6. DC3 remains separate and DC4/DC5 remain open. V17 D01–D10 design acceptance remains OPEN. Visual review is partial: duplicate road-guide caption, unused portrait space, consent-panel/camera overlap, and transient STOP-status overlap remain unresolved. Owner acceptance, physical motor testing, release qualification and deployment are NOT performed/NOT approved. Existing M00–M07 scoped software evidence is historical base-branch evidence, not acceptance of this new DC2 integration candidate. PiSD version markers remain unchanged.

## Limits and next steps

- Use emulator virtual output only. No physical motor, GPIO, release or production-promotion claim is made.
- Review final exact candidate/tree and its local browser/emulator result before the separate PR/merge. The full run is a scoped software PASS; it does not represent owner design acceptance or exact-commit evidence because the local reports record `revision: null`.
- Revisit the lower-right consent/camera overlap and the remaining D01–D10 visual findings in a separately accepted design review.

## PR review correction — concurrent Space STOP safety

The PR review identified two races in the integrated client. An older Settings pause could finish after a newer Space STOP failure and clear the lock; and an unresolved motion request could keep the Space STOP in-flight promise alive forever, preventing another emergency STOP attempt. The transition controller now generation-fences pause completion and failure status against newer emergency STOPs. Pending-motion draining has a bounded 1 s deadline; timeout preserves the uncertainty lock and reports failure, while clearing the in-flight marker allows a later Space press to submit fresh AI and motor STOP requests. The delay is injectable only through the controller factory options for deterministic focused tests; runtime default is 1 s.

Files changed for this correction: `PiSD/pisd/web/static/js/v17_transition.js`, `PiSD/scripts/test_v17_transition.cjs`, and this note. Verification performed: `node PiSD/scripts/test_v17_transition.cjs` passed, including regression checks for a failed Space STOP racing an older pause, bounded drain timeout, retained motion lock, and fresh STOP requests on retry; `git diff --check` passed. Full PR CI must be rerun for the updated head before merge. No physical hardware was used.
