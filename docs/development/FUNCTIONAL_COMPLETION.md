# Functional completion and development operating standard

Adopted as a documentation proposal on 2026-11-29 in response to the owner's request to prevent recurring PiDrive development failures. This standard supplements AGENTS.md and original owner-approved requirements. It grants no implementation, merge, version, release, hardware or deployment authorization. Applicable once adopted; latest explicit owner decisions and stricter safety/acceptance requirements prevail.

## 1. Objective, scope and priority

Deliver a working, usable product, not a high number of patches, tests, documents or closed tickets. Active production components: PiSD, PiServer and piTrainer. PiSD_Emulator is the active isolated development/qualification companion; it may be changed when authorized or necessary within authorized integration scope. PiBooter, CustomTrainer, CustomDrive and legacy piCar remain inactive/reference unless expressly reactivated. Preserve component boundaries.

Priority: (1) safety/security/data integrity and actual blocking failures; (2) complete authorized missing core workflows and approved design; (3) integration and reliability; (4) mandatory qualification; (5) optional optimization/refinement only when separately justified and authorized. Do not start unrelated new features or open-ended research while authorized core functionality is incomplete. Necessary measured performance fixes and existing mandatory testing are not optional. Never postpone a safety-critical prerequisite to improve progress metrics.

## 2. Requirement-level definition of done

At task entry recover original owner decisions and canonical requirements, including accepted corrections and explicit exclusions. Assign stable existing IDs; don't renumber or silently reduce the denominator. Translate each into observable acceptance criteria and an end-to-end workflow with expected failure states. Map every old function to its new location when replacing a UI. Mark unapproved decisions OPEN and avoid inventing requirements.

Use this record for each applicable requirement (not each commit):

| Requirement / owner source | Observable outcome and workflow | Implementation | Integration | Software qualification | Design/UX verification | Owner acceptance | Physical/release gate | Evidence SHA/run/artifact; outstanding issue |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| existing ID | exact condition | NOT STARTED | NOT RUN | NOT RUN | NOT RUN | OPEN | OPEN or justified N/A | next action |

Allowed evidence states: NOT STARTED, IMPLEMENTED, PARTIAL, BLOCKED, NOT RUN/UNVERIFIED, PASS, FAIL, N/A with reason. Use scoped PASS only for the exact dimension tested; don't conflate statuses. A requirement is complete only when every applicable gate is satisfied, including owner acceptance where required. Owner acceptance is explicit and scope-specific, never inferred from authorization to implement, a merge, a green run, or silence. For non-visual requirements justify design N/A; for hardware-free scope separate physical/release gates and do not call physical readiness complete. Preserve past scoped counts rather than retroactively converting them into failures or product acceptance.

Report original requirement count, implementation/integration counts, qualified scope, design-verified scope, owner-accepted scope, and open/blocked IDs with reasons. Use only meaningful denominators; do not report a combined percentage that hides unverified dimensions. 56/56 and 9/9 historical software scope and V17 M00–M07 8/8 software scope remain valid as recorded, not proof of finished product. V17 D01–D10 design acceptance and DC0–DC5 corrective work remain separate.

## 3. Functional-first execution loop

1. Check live main and exact intended branch/PR, concurrent work, versions, latest component note plus preceding three. Read actual launchers, contracts and original requirements. Reproduce real behavior in an isolated environment; record observed vs inferred facts.
2. Establish observable acceptance and a bounded task plan. Group dependent changes across authorized milestone boundaries when technically appropriate. Prefer an entire usable workflow over isolated controls, scaffolding, audits or docs-only progress. Do not broaden component or policy scope without authorization.
3. Implement a coherent vertical slice (UI -> route -> service -> persisted/output state -> readback). Use targeted local/CI tests early; validate at the first safe opportunity. For an explicit redesign preserve behavior, data and safety, not obsolete presentation. Reuse qualified backend logic; don't layer needless panels, handlers or polling onto the old experience.
4. Exercise the actual integrated application. Inspect rendered output and real response/state. Verify normal, empty, invalid, interrupted, retry and restart paths and adjacent workflows. Correct failures, then compare to prior accepted code and requirements.
5. Run all registered applicable mandatory suites and exact combined qualification at coherent checkpoints; add focused regressions for each defect. Do not skip mandatory gates, relax assertions, or infer applicability from a stale matrix. If existing plan requires per-milestone tests, retain them.
6. Record concise evidence and status in the canonical tracker, patch notes and handover. Commit meaningful coherent changes; avoid version increments solely for notes, tiny fixes or reruns. Continue the next authorized milestone when dependencies are satisfied; don't seek routine re-approval for explicitly authorized scope. Stop at explicit stopping boundaries, genuine safety/policy blockers or unavailable capabilities; disclose partial work rather than imply completion.

