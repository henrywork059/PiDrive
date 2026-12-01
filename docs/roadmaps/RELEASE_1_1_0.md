# PiDrive 1.1.0 release candidate

Owner decision 2026-12-01: promote to 1.1.0 rather than 1.0.0. All three active components target 1.1.0; subsequent fixes 1.1.x after acceptance. 1.0.0 is an unpromoted historical candidate; do not relabel it stable. Main 96ad17f2b37d6e1bce2baca865e67bb7b4efe572 and qualification parent 97407fc86523c366e51c7f21f9b29ebe58306234. No inactive changes. No gate waiver.

Keep #142 running to preserve useful prior evidence; stacked successor must execute exact candidate mandatory suites, strict workloads, package/frozen and relevant native/visual gates. All historical negative evidence, physical P0 protocol and D01/D02 manual-throttle restrictions remain. Current accepted rollback baselines retained. Only version and qualification infrastructure changes. Candidate manifest retains old minimum, allowlist entries and blocked list. Stable promotion/tag/publishing only after qualification and acceptance. No deployment.
