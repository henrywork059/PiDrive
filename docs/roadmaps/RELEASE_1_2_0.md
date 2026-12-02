# PiDrive 1.2.0 release qualification

Owner instruction 2026-12-02: "evreything seems ok, promote it to stable 1.2.0." This authorizes new unified version target and eventual stable promotion, not a waiver of mandatory gates. Scope PiSD, PiServer, piTrainer, shared qualification and PiSD_Emulator inherited PiSD version. Base 0b63284d0c560541d1c954ba0dfac4e97caaebc7, main 24a4f5ed5047fc4afa4efa0b34839ddb674fa543; PR #152 kept unchanged. 1.0.0 and 1.1.0 unpromoted. Retain historical accepted rollback baselines. No historical components modified.

## Exact prior evidence

PR #152 closure CI 46808306199 regression, 46808306164 frame, 46808306154 diagnostics, 46808306148 AI/replay and 46808306218 native Qt PASS. 46808306160 performance and 46808306311 RC06–08 skipped. Independent actual artifact evidence on runtime/test 05d2114 in component notes. Owner reports Pi test seems OK; actual physical root verified previously, no individual P0 log or measured overlay evidence supplied. Do not infer physical acceptance of unrelated components. Prior screenshot portrait whitespace observation retained.

## Candidate changes

Explicit 1.1.0→1.2.0 migration and forward 1.2.x patch test; reject unauthorized source, missing declaration and unauthorized next family. Retain exact ancestry, note, path and digest checks. All three version markers and matching candidate manifest (retain minimum and blocked list); main manifest unchanged until integration. Add new branch to existing release, performance and regression gates without replacing original branches, workloads, pinned baselines or thresholds. RC09 uses exact candidate SHA for new branch, historical native baseline and original source remain unchanged for historic branch. UI2 trainer visual workflow triggered by trainer changes. Five JS version assertion sources parsed; Python tests and full qualification pending. No runtime functional changes.

## Required before stable

- Exact candidate and combined-main mandatory CI and forward-package verification.
- Strict/workload performance, full source archives RC06–07, independently audited, frozen Windows executable RC08 online gate and functional proof, RC09 native geometry and actual visual review.
- Supervised physical P0 per docs/stabilization_acceptance.md, actual trainer-to-runtime model preflight, device and owner acceptance; actual overlay accuracy/cutover remains experimental until separate measurement authorization. General Pi test feedback does not certify these individual checks.
- Release package review and target installation qualification, no credentials or user data. Merge, stable tag and publication only after applicable gates pass; deployment separately authorized.

Status: candidate prepared; no stable release, main modification, physical actuation or deployment.

Post-creation source review identified the two trainer version regression predicates also need the authorized (1, 2) family, alongside their already updated regex. Correct those predicates; no legacy thresholds or other assertions removed. Exact CI remains required.
