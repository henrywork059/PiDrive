# V17-DC3 candidate: minimal HUD, capture and dual corridors

## Source and scope

- Candidate source base: DC1 commit `0b7a35c18df77d2dc74e17d848a56ac8072b8ccc`.
- Implements the approved V17-DC3 visual and capture presentation scope. DC3 formally depends on DC2; this isolated candidate still requires integration with the accepted DC2 result and re-verification.
- PiSD remains at its existing version. No schema, API, capture format, ZIP layout, trainer labels, AI authority, inference cadence, or camera behavior changes are included.

## Request and cause

The V17 camera stage still showed duplicate legacy meters and a stale AI caption over the image. The actual-command and raw-prediction guide controls were text-heavy, and capture outcome text remained inside the hidden legacy controller area instead of beside the relocated capture buttons. V17 users also needed visible, accessible distinction between confirmed command output and raw model prediction, including when capture was pending, unconfirmed, or complete.

## Files changed

- `PiSD/pisd/web/static/css/v17_cockpit_shell.css`
- `PiSD/pisd/web/static/js/ai_mode.js`
- `PiSD/pisd/web/static/js/manual_drive.js`
- `PiSD/pisd/web/static/js/v17_cockpit.js`
- `PiSD/pisd/web/templates/v17_ai_controller.html`
- `PiSD/pisd/web/templates/v17_manual_controller.html`
- `PiSD_Emulator/scripts/v17_m02_browser_ai_probe.py`
- `PiSD_Emulator/scripts/v17_m03_capture_probe.py`
- `PiSD/PATCH_NOTES/V17_DC3_MINIMAL_HUD_CAPTURE_GUIDES.md`

## Behavior changed

- In the V17 camera frame, hide only the legacy HUD caption, meters, and wheel readout. Preserve the legacy geometry and live image box; preserve those detailed controller surfaces in Classic.
- Present independent command-guide and raw-prediction guide switches as 44 px icon controls with solid/dashed source cues, accessible names, tooltips, pressed state, and a forced-colors text fallback. Command text names confirmed commands and does not claim measured motion. Raw AI text identifies predictions as not being motor commands.
- Keep the existing signed S/T values sourced from the latest confirmed command. Unknown command data remains unknown.
- Move the original capture status node into the existing capture dock rather than cloning it. Record and Snapshot reference the visible status. Camera, record, snapshot, and prediction actions remain owned by their existing controllers.
- Give capture failures a visible error treatment. The recording indicator retains the existing pending, unknown, active, finalizing, and off state machine; the red recording state and elapsed time remain based on confirmed active recording only.
- Replace the stale initial AI “model not running” caption with a neutral command-status check. Change the Manual guide toggle text only on V17; Classic retains its original wording and route.
- Update the browser probe to use the V17 Settings Saved Data page, which is the user-facing library in the shared cockpit. The probe finalizes the recording before creating a standalone snapshot folder, then checks download parity and guarded deletion.

## Verification performed

- `node --check` passed for `v17_cockpit.js`, `manual_drive.js`, and `ai_mode.js`.
- `python -m compileall -q PiSD/pisd PiSD_Emulator` passed.
- `PiSD_Emulator/scripts/test_emulator.py`: 15 tests passed.
- Targeted real-browser M03 capture probe passed with hardware disabled. It covered capture pending/error/recovery, confirmed recording and elapsed timer, unknown status and recovery, STOP while recording, Manual-to-AI recording continuity, snapshot capture, 44 px and responsive placement checks, visible status, independent guide toggle states, ZIP CRC and exact UI/API ZIP member parity, manifest/frame/image validity, manual-command label parity, Saved Data filtering/download, cancel confirmation, and confirmed deletion. Browser page errors: none.
- `git diff --check` passed.
- The full `test_frame_browser.py` run stopped at its M01 assertion that `#manualDriveShell` is visible. In this DC1 source, the shell is nested under `.v17-controller-support`, which is hidden; the failure occurs before the M02/M03 calls. This candidate does not change that wrapper or the M01 probe. The root agent reports a separate DC1 follow-up is addressing the comparator.
- `test_ai_browser_scenarios.py` could not start because TensorFlow is not installed in the shared environment (`ModuleNotFoundError`). Consequently, the trained-model M02 dual-corridor runtime scenario and trainer import were not run here.

