# V17 cleanup — remove retired overlay meters (2026-11-30)

Owner request: remove old overlay code that can safely be removed. Scope OV04/OV08 only; not physical-engine cutover. Base main e8388b7435d6b045b30369f0fde8c4eca9b8f930, tree a86f86afc7353d1326060a55f029def95c15ed34. Main workflow metadata: regression 46333562755, browser 46333562828, AI/replay 46333562782, diagnostics 46333562752 all success. Open PR #135 head 53ffd8e6e5883c54828af92e1d2f2c1191a0c006 overlaps the V17 templates, shell CSS and browser probe; reconcile both deltas before merge. Reviewed AGENTS, INSTRUCTIONS, V17 plan, M06 protocol and DC2–DC5 notes.

## Changes

- Remove two hidden legacy throttle/steering meters and one hidden wheel row from each V17 controller template (6 Manual and 8 AI IDs). Existing V17 confirmed-command S/T capture dock remains. Command/prediction SVG paths, toggles, source/motion/status hooks and Classic markup remain unchanged.
- Remove obsolete V17-only meter/wheel styling and unused hidden caption decoration; retain the caption hiding rule. Shared controller null guards and Classic-specific updates remain intact. No geometry, settings, API, motor authorization, recording metadata, model or version change.
- Extend V17 shell browser probe: exact removed IDs present in Classic, absent in V17; old meters/row absent in V17; exactly one two-value capture readout. Existing strict parity comparison retains every other ID, and existing geometry, safety, input and request assertions remain unchanged.

## Verification and limits

- Static checks: exact removed IDs, every other ID unchanged in order, removed div blocks balanced, exact CSS/probe contexts matched. Shared controller text updates guard missing nodes; setSignedFill returns on null. Classic VD1A test targets unchanged Classic routes.
- Local checkout blocked by DNS. No local browser, full regression, screenshot pixel or physical tests executed. Exact-head CI and applicable artifacts required; no claim of software qualification or owner acceptance.
- Active legacy geometry and calibration retained pending M06 physical/cutover gates. D05 PARTIAL; D01–D10 design and owner acceptance OPEN. No hardware test, deployment, stable promotion or version change.
