# V17 camera auto-start — owner correction (2026-11-30)

Owner request: remove Start live and automatically start camera preview in Manual and AI V17. Base main `e8388b7435d6b045b30369f0fde8c4eca9b8f930` (PiSD 1.0.0 candidate). Latest main hardware-free regression 46333562755, browser acceptance 46333562828, AI/replay 46333562782, diagnostics 46333562752 all report success. Reviewed DC2–DC5 notes and original V17 plan. Prior design/owner acceptance remains OPEN.

## Behavior

- V17-only camera button removed from both controller templates. The shared cockpit starts the camera once on entry if the initial backend status does not confirm running; otherwise attaches directly. Uses existing authenticated camera API, requires affirmative running acknowledgement, reuses existing single stream controller and hidden-tab lifecycle. No new timer, background retry, motor/AI authorization or automatic safety rearm. Camera failure is visible; use Camera settings or reload to retry. Classic retains its manual button, and Settings retains explicit camera start/stop. No config/data/schema/version changes.
- Browser probes now wait for automatic live preview rather than click the removed button; preserve geometry/neutral/authority/capture/replay checks. Cold refusal/single attempt/reload recovery and warm single-stream/no-start-write checks added. Classic comparison still uses its button; V17 timing origin is navigation.

## Qualification

Source candidate only. Connector-based edits; local JS/Python/browser execution and visual inspection not performed. Exact candidate CI and artifact review required. Do not merge, promote, release, deploy or infer physical/owner acceptance from this note.