## Limits and integration

### DC2-integrated candidate status (2026-11-30)

- Integrated code candidate is commit `786711150fe01e33c9a9d6dc39ab5596c0e9e731` (tree `89c5075f3cf1593da21515ff3c48993e2787683b`). The documentation checkpoint was recorded in local commit `5643f7fee1e983a1f8b859939417edf118399e34` (tree `f7641f59b01d9a5f3d1f995e74d3c071d61aff66`) on branch `integrate/v17-dc3-on-dc2`; the integrated code is based on merged DC2 source `f1ccb93b5721706be6a81c82974e327e0af88e1`. The legacy candidate source above is historical; only the DC3-owned delta was transferred.
- M03 pending-error probe now pumps Playwright callbacks with a bounded monotonic deadline before asserting exactly one held recording-start route.
- On the integrated source, M03 capture browser, M02 authority/replay browser, and the full frame-browser suite are NOT RUN beyond launch: the Playwright Chromium Headless Shell revision 1161 executable is absent. The real piTrainer import path is NOT RUN. Exact-head CI and inspection of its artifacts remain required; ZIP parity alone is not trainer-import evidence.

- All executed runtime checks were virtual and hardware-disabled. No physical vehicle, camera, motor, release qualification, or production cutover was tested or approved.
- The targeted M03 browser check verifies recording labels and ZIP contents; it does not claim a trainer import result.
- DC3 formally follows DC2. The candidate edits presentation files that DC2 may also touch; resolve conflicts against the integrated DC2 state and rerun applicable checks before proposing integration.
- No PR, merge, push, or version promotion was performed.


## DC3 integration checkpoint after DC2 merge

- Live main was verified at DC2 merge `f1ccb93b5721706be6a81c82974e327e0af88e1`; its tree matches the DC2 follow-up source tree. This integration worktree starts from the equivalent local DC2 tree (base `b93f304d87a80fd7dc0180fa3ffeb455f602bf79`, tree `9af0e0c19e3aea52cabb7cfa9d981afd795745b4`) and transfers only the DC3-owned delta from stale candidate `9a4ee631c26c7911cba5cb288656a525cf4c1e74`; it does not replay old DC1/DC2 files wholesale.
- DC3 changes touch shared cockpit CSS/JS/templates and emulator M02/M03 probes. The three-way transfer applied cleanly except a Saved Data probe conflict. Resolution retains DC2's guarded Settings link, waits for the current `Saved settings loaded.` signal and selects Saved Data by accessible role; the DC3 capture-library flow adds a fresh list refresh after switching the item filter.
- Current local integration branch: `integrate/v17-dc3-on-dc2`; integrated source commit `b0d8b1a8b063113dc31373a0994d791ea3270fc6`, tree `3858af2a6b1d5410eb45b5eab6b055c1241402c0`. Requirement stage: implementation present; integrated source candidate present; exact-head software qualification pending until full applicable CI and actual artifact review. D05/D06 design acceptance, owner acceptance and physical/release gates remain OPEN. D01–D10 denominator remains 10; DC denominator remains six (DC0–DC2 are merged/software-qualified on main, DC3 local candidate, DC4/DC5 open).
- Pending evidence: candidate-source M02/M03 browser/emulator suites, the full registered frame-browser suite, hardware-free regression, Windows native Qt, cross-platform observer diagnostics, exact artifact hashes/CRC/manifests/screenshots and visual inspection. Previous DC3 candidate evidence is historical and does not qualify this integrated source.
- No version, schema, API, capture format, recording ZIP layout, trainer labels, inference cadence or camera behavior change is intended. No physical car/GPIO, owner acceptance, release qualification, deployment or stable promotion is performed or authorized.

### Integrated local check attempt (2026-11-30)

