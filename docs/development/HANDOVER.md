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
