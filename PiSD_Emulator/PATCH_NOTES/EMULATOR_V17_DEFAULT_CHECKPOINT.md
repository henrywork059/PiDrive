# Emulator V17 startup interface — 2026-11-29

Request: use the new unified cockpit in the emulator by default, with Classic available.
Base: 409606bae662e40c3e121334faf818033daa86f9. Reviewed current runtime, controller and actual V17 route; VD36, VD1AF, VD1AE and VD1AD checkpoint notes, V17 M07 qualification limitations and AGENTS.
Cause: outer iframe and link used the legacy manual_drive_url regardless of the available opt-in V17 route.

Changes: runtime.py adds an additive cockpit_url (legacy URL retained); app.js and index.html select the actual startup page, default cockpit, with browser-origin-local preference and storage-unavailable fallback. Selection is disabled while runtime is online or a lifecycle action is pending; use existing STOP then select and Start. No new runtime start/stop, motor, AI, camera, recording, or authorization API. Existing viewport/appearance and same-generation iframe continuity retained. No physical PiSD files or production defaults changed. README updated. test_frame_browser.py adds real default cockpit, link, disabled selector, Classic persistence after reload and preserves original Classic scenarios; test_browser_observer.py qualifies default cockpit across existing viewport and restart cases. No independent version allocation.

Verification at creation: exact source inspection and guarded single-match edits; browser and full regression CI pending. No claim of executed local or CI tests, hardware, release or production cutover acceptance. Browser preference is per origin/profile, not a shared PiSD setting. Existing V17 M06 physical and owner acceptance restrictions remain.
