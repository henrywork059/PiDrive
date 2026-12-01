# PiSD — Unified AI Driving Mode Redesign

**2026-12-01 — Owner-confirmed functional design; planning only.** Eight of eight decisions below are confirmed. Implementation, integration, software/design qualification, owner acceptance of actual behavior, physical acceptance, release promotion and deployment are separate gates. This plan does not authorize code changes or physical operation.

## 1. Baseline and scope

Main inspected: `f3f073e0d1f98e3291e14c579d4678f2434644ea`, tree `e9ebd22c3971ff94d293b8454b23dfbab67c684f`. Unified 1.1.0 development candidate, not promoted by this plan. PR #145 merged; exact main push workflows 46638961391, 46638961254, 46638961676, 46638961298 successful by metadata. Open documentation PR #146 HEAD 34661532c4c7101600faf4b79d00db4180c183dd at inspection; avoid overlapping index/handover edits until reconciled. Preserve prior accepted baselines, historical 56/56, 9/9, V17 8/8, D01–D10 and DC0–DC5 original accounting. No new version allocation.

Scope: PiSD unified cockpit, shared AI/motor/authority/recording services and real PiSD_Emulator integration. Preserve Classic compatibility, camera, overlays (including experimental Physical V1 restrictions), model integrity, existing settings/data, recording labels and trainer import. PiServer, piTrainer and inactive components are not redesign targets. One production source; emulator first, physical integration only after independent authorization and gates.

Current source review:
- `PiSD/pisd/app.py`: manual throttle route refuses non-emulator contexts (403); AI start independently gates manual throttle with emulator identity and a fenced start ticket.
- `PiSD/pisd/services/ai_drive_service.py`: existing modes steering_and_throttle, steering_only, steering_manual_throttle; signed manual input, generation-based neutral release, safety limiter; manual throttle explicitly excludes provisional D02 watchdog/recovery sessions. Existing prototype watchdog budget 200 ms is TEST ONLY, not an approved physical deadline.
- `PiSD/pisd/core/v17_authority.py`: existing claims, renewal, sequence, stop/revoke and expiry; manual throttle expiry already checked independently of the normal inference loop. `PiSD/pisd/services/motor_service.py`: owned generation commits and neutralization.
- `PiSD/pisd/core/ai_progress_watchdog.py`: isolated provisional watchdog; not a production timing guarantee.
- `PiSD/pisd/web/templates/v17_cockpit.html` and `PiSD/pisd/web/static/js/v17_cockpit.js`: three toggle controls, manual throttle pad currently up/down, contextual settings and STOP. Existing UI text explicitly says recording remains available in Manual; new AI deactivation policy must be scoped and reconciled, not globally change Classic/Manual behavior without approval.

Read [Core Improvement 1](PiDrive_Core_Improvement_1_Plan.md), [physical parity note](../../PiSD/PATCH_NOTES/PHYSICAL_PI_FEATURE_PARITY_CANDIDATE.md), [functional completion standard](../development/FUNCTIONAL_COMPLETION.md), [physical P0](../stabilization_acceptance.md) and original V17 plan. New AIM-D01/D02 names are NOT the older Core Improvement 1 D01 recovery and D02 watchdog decisions, which remain unresolved for production. Do not remove guards to simulate completion.

## 2. Owner-approved behavior

Owner explicitly confirms that a deliberate mode toggle/selection automatically starts that AI driving mode if all prerequisites and authorization checks succeed. AI remains the driving controller until top STOP or deactivation; mandatory fault/authority interruptions take precedence. No extra Start AI control or confirmation popup. Selection itself is the deliberate activation intent, not automatic motor authorization based on readiness, refresh, restored preference, login or page load. One active mode only.

| Mode | Existing mode key | Steering | Throttle |
| --- | --- | --- | --- |
| Full AI | steering_and_throttle | AI | AI |
| AI + fixed throttle | steering_only | AI | Saved fixed throttle (not a physical speed guarantee) |
| AI + manual throttle | steering_manual_throttle | AI | Operator forward-only held input; initially zero |

