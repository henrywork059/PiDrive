# V17 DC5 design evidence index — implementation checkpoint

Date: 2026-11-30. **DC5 evidence-index implementation candidate only; not integrated with DC4 and not acceptance-qualified.**

## Request and scope

Implement a repeatable, source-bound index for the real browser evidence produced by the registered V17 frame-browser suite. Preserve the approved D01–D10 denominator and keep software evidence separate from design and owner acceptance. Scope is limited to the emulator evidence harness and this note; no PiSD runtime, Settings/calibration, configuration, version, motor, camera, or release behavior changed.

## Starting state

- Base: live `main` at `0ee62c0241051477c48f197f5ad1bd95c559457f` (post-DC3 documentation merge).
- Branch: `feature/v17-dc5-acceptance`.
- DC4 has a separate coding branch and owns Settings/calibration implementation. DC5 did not edit its files.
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
- Full `test_frame_browser.py` — NOT RUN locally. The pinned Playwright executable expected at `/home/agent/.cache/ms-playwright/chromium-1161/chrome-linux/chrome` is absent. Exact candidate CI must exercise the integrated path after DC4 is combined.

## Status and limits

- Code stage: implementation present on this branch; not merged, not exact-head qualified, and not combined with DC4.
- D01–D10 design status: OPEN/UNVERIFIED pending matched screenshot and workflow review plus explicit owner walkthrough. The index can confirm artifact integrity and organize evidence; it cannot decide whether pixels satisfy the approved design.
- D05 remains requirement-level PARTIAL. The M02 HTTP authority report is not evidence for corridor semantics, and the AI/replay artifacts listed above are separate from this index. Do not infer reverse/stale suppression, source correctness, geometry parity, or AI-origin recording labels from this index.
- DC5 depends on DC4. Run the full registered browser/native/regression and unchanged strict performance/resource gates against the combined source before describing DC5 software qualification. Branch-guarded or skipped runs remain SKIPPED.
- No physical vehicle/camera/motor, production cutover, stable promotion, release, deployment, or owner acceptance was tested or authorized.
