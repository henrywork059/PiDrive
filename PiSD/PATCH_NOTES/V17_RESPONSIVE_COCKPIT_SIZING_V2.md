# PiSD — Responsive cockpit sizing V2 (implementation-only checkpoint)

Date: 2026-12-01. Owner confirmed 14% large viewport / 18% compact viewport, 44px minimum, no fixed maximum; joystick 45% of stage height, header scale 100%, STOP width multiplier 125%. Owner subsequently explicitly requested implementation without testing. No merge, stable promotion, physical operation, or deployment authorized.

Base main f3f073e0d1f98e3291e14c579d4678f2434644ea, tree e9ebd22c3971ff94d293b8454b23dfbab67c684f; PiSD 1.1.0 development candidate unchanged. Branch update/pisd-responsive-cockpit-sizing. Related concurrent draft PR #148 HEAD 89fd1b13377743ce91b70aa2f46f7ee75b13cb26 changes the same JS/CSS; inspected its sizing tail and shell CSS end before editing. Independent main-based branch deliberately does not include/rewrite that unmerged AI lifecycle work. Reconcile at later integration. PR #146/#147 documentation work left untouched. Main exact commit PR-run lookup returned no runs; existing qualification is not this candidate evidence.

## Implementation
- PiSD/pisd/web/static/js/v17_cockpit.js: replace old 7% / 208px-capped measurement with one responsive geometry owner; actual viewport selects profile and stage supplies dimensions; continuous transition between 1024–1280 width and 480–650 height, compact if either dimension demands it. Header independently derives height from viewport (62% reference, 100% scale) to avoid circular sizing. Preserve original ResizeObserver lifecycle. Use responsive gap, edge, mode dock and capture arrangement; no fixed upper button/joystick/header cap. Rearrange first, reduce preferred square size only to fit, minimum 44px. Existing captured pointer geometry invalidation uses controller's pointercancel neutral path; no synthetic drive/start/authorization event. No new API or polling.
- PiSD/pisd/web/static/css/v17_cockpit_shell.css: apply tokens to header/STOP, icon actions, rearm, settings popup, joystick and manual-throttle pad; preserve 125% STOP width relative to 1.5 times header-height reference width. Preserve existing camera contain fit, glyph identity, feedback animations, colour/theme/focus, Classic, and shared PiSD assets (emulator and physical preview). Very short windows use a scrollable stage with sticky STOP. No backend/config/version changes.

## Requirement tracker (original RS01–RS10)
| ID | Implementation | Integration/software/design | Evidence / limitation |
| --- | --- | --- | --- |
| RS01 | IMPLEMENTED | NOT RUN | shared measurement and tokens |
| RS02 | IMPLEMENTED | NOT RUN | existing observer and actual viewport/stage dimensions |
| RS03 | IMPLEMENTED | NOT RUN | 44px floor; realized hit geometry unverified |
| RS04 | IMPLEMENTED | NOT RUN | proportional sizing/gaps/glyphs; preserve reviewed glyph exceptions |
| RS05 | PARTIAL | NOT RUN | geometry estimates and fallback; actual warning/text/zoom/safe-area collision and extreme widths unverified |
| RS06 | IMPLEMENTED | NOT RUN | same PiSD source, no copied emulator assets; actual served identity unverified |
| RS07 | IMPLEMENTED | NOT RUN | captured pointer cancellation through existing handlers; neutral and active gesture behavior unverified |
| RS08 | IMPLEMENTED | NOT RUN | scoped presentation; actual camera/Classic/safety regression unverified |
| RS09 | NOT RUN | NOT RUN | owner deferred all testing |
| RS10 | IMPLEMENTED | NOT RUN | scoped transform override; presentation settings roundtrip unverified |

Implementation stage: 8/10 implemented, 1/10 partial, 1/10 not run. Integration, software, actual UX qualification and owner acceptance: 0/10 verified for this change; physical/release gates remain open as applicable. No tests, CI dispatch, syntax execution, emulator startup, actual screenshots or hardware operations performed. Existing mandatory tests/gates untouched and not waived. New version not allocated. Keep branch only without PR to avoid deliberately triggering PR CI; automated repository triggers may still apply. No claim of no overlaps in rendered geometry.

Engineering decisions pending visual review: dimension-based profile transition thresholds, independent 62% header reference, no fixed joystick/header cap, 88px joystick minimum, scaled capture readouts, responsive compact wrapping and fallback scroll; preserve reviewed 56% prediction glyph and three mode glyphs' intrinsic shape. Notes inspected: PATCH_NOTES_PiSD_1_1_0, V17_AI_DRIVING_BUTTON_MOTION, V17_AI_PREDICTION_SYMBOL_MOTION, V17_PHYSICAL_ONLY_DRIVING_CANDIDATE; live AGENTS and original V17 plan. Rollback: main unchanged; abandon isolated branch or revert this commit. Next authorized step requires explicit testing authorization: reconcile PR #148, exact emulator source and browser geometry, active gesture/fault/STOP checks, mandatory qualification and actual visual inspection before merge.


## Continuation — RS05 collision/reflow implementation (2026-12-01)

Parent f047945d2c1b9deea3aed095e53db51531d8cb0c; main unchanged at inspection. Concurrent #148 advanced to e66b0a25a4cc12a5ce074f1b1b830ea208f98825; reviewed latest sizing tail and stylesheet end, which retain old sizing. Independent branch remains intentional; do not merge #148 or copy its unqualified AI lifecycle work.

- Use available viewport minus measured header rather than overflowed stage size; reserve safe-area bottom, actual guide button count and guide-row space.
- Add a flow-grid fallback when minimum overlay geometry cannot fit, stage is short, or visible projection/camera warnings/recovery need room. Existing elements and handlers retained; STOP sticky, mode dock at stage bottom, capture and joystick in separate tracks, camera contain-fit. Extreme widths can use single-column flow.
- Warning labels participate in layout (correct prior visually-hidden CSS cascade); ordinary accessible-only labels remain hidden. Capture status wraps independently. Visibility observers replace polling; scroll/reflow invalidates captured pointer geometry through existing cancellation path.
- RS05 source implementation now includes fallback; 9/10 source implementation, RS09 NOT RUN. All actual integration/software/design/owner/physical qualification remains unverified; no tests, syntax execution, emulator startup or CI dispatch. No version/config/backend/test/workflow change.
- Engineering choices pending owner/visual review: reflow on visible exceptional states, 140px preferred minimum fallback camera height, single-column and scroll behavior. Supported minimum viewport, long text, safe-area and zoom behavior, actual no-overlap and STOP accessibility are not established. Reconcile #148 and qualify before any merge. No PR opened to avoid intentionally triggering CI.

## Owner-authorized qualification and merge request (2026-12-01)

Parent 5b4fa2f2126b52a12e4ec2ded0391a12be3f997e; main f3f073e0; overlapping draft #148 e66b0a25 remains separate and its AI lifecycle changes are not authorized for merge by this sizing request. Owner now authorizes verification, PR and qualified merge. Local git network/DNS unavailable. Update existing hardcoded 7% browser assertions to responsive formula/profile/realized geometry; preserve original alignment/quiet/restore/focus/STOP checks and extend resolution and dock-intersection evidence. M03 capture retains hit/order assertions using responsive orientation. Actual iframe test adds five outer viewport changes with neutral/STOP checks. Guide refusal status now uses existing readiness area rather than forced full-stage reflow. Extend existing strict/performance/release workflow eligibility without removing checks or thresholds. No qualification yet on successor. Exact CI, actual evidence, combined-main reconciliation and safety gates remain mandatory.
