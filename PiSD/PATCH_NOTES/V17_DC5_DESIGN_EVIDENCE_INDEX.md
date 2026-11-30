# V17 DC5 design evidence index — implementation checkpoint

Date: 2026-11-30. **DC5 evidence index merged and scoped software-qualified; D01–D10 design and owner acceptance remain OPEN.**

## Request and scope

Implement a repeatable, source-bound index for the real browser evidence produced by the registered V17 frame-browser suite. Preserve the approved D01–D10 denominator and keep software evidence separate from design and owner acceptance. Scope is limited to the emulator evidence harness and this note; no PiSD runtime, Settings/calibration, configuration, version, motor, camera, or release behavior changed.

## Starting state

- Base: live `main` at `10354e7c6ae5ec14826fe5394727e4aa5a247c6e` (DC4 merged).
- Branch: `feature/v17-dc5-acceptance`.
- DC5 is based on the integrated DC4 source. It did not edit the Settings/calibration files changed by DC4.
- Open CI1/core proposal PRs #120–124 are on older bases and were not integrated. No live DC5 PR existed when work began.

## Changes

- Added `PiSD_Emulator/scripts/v17_dc5_evidence_index.py`. After registered frame-browser probes complete, it requires the expected M0/M01–M06 JSON reports and exact revision; rejects hardware-enabled evidence and report errors; verifies report-bound screenshot/ZIP hashes (including generic filename-to-hash maps); decodes actual PNG content and records dimensions/hashes; verifies each ZIP CRC and records archive hashes plus member names.
- The generated `v17-dc5-evidence-index.json` maps each D01–D10 to its supporting reports and review focus. It always leaves design and owner acceptance OPEN and states that artifact validation does not interpret pixels or establish acceptance.
- D05 is deliberately marked PARTIAL in this frame-browser index. It records only guide-toggle visibility from M01 shell evidence and Manual-origin capture labels from M03. The separate AI/replay artifacts `v17-m02-browser-authority.json`, `v17-m03-active-ai.json`, and `v17-m03-active-ai-recording.zip` are not bundled/indexed here; they must be reviewed for source, reverse/stale suppression, geometry semantics, and AI-origin labels.
- Wired the index generation into `PiSD_Emulator/scripts/test_frame_browser.py` after all V17 evidence probes. Existing tests, workloads, limits, hardware settings, and CI thresholds were not changed.
- Added nine focused validation tests in `PiSD_Emulator/scripts/test_v17_dc5_evidence_index.py` for successful indexing without acceptance claims, stale revision rejection, hardware-flag policy, screenshot-map and report-bound hash mismatches, PNG format validation, and ZIP CRC failure.

## Verification performed

- `python -m py_compile` on the index, its focused test, and the modified frame-browser runner — PASS.
- `python PiSD_Emulator/scripts/test_v17_dc5_evidence_index.py` — 9/9 PASS.
- `git diff --check` — PASS.
- Full `test_frame_browser.py` — NOT RUN locally because the pinned Playwright executable was absent. Exact combined-source CI PASS on head `66f78f9302489cbc71b9a7e47cfc2634a9dd4df7`: browser acceptance 46331818309; browser diagnostics 46331818322; AI/replay 46331818306; Windows Qt 46331818304; hardware-free regression 46331818316.
- Browser artifact 15338547174, SHA-256 `150aa4eb36f6626bce3fa8426a2474cd7f45a35aa3ddc9899589f55bf27417e7`, independently inspected. Manifest/index bind to the exact head with hardware disabled; 9 reports, 54 PNGs and 4 ZIPs passed indexed hashes/format checks; all ZIP CRCs passed; D01–D10 denominator retained; D05 PARTIAL. RC06–RC08 run 46331818338 was SKIPPED. The performance qualification workflow was not triggered for this DC5 candidate.

## Status and limits

- Code stage: merged in PR #133 as `bb74701ac607e8b0f4e80fe087173aecfdc0f405`; exact-head scoped software checks PASS on `66f78f9302489cbc71b9a7e47cfc2634a9dd4df7`. This is not design or owner acceptance.
- D01–D10 design and owner acceptance: OPEN. Artifact review verified source binding and integrity, but the index cannot interpret pixels or establish acceptance.
- D05 remains requirement-level PARTIAL. The M02 HTTP authority report is not evidence for corridor semantics, and the AI/replay artifacts listed above are separate from this index. Do not infer reverse/stale suppression, source correctness, geometry parity, or AI-origin recording labels from this index.
- The exact-head browser/native/regression suites listed above passed. RC06–RC08 were skipped, and the performance qualification workflow was not triggered; neither is counted as PASS.
- No physical vehicle/camera/motor, production cutover, stable promotion, release, deployment, or owner acceptance was tested or authorized.