- Merged DC2 base: `f1ccb93b5721706be6a81c82974e327e0af88e1`, tree `9af0e0c19e3aea52cabb7cfa9d981afd795745b4`. Local integration branch is `integrate/v17-dc3-on-dc2`; source integration commit `b0d8b1a8b063113dc31373a0994d791ea3270fc6`, tree `3858af2a6b1d5410eb45b5eab6b055c1241402c0`. Any published PR head will include this code plus its exact-head CI artifacts.
- PASS locally on the integrated candidate: `node --check` for the three changed JavaScript controllers; `python -m py_compile` for the changed M02/M03 probes; `python -m compileall -q PiSD/pisd PiSD_Emulator`; `git diff --check`; `node PiSD/scripts/test_v17_transition.cjs`; and `/workspace/scratch/775ceb888b0b/venv/bin/python PiSD_Emulator/scripts/test_emulator.py` (15 tests, hardware/GPIO disabled).
- The first emulator unit-test invocation used system Python and stopped at missing Flask; rerunning the same command with the project venv passed all 15 tests. This is an environment-selection failure, not a product failure.
- `PiSD_Emulator/scripts/test_frame_browser.py` and `test_ai_browser_scenarios.py` both stopped at `pw.chromium.launch()` before any browser case executed: Playwright could not find `chromium_headless_shell-1161/chrome-linux/headless_shell`. The available `/usr/bin/chromium` wrapper is broken because `/opt/codex/browsers/chromium` is absent. Therefore integrated M03 capture browser checks and AI M02 authority/replay scenario are NOT RUN locally; the AI scenario's relocated piTrainer import is also NOT RUN. Do not infer trainer-import qualification from ZIP/member parity.
- These browser gates remain required on the exact published PR head, where CI installs its pinned Chromium. Until those runs and their artifacts are inspected, D05/D06 software qualification remains PENDING/PARTIAL. Visual acceptance, D01–D10 owner acceptance, physical tests, release qualification and deployment remain OPEN/NOT AUTHORIZED. No version marker changed.

## Final exact-head qualification and merge — 2026-11-30

- PR #130 merged to `main` as `b3074c30d8de80fafbf5b171cf797ea8ddfca662`. Exact qualified PR source: `30773bf312d3e4ec287b23c098b0fb1358361fe1`, tree `dcfd79992e37e430475f72b5850f89a9b4fbe504`; base DC2 main `f1ccb93b5721706be6a81c82974e327e0af88e1`. Post-merge `main` was confirmed identical to the merge SHA.
- Exact-head PASS: Windows native Qt run 46324888145; emulator AI/replay 46324888213; emulator browser/frame-browser 46324888126; cross-platform diagnostics 46324888296; hardware-free regression 46324888242. Performance Update 1 46324888210 and RC06–08 release qualification 46324888115 were branch-guard SKIPPED, not PASS.
- Artifact 15336315186 digest `sha256:9701121d8c9dbab22e0b11516b93e20150379c8de44fdb5e71c0e914ce3e2ee1`; reports bind to exact PR head, hardware is disabled, and reported M03 screenshot hashes match and PNGs decode.
- M03 API and Saved Data UI ZIPs both hash to `25ffd938aef670da631ddaa415303274bab9c33e0c45ab72497b381973cbd6c3`; CRC passes. Archive has 37 members including 32 decodable JPEGs. piTrainer service import PASS using `session_service.list_sessions` and `record_loader_service.load_records_dataframe`: 32/32 rows from labels, frame path/sequence mapping, steering/throttle and nested training label parity, all image files present and decodable.
- This archive contains only zero steering/throttle Manual `manual_command` labels; recording continued while mode switched to AI, but it does not qualify AI-origin label semantics or the broader across-mode parity gate. piTrainer GUI import was NOT RUN because PySide6 is absent from system Python and the project venv. Overall D05/D06 requirement status remains PARTIAL despite scoped software PASS. Design/owner acceptance, physical testing, release qualification and deployment remain OPEN/NOT RUN; no version marker changed.