While CI runs, work on independent authorized tasks (source/diff review, local tests, evidence inspection, traceability, integration planning). Recheck at meaningful checkpoints; do not edit the exact candidate under test, cancel a useful run just to publish another, or repeatedly poll without useful work. A successor SHA needs its own applicable qualification; distinguish tested source and docs-only checkpoint. If nothing independent is safely available, report exact pending run and stop; no fictitious background progress. Follow owner instructions that explicitly restrict a task to verification-only.

## 4. Real workflow and visual gates

For operator UI, test actual browser/native Qt, not source or mocked success alone. Reuse existing approved visual baselines unchanged; build matched before/after screenshot sets for new designs with exact candidate, state, viewport, theme, OS/runtime and artifact identity. Inspect actual images for layout, hierarchy, legibility, fonts/glyphs, target placement, clipping, duplicate controls, visible focus and task flow. A valid PNG/hash or automated geometry PASS alone is not design acceptance. Evaluate normal healthy state and meaningful pending/offline/fault/empty states; never hide safety or uncertainty for aesthetics. Preserve applicable 44px targets, accessibility names, keyboard/focus, touch and existing responsive criteria. Verify actual native realized viewport, not requested geometry; report limitations.

Representative active-component journey inventory for future authorized audits (not an assertion of current defects or authorization to implement):
- PiSD: real camera, safe Manual and AI control/override/STOP/recovery, recording/snapshot/download, settings/model/calibration apply/restart, compatibility and fault behavior.
- PiServer: actual camera/preview, ownership, manual/AI workflows supported by the runtime, STOP/rearm, configuration and recording/model management, dashboard/accessibility.
- piTrainer: real recordings import -> Data -> Preprocess -> Train -> Validate/Edit in Data -> Export -> TFLite Check; identity, labels and manifest, persistence, native layout and shortcuts, usable failure paths.
- Emulator: actual PiSD runtime in isolated workspace, moving camera/vehicle feedback, manual and compatible AI control, real STOP/recovery, recorded synthetic provenance and trainer import, restart, real iframe/origin controls and Classic/V17 routes as authorized. Never run automated mutation against physical hardware.
- Cross-component: recording/label -> trainer ingest -> valid export -> runtime preflight/load with compatible known model; verify schema, family, integrity and source semantics, not mock artifacts alone.

For V17, the ten approved D01–D10 criteria are normative, not a new design. The original V17 qualification and PR #126 corrective plan show why functional PASS and visual acceptance must be separate. Follow the actual authorized plan/revision. Keep Classic and backend contracts; assess dedicated camera-first shell, joystick, contextual AI controls, HUD, full settings, and actual screenshots; no physical overlay cutover.

## 5. CI, evidence and integration discipline

Find the first meaningful failing step. Classify product defect, test/fixture mismatch, external dependency, environment, branch/package ancestry, evidence export, numerical target or genuine safety block. Correct the cause at the owning layer; never weaken checks, mask errors, rewrite history, retry-until-green, or call missing evidence PASS. Use measured comparisons and raw immutable evidence; verify provenance, exact run attempts/jobs, test-merge identity, artifact hashes/CRC/content where required. Record failures as well as successes. A source-only diagnosis is not an observed hardware failure.

Use existing pinned workloads/baselines and all applicable acceptance gates. Distinguish advisory targets from mandatory limits using the specific owner-approved workstream document. Core Improvement 1 section 6 makes only its camera CPU targets 25% idle/10% concurrent advisory; it retains measurements, parity, regression investigation and other gates. Do not generalize that exception to V17 or other tracks or rewrite prior failures. Avoid speculative tuning and repeated runs solely to obtain a favorable measurement.

Before integration re-fetch main and PR heads, compare actual trees/diffs, preserve recent accepted fixes, exact config and data contracts, original baselines and historical note bytes. Branch green does not imply combined green. No force-push, stale overwrite or duplicate replay. Merge only with applicable owner authorization and gates; an explicitly authorized exceptional development integration is not qualification or release. Verify exact integrated main, record blockers. Keep candidate/merged/accepted/stable/deployed and physical statuses separate. Unified 1.0.0 candidate markers do not imply promotion; follow live owner version policy.

## 6. Failure-prevention register (historical lessons)

These are selected recurring problems supported by repository records and the owner's recent discussions; not an exhaustive audit of every commit or proof that each defect remains present.