| ID | Exact confirmed decision | Observable acceptance |
| --- | --- | --- |
| AIM-D01 | Automatically stop, confirm neutral, then activate the newly selected mode | All six directed mode transitions; old generation revoked; fresh authorization bound to new deliberate selection; no activation if neutral unknown or readiness fails. |
| AIM-D02 | Throttle returns to zero; AI steering remains active | Release neutralizes output independently of inference; no zero-throttle pivot; prediction remains active; fresh hold required to move again. |
| AIM-D03 | Forward only | Manual throttle UI and backend accept only finite valid nonnegative normalized input; negative/invalid rejected safely, no reverse output from this mode. Other existing mode direction policies unchanged. |
| AIM-D04 | Deactivate AI driving but retain visual prediction | STOP immediately revokes motion and clears active driving toggle; prediction-only state retained if model/camera healthy, with no actuator authority or watchdog renewal from visual inference. |
| AIM-D05 | Only allow adjustment while AI driving is inactive | Fixed-throttle draft control and effective backend mutation guarded across all AI driving modes, including manual-throttle zero/ready and transition; save/readback/restart preserved. |
| AIM-D06 | Refuse activation and request model loading first | No implicit model load, motion or activation if model missing/not ready; explicit load and new selection after success. |
| AIM-D07 | Stop motors, deactivate the driving mode and display the fault | Camera/inference/connection/actuator failure revokes authorization, neutral requested, active mode cleared, actual fault and confirmed/unknown output visible; no auto-resume. |
| AIM-D08 | Automatically stop recording when AI is deactivated or STOP is pressed | Finalize active recording once, preserve captured frames/metadata/labels and library readback; report finalization failure independently of motor STOP; no automatic new recording. |

Implementation interpretation for review: switching an active mode entails deactivation, so finalize any active AI-cockpit recording before starting another recording (no implicit restart). Motor neutralization must not wait for file finalization; whether a finalization failure should block new mode activation is not owner-decided and requires disposition before implementation. Fault deactivation follows the same recording policy; retain recoverable data and explicit errors. Apply this change to the unified AI driving workflow, not unrelated Manual/Classic capture behavior. Visual prediction may remain on only when its prerequisites are healthy; on fault, do not fabricate fresh predictions. Forward-only applies to the manual throttle source only; preserve existing reverse/steering and model contracts for other modes. These scope/ordering interpretations are engineering proposals, not additional owner decisions.

## 3. Shared control and transition contract

Reuse existing services where correct. One inference producer, three mode policies selecting throttle source, common validated limiter and one fenced actuator commit owner. All modes use the same explicit authority, current generation, valid fresh frame/inference and independently evaluated deadlines. Preserve legacy manual correction/Classic contracts outside requested changes; reconcile any cockpit override with the sole-owner design rather than silently removing accepted functionality. Do not introduce duplicate workers, polling or independent motor writers.

Proposed state model (backend authoritative): INACTIVE / PREVIEW (no output) -> ACTIVATING (validate model/camera/adapter/neutral/authority; pending not active) -> ACTIVE (full/fixed driving or manual-ready at neutral). Active manual throttle can be HELD or NEUTRAL without deactivation. SWITCHING: revoke old generation, neutralize and verify adapter confirmation, then validate and authorize new mode from the current selection. STOP/DEACTIVATING: immediately revoke all motion, then confirm neutral and finalize recording, retaining safe visual preview where healthy. FAULT: latch/inhibit and show reason, require explicit recovery/reselection; unknown neutral is not STOP success. A superseded activation response or late inference cannot restore an old session. Duplicate requests must not spawn extra workers or recordings. Reconnect/reload/restart does not authorize output.

