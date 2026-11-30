# PiSD V17 DC4 settings consolidation checkpoint

## Request and observed issue

DC4 refines the V17 settings workspace while retaining its seven original
categories, confirmed settings transaction, calibration camera/diagram,
advanced Classic correction access, and safe STOP transition. The prior M04
desktop capture (`v17-m04-settings-1440.png`, SHA-256
`7d8cf6b163f92103948b63a36992188ce2c66e21fcc32b24f13864e81ab27784`) showed
a dense six-column Driving form and a clipped selected output-mode label.
The mobile capture (`v17-m04-settings-390.png`, SHA-256
`e45380e441ff5a7fd0fef49c7b41d5dc51211efddd5937178901b817f6a23c71`)
showed that the narrow layout was already single-column. These captures were
produced against the earlier M04 probe revision, not this DC4 candidate.
The browser run on commit `b79ba399` then exposed the winning cascade rule:
`pisd_layout_system.css` applies an important 150px responsive form minimum,
which yielded seven ~156px tracks and a 154px output-mode control. DC4 now
overrides that shared layout minimum only within the V17 settings route.

## Changed files and behavior

- `pisd/web/static/css/v17_settings.css`: widen settings navigation/content,
  reduce form density with 260px minimum tracks, wrap labels, constrain choice
  controls, and make selected categories, actions, focus, and touch targets
  clearer. The route no longer overrides global theme tokens; light/dark theme
  values remain owned by the accepted design system. Enabled Apply text uses
  the theme surface token for readable contrast against the accent fill.
- `pisd/web/templates/v17_settings.html`: show readable choice labels while
  preserving the original option values submitted to the settings API.
- `../PiSD_Emulator/scripts/v17_m04_settings_probe.py`: add desktop geometry
  and touch target assertions, enabled Apply button contrast checks in
  dark/light/contrast, and theme screenshot captures to the existing M04
  end-to-end probe.

The existing M04 persistence/transaction and calibration logic is unchanged.
No config keys, migration behavior, settings defaults, capture paths, camera
ownership, or motion safety paths are changed. Settings transaction and
rollback behavior therefore remain dependent on the already integrated M04
implementation and its emulator qualification.

## Verification performed

- `git diff --check`: PASS.
- `python -m py_compile PiSD_Emulator/scripts/v17_m04_settings_probe.py`: PASS.
- Browser launch availability check: BLOCKED because the pinned Playwright
  Chromium Headless Shell is absent at
  `/home/agent/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell`.
- The full browser probe, screenshot captures, theme rendering, persistence
  states, rollback/retry, Saved Data, Classic handoff, and no-motion checks were
  not executed on this candidate. No physical hardware tests were run.

## Migration and limits

No settings migration is required. Existing raw option values remain stable;
only their visible labels change. The candidate needs the standard emulator
browser suite in an environment with the pinned Chromium installed before its
geometry and theme assertions can be considered verified. The existing
historical screenshots are issue evidence only, not DC4 visual acceptance.