| Pattern / observed incident | Required preventive check | Evidence source |
| --- | --- | --- |
| V17 shared template included legacy pages; floating joystick/contextual controls and simplification incomplete despite 8/8 scoped PASS | Original D01–D10 traceability, actual screenshot comparison and complete normal workflow; preserve existing functionality without legacy clutter | V17 plan; M07 note; PR #126 design corrective plan |
| High counts/fragmented patches mistaken for product completion | Track owner requirement outcomes and coherent journeys; no new unrelated scope while core work open | Roadmap progress and development/error log; owner review |
| PiSD STOP previously cleared camera fault latch; C01–C03 source concerns about truthy authorization, partial motor writes and independent watchdog | Explicit validated authority, latched faults, confirmed/unknown neutral distinction, independent STOP/watchdog; honor open recovery/timing decisions and no physical claims | stabilization gate; Core Improvement 1 plan and separate PRs |
| Settings storage-event feedback: 699 settings GETs in 1,001-request owner excerpt; stale save/read and multi-page fixture issues | Single status/settings ownership; bounded polling, revision fences, quiet/no-echo multi-context browser check; preserve request-count gates | settings request flood plan / Update B |
| Settings draft comparisons/rounding and rollback | Compare rendered normalized draft to confirmed UI baseline, CAS on raw backend state, exact changed keys, atomic save, rollback, retry and restart; preserve unknown keys | M04 checkpoint; Stability A error log |
| M05 independent replay initially 22/41 due to mutable exported inputs | Snapshot immutable inputs at measurement, re-run actual production helper, compare outputs; don't conflate evidence defect with geometry defect | M05 checkpoint |
| M06 experimental projection clipping/physical parameters | Finite geometry and honest unsupported states; physical validation separately authorized; no cutover | M06 checkpoint |
| Trainer empty column index mismatch at batches 1/7/512 | Exact schema/order/global inference/dtype/None-vs-missing/source identity parity across batches | error log E01 |
| Stale validation edits and wrong source/session navigation | Real cross-page selection identity, duplicate frame IDs across sessions, unloaded/generated/mirrored source and fresh result lifecycle tests | UI regression gate R50 |
| Historical note/package parent mismatch #95 vs #93 | Verify exact ancestry/component tree and first-parent package base; preserve historical bytes, no superseded replay | error log E02 / integration playbook |
| PiServer inaccessible jump targets, focus fallback, clipped metric cards; PiSD buttonScale rounding | Actual AX names, keyboard focus, responsive content geometry, saved settings readback, restore behavior | error log E03/Stability A; UI regression gate |
| Emulator ordinary settings leakage and iframe denial | Disposable workspace; actual served UI/iframe with exact loopback origin, alternate-origin refusal, lifecycle/STOP checks | error log E04; #96 |
| Native Windows glyph boxes / requested vs realized screen size | Inspect real screenshots, glyphs, font/native platform and actual usable geometry | error log E05 |
| Strict camera target variability and slower proposed alternatives | Keep raw negative measurements, paired workload/semantic parity, no speculative adoption or repeated favorable trials | error log E06; M07 checkpoint; scoped Core Improvement 1 revision |
| Incorrect browser locators, missing extracted JS dependencies, external apt 403 and downstream missing artifacts | Distinguish fixture/dependency failures from source defects; reproduce exact environment; keep assertions and full replacement CI | Stability A error log; settings flood plan; UI regression gate |
| Ambiguous readiness/failed STOP, stale reads and unhandled Promise rejection | Confirm real backend state; show unknown/refused accurately, preserve retries and fault latch; don't treat HTTP 200 or browser status as actual motion | debugging runbook; UI regression gate |
| Version marker, documentation, startup route drift | Verify actual entry/markers/served route, label archive/historical snapshots, verify user launch and keep accepted baseline | AGENTS; INSTRUCTIONS; PR #125 |

## 7. Documents and handover

AGENTS.md is the repo agent policy; INSTRUCTIONS.md is the maintenance guide; this document is the completion standard. Keep [testing](TESTING.md), [integration](INTEGRATION.md), [debugging](DEBUGGING.md), [handover](HANDOVER.md), [bug prevention](../../BUG_PREVENTION_NOTES.md) and [roadmap index](../roadmaps/README.md) synchronized. Use a concise [project settings instruction](PROJECT_INSTRUCTIONS.md) for ChatGPT Project configuration, with live repository policy as reference. Do not assume editing GitHub automatically updates ChatGPT project settings.

One authoritative requirement/progress record per workstream, linked rather than copied into multiple conflicting lists. Update actual launcher docs and changed behavior, and append evidence/limitations to patch notes/log; never rewrite historical evidence. Docs-only changes must not alter runtime, configuration, tests, workflows or versions; still run required documentation/integration gates, report actual verification. Handover contains exact HEAD/base/PR, authorization/exclusions, requirement-level status, actual changes, test/evidence links, first blocker and next substantial authorized task.

## 8. Review checkpoint and limitations

Inspected main 409606bae662e40c3e121334faf818033daa86f9 (tree e0828393c66b3986dd4fad3844af0834da3becc4), version markers PiSD 1.0.0 / PiServer 1_0_0 / piTrainer 1.0.0; open drafts #120–126 at inspection, including #125 emulator startup and #126 corrective planning. Read AGENTS, INSTRUCTIONS, BUG_PREVENTION_NOTES, developer handbook/testing/integration/debugging/handover, roadmap index, development/error log, settings flood plan, original V17 plan, M04–M07 checkpoints, Core Improvement 1 plan, UI/stabilization guidance and emulator requirement/README snapshots. See historical records for precise runs and constraints; refresh live before work. No new runtime, physical, CI job log, or screenshot/artifact qualification was conducted for this instructions review. The project-wide functional audit is a future task, not completed or authorized by this change.