Keep requested, intended, adapter-accepted and measured physical state distinct. Normal zero manual throttle does not release the selected AI controller, but release invalidates outstanding motion commits; fresh held input is necessary for new motion. STOP is higher priority than every mode, in-flight mode switch, held inference and recording finalization. Mode switching must fail closed if confirmation unavailable; no delayed automatic start after STOP, newer selection, authority expiry or fault.

## 4. Safety decisions still OPEN (not resolved by AIM-D01–D08)

Core Improvement 1 D01 recovery and D02 independent progress timing/production authorization remain open. Reconcile isolated D01/D02 prototypes and existing generation/STOP semantics; propose measured bounded deadlines and recovery contract for owner decision. Do not use test-only timing as a production threshold, infer hardware motion from adapter status, or weaken physical manual-throttle guard. Browser heartbeat, visual-only inference, reused predictions and manual throttle messages cannot independently prove fresh AI progress. STOP/fault/deadline path must not wait on blocked inference or recording I/O. Preserve strict Boolean admission, auth/origin, lease/fence, no auto-resume, two-channel neutral attempts, confirmed vs unknown output and independent hardware cutoff limitations. Actual ARM/model timing and supervised physical P0 required. Existing runtime permissions remain in force until separately authorized integration; no real actuator mutation in automated testing.

## 5. Dependency-ordered milestones (planning only)

| ID | Usable outcome and exit gate |
| --- | --- |
| AI01 | Recover original requirements, map existing APIs/controllers/settings and prove baseline; refine shared state/transition contract and resolve policy gaps. |
| AI02 | Implement coherent mode selection and one control path in isolated runtime; all three source policies, forward-only manual input, neutral release and explicit activation/refusal. |
| AI03 | Integrate independent progress watchdog and fault recovery in isolated qualification, only after applicable Core Improvement 1 decisions approved; test blocked inference, stale generations, partial adapter writes and unknown neutral. |
| AI04 | Complete real cockpit workflow, switching, STOP/preview, settings guard, recording finalization and feedback; preserve real model loading and Saved Data. |
| AI05 | Qualify actual PiSD_Emulator end to end with shared code; full controller relaunch and exact source/import/route; full applicable mandatory CI, real browser screenshots, raw virtual outputs, recordings and artifact inspection. |
| AI06 | Prepare and qualify physical authorization path after safety policy, integrated software and measured target timing requirements are met; no physical guard removal or deployment by this plan. |
| AI07 | Separately authorized supervised P0 and actual Pi acceptance, measured neutral/stop/output, model inference, physical device workflow and release evidence. |

One canonical tracker: this file. The eight decisions are confirmed design inputs, not completion claims. Initial redesign implementation/integration/software/design-verified/owner-accepted-behavior/physical counts 0/8 each (NOT RUN / NOT STARTED / OPEN, not a claim that prior software lacks these features). All seven milestones NOT STARTED for this redesign. Prior scoped CI remains historical baseline evidence; no retesting occurred during planning.

## 6. Qualification matrix

- Normal: each mode explicit activation, source semantics, limits, six directed switches, repeated toggles; no separate start or repeated confirmation.
- Manual throttle: initial zero, held forward, release with blocked inference, release followed by new press, negative/NaN/Boolean/out-of-range rejection, pointer cancel/blur/disconnect, stale/duplicate sequences and no pivot at zero. No unauthorized physical route.
- STOP and fault: each mode, pending activation/switch, stale results, simultaneous STOP/input, failed neutral, camera/model/adapter fault, inference hang, lease expiry, lost connection, page reload/process restart. Confirm no later nonzero output, no auto-resume, visual-only independence and fault feedback.
- Settings/models: missing/invalid model, load failure and explicit retry, fixed throttle edit rejection while active or transitioning, actual saved readback after deactivation and restart; preserve unknown config keys and model integrity.
- Recording: stop/finalization once for toggle-off, STOP, switching and fault, zero/empty/invalid cases, storage failure, concurrent capture/STOP, saved library and ZIP readback, trainer-compatible labels/metadata and no unrelated schema changes. Motor stop cannot depend on recording success.
- Integration/visual: actual shared runtime browser desktop/mobile/iframe, focus/touch/accessible labels, selected/pending/failed/off/neutral states, preserved camera, overlays, Classic access, existing controls and approved baseline. Inspect actual pixels and screenshots. Preserve exact registered regression, browser, AI/replay, cross-platform, native, performance, release and other applicable gates; no weakened thresholds, skipped-as-pass or artifact substitutions.

Before edits re-fetch live main and PR heads, current original requirements and latest four component notes, exact CI and relevant source. Run focused tests then all mandatory suites for exact candidate and combined main. Record artifacts/raw traces and negative evidence; separate software, owner, physical and release status. No code, tests, workflows, config, version markers, release metadata or hardware changed by this planning document. Next task is explicit implementation authorization for AI01 onward and disposition of outstanding safety policies; no release or physical test inferred.


## 7. Owner authorization and partial implementation checkpoint — 2026-12-01

Owner explicitly authorizes AI01 + AI02 + AI04 as one coherent functional batch, preserving AI03 dependencies, existing physical restrictions and all mandatory tests. Focused tests during development; full mandatory integrated checkpoint CI with parallel execution, valid dependency caches and reduced redundant setup. No assertion/workload/threshold reduction, skipped-as-pass, evidence reuse in place of required qualification, or new CI classifier. Recording finalization failure during switching: keep motors stopped, refuse new activation, show error. No new recording automatically. This resolves the question in section 2; original eight decisions unchanged.

Live main f3f073e0, PR #147 exact plan c8aad185; #146 remains open, documentation overlap avoided. Read uploaded workflow, live AGENTS/INSTRUCTIONS/functional standard, V17 and Core Improvement 1 plans and four relevant latest notes (physical parity, operator PIN, AI prediction motion, AI driving button motion). Existing controller already has neutral transition, guarded settings CAS, explicit trusted selection, generation fences and single service. Reuse rather than rewrite. Fenced model start explicitly refuses missing ready model; UI refuses before saving mode/claiming; no implicit loading in this activation path. Manual throttle is now forward-only in shared input/UI; invalid reverse commands rejected, normal release/expiry generation rules unchanged. Previous signed reverse expectation is explicitly superseded by AIM-D03, not a relaxation of test coverage; add invalid input and forward expiry coverage. Classic unmarked model startup, other mode reverse policies and physical 403 remain unchanged.

Partial checkpoint only: AIM-D03 and AIM-D06 implementation changes authored; software/integration/visual/owner-behavior/physical qualification NOT RUN at preparation. AIM-D01, D02, D05 have prior implementation paths but full redesign acceptance remains PARTIAL/UNVERIFIED. AIM-D04, D07, D08 remain PARTIAL/BLOCKED pending safe lifecycle/recording finalization integration, including fault-triggered stop, preview-only restart without authority, recording failure/retry and independent deadlines. No AI03 production timing/recovery decision inferred. Denominator remains 8; 2/8 newly addressed in source, 0/8 redesign-qualified; AI01/AI02/AI04 PARTIAL, AI03 BLOCKED, AI05–AI07 NOT STARTED as separate closure milestones. Existing baseline test metadata remains historical evidence. No version, deployment, physical action or merge. Local git access failed DNS; tests authored, focused source-level JS checks reported separately; no actual browser, Python app or hardware test at preparation. Do not call the batch complete.

Next: integrate recording finalization with neutral-first ordering, generation-bound switch/refusal, explicit failure recovery and fault deactivation outside inference/recording I/O coupling; preserve actual recorded session identity and no implicit restart. Implement STOP-to-preview without changing emergency neutral acknowledgement or allowing a stale start to recover motion. Full exact candidate mandatory qualification and artifact inspection required before any acceptance. No physical guard removal.
