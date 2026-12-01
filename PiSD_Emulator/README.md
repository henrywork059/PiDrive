# PiSD Emulator

PiSD Emulator is a local development app for running PiSD without a Raspberry Pi or RC car. It starts the actual PiSD Flask application and web pages with a virtual motor adapter and a camera renderer that follows the simulated vehicle.

This component has no independent version number. It inherits the PiSD version from the shared source in the current checkout; the unified candidate marker is `1.0.0` at the 2026-11-30 review. Progress is tracked by [ROADMAP.md](ROADMAP.md) and [REQUIREMENTS.md](REQUIREMENTS.md). The 0.11.47/0.11.46 integration history and later dated milestones below are historical evidence, not the current runtime version.

## Emulator-first source synchronization

Follow the [repository agent policy](../AGENTS.md): develop the latest authorized PiSD candidate in the actual shared `PiSD/` implementation, validate it here, and carry the qualified implementation forward to Raspberry Pi after the applicable separate gates. Do not copy the web application or service logic into the emulator. After pulling or switching branches, close the controller process and relaunch it using the commands below; the Start/Stop/Restart controls recreate the application but do not reload imported Python modules. Check the intended Git revision (`git rev-parse HEAD`) and actual selected route, not just the version number.

At the 2026-11-30 source review, merged PR #137 provides the explicit isolated Physical V1 overlay candidate at `http://127.0.0.1:5050/drive?mode=manual&overlay=physical_v1` (substitute the selected port; AI navigation retains the candidate). The regular cockpit and Classic remain separate supported routes. This candidate is rejected outside the isolated emulator; no production cutover is authorized by emulator-first development.

## Install and launch

From the PiDrive repository root:

```bash
python -m pip install -r PiSD/requirements.txt
python PiSD_Emulator/run_emulator.py --open-browser
```

The control workspace opens at `http://127.0.0.1:8760/`. Click **Start PiSD** to start the actual PiSD interface at `http://127.0.0.1:5050/`. The embedded startup interface defaults to the opt-in V17 Cockpit (`/drive?mode=manual`), with Manual and AI navigation inside the cockpit. To test Classic instead, stop PiSD, select **Classic** under **Driving interface**, and start again. The selection is remembered in browser-local storage for this exact controller origin when storage is available; it does not change physical PiSD settings or the production default. Change the local PiSD port before starting if port 5050 is already in use. The launcher does not accept a non-local bind address.

To use a chosen workspace directory:

```bash
python PiSD_Emulator/run_emulator.py --workspace ./local_emulator_workspace
```

The default workspace is `%LOCALAPPDATA%/PiSD_Emulator/workspace` on Windows and `$XDG_DATA_HOME/PiSD_Emulator/workspace` on Linux/macOS, falling back to `~/.local/share/PiSD_Emulator/workspace`. It holds the emulator copy of PiSD defaults, saved settings, AI models, recordings, and `config/emulator_settings.json`.

## How the runtime connects

```mermaid
flowchart TD
  UI["Actual PiSD web interface"] --> DRIVE["PiSD manual or AI controls"]
  DRIVE --> MOTOR["PiSD MotorService mapping and safety"]
  MOTOR --> VEHICLE["Fixed-step virtual vehicle"]
  VEHICLE --> CAMERA["Virtual road renderer"]
  CAMERA --> SERVICE["PiSD CameraService frame pipeline"]
  SERVICE --> UI
```

The emulator injects adapters into PiSD's existing `CameraService` and `MotorService`. It does not copy the PiSD HTML or replace the motor mapping logic. Manual and AI controls pass through PiSD's service and safety paths before the virtual vehicle receives the wheel outputs.

Both the control workspace and PiSD server bind to `127.0.0.1`. Emulator mode creates PiSD with hardware disabled, and the app factory rejects an emulator started with hardware enabled. The emulator does not initialize GPIO or Picamera2.

## Current milestone features

- Actual PiSD manual-drive page embedded in the workspace, with desktop, tablet, and mobile viewport presets.
- Start, stop, and restart controls for the PiSD Flask app.
- Fixed 60 Hz differential-drive physics with acceleration, braking, dead zone, wheel separation, efficiency, motor delay, and adjustable simulation speed.
- Perspective first-person road image generated inside the PiSD camera capture pipeline. The first profiles are straight, left curve, right curve, S curve, and circle.
- Virtual GPIO/PWM readout built from PiSD's motor pins and hardware-level output values.
- Top-down vehicle view, track selection, pause, fixed-step advance, reset, and off-track/collision status.
- Camera resolution, frame rate, brightness, contrast, saturation, and flip settings affect rendered frames. Physical sensor-only settings are identified as unsupported in emulator status.
- Emulator settings, models, and recordings are isolated from the PiSD source tree. Generated recording and snapshot manifests say `synthetic_simulation`; trainer label fields are unchanged.
- Existing PiSD `AIDriveService` loads models from the emulator workspace and sends its outputs through the same virtual motor adapter. This path is implemented but has not yet been validated with a compatible model.

## Embedded interface (PiSD 0.11.48)

The actual PiSD page permits framing only by the exact loopback control origin selected by `--control-port`. Normal PiSD retains its frame denial policy. Open the controller using `127.0.0.1`, not a hostname alias. Runtime restart or port changes reload the frame. Browser qualification is tracked in CI; no physical hardware validation is implied.

## Validation

Run the emulator engine and service adapter checks from the repository root:

```bash
python -m compileall -q PiSD/pisd PiSD_Emulator
python PiSD_Emulator/scripts/test_emulator.py
python PiSD/PiSD.py --status-only
```

Live runtime and browser validation additionally require the PiSD dependencies. No physical Raspberry Pi hardware is required for the unit checks.

## Current limits

- The implementation environment did not have Flask installed, so the live server and browser workspace were not launched during this patch.
- Playwright tests, screenshots, browser JavaScript error capture, and full interaction regression are not yet implemented.
- The first renderer has five track profiles; custom scenarios, indoor/obstacle-course presets, replay/video input, and user-authored scenario editing are planned.
- Fault injection, Raspberry Pi resource profiles, network simulation, richer GPIO inputs, and automated evidence export remain planned.
- AI closed-loop driving needs a compatible model and live runtime verification. Synthetic training results do not predict real-car performance.

## Next milestone

Complete E02/E03 live verification: start the runtime with dependencies installed, use the actual browser Manual Drive page to steer the vehicle, confirm the resulting camera frame changes, and capture evidence for responsive layouts and safe STOP behavior. Then add Playwright regression coverage before claiming browser-test acceptance.


The unified 1.0.0 candidate follows the PiSD runtime version; the emulator has no independent release number. Existing 0.11.48 frame-policy repair remains in force. Qualification pending.

## E04/E05 — replay and camera-fault candidate

Open `http://127.0.0.1:8760/scenarios` (use the configured control port). Stop PiSD before selecting an existing workspace-relative `recordings/<date>/<session>` or `replay/<folder>`. Recording labels determine frame order; standalone JPG/PNG sequences use lexical filename order. The camera runs at its configured capture rate, not original recording timestamps. Looping is opt-in; exhaustion deliberately stops fresh capture. Replay is open-loop and does not respond to vehicle movement. No recorded motor commands are played back. Replay-derived recordings are identified in metadata. Copy input images into the isolated workspace; no arbitrary host path or video import yet.

While PiSD runs, inject a camera capture fault from the scenarios page; clearing it only restores the provider, not AI rearm. Stop the runtime to clear the injected fault. Existing local origin and hardware restrictions remain. Run `python PiSD_Emulator/scripts/test_scenarios.py` with TensorFlow CPU installed for real Keras model/recording/replay/fault checks. The fixture is deterministic and not an accuracy benchmark. Candidate CI pending; actual AI browser journey and piTrainer import remain separate.

## E04/E05 continuation — local video and actuator fault

The previous E04/E05 candidate passed all four workflows (46139136367, 46139136308, 46139136281, 46139136359), including real Keras service integration. Select a local video using the same scenario source input, e.g. `replay/drive.mp4`. Supported containers AVI/MP4/MOV/MKV depend on the local OpenCV FFmpeg decoder. Files are limited to 512 MiB, 10,000 known frames and bounded geometry. Decode one frame per configured camera tick; source FPS is informational, not timestamp-faithful playback. No streaming URLs or device IDs; decode failure does not generate fake fresh frames. Stop closes the decoder; restart starts from frame one. The motor-disconnect control zeros virtual output and discards queued delayed commands; nonzero requests produce the existing MotorService adapter error. The fault is sticky until runtime stop, so clearing it cannot restore prior drive intent. PiSD commanded values may still be nonzero, distinct from actual virtual motor output. This does not prove physical GPIO behavior.

New actual AI browser and relocated trainer import candidate: `python PiSD_Emulator/scripts/test_ai_browser_scenarios.py` with TensorFlow CPU, pandas and Playwright Chromium installed. Uses existing UI controls and recording download endpoint; CI captures screenshots, ZIP and JSON report. No accuracy, full native trainer GUI or Windows live browser claim.

## E05 service-fault scenarios

The prior video/AI-browser candidate dd67c688 passed workflows 46140095672, 46140095710, 46140095677, 46140095656. Artifact 15261113863 independently inspected: outer SHA256/CRC, inner recording ZIP SHA256/CRC, 12 images and labels, four screenshot digests, all matched; 12 relocated trainer rows reported and source sequences matched. Actual AI screenshot geometry has excess whitespace; visual design remains separate. Video and motor disconnect passed CI but prior artifact omitted individual raw evidence.

At /scenarios, select model inference, manual heartbeat API, or left/right virtual GPIO failure. These are per-runtime sticky faults: stop/restart PiSD to clear. Model failure is injected at the real inference call, not fabricated predictions. Heartbeat returns HTTP 503 without intercepting STOP or authentication. It tests lease loss, not all network/API operations. Virtual GPIO rejects nonzero simulated driver writes, inhibits both virtual motors and clears queued commands; STOP remains allowed. A Chromium offline/online test exercises actual manual network loss and no automatic resume. Server-side AI does not depend on a browser manual lease; network loss is not a claim that AI always stops. No physical GPIO used. Run test_service_faults.py in the existing scenario CI environment. New exact CI pending.

## Custom environments and diagnostics — E02/E03 candidate

Open /environment from /scenarios. Save up to 32 named custom road profiles (40–240 m, 1–24 curvature segments in whole metres, signed curvature in 1/m, road width, explicit obstacles, centre/edge markings, day/dusk/night brightness). Profiles persist in workspace/config/emulator_environments.json, with explicit overwrite and corrupt-store preservation. Apply only while stopped; selected profile is session-local, retained across runtime restarts and physics-setting changes, and can be restored from saved list after closing the app. Replay is selected separately. Custom geometry is an open sampled centreline, not an arbitrary 3-D track editor. Environment metadata accompanies generated recordings. Original built-in track selection remains available.

Open /diagnostics for real PiSD API route/method/status/handler time, physics FPS and vehicle speed graphs, optional visible-only one-second sampling and JSON download. In-memory rings: 400 requests, 180 samples; no body, query, credentials, header or arbitrary URL storage. Handler latency excludes stream transfer; denied requests may have null timings. Events export only timestamp/level to avoid free-text paths or errors; browser-console capture outside this new UI remains open. No extra settings requests. New browser test and export evidence pending exact CI.

## E03 browser console observer (candidate)

With the emulator control app already running, install optional Playwright and Chromium:

```bash
python -m pip install "playwright>=1.50,<2"
python -m playwright install chromium
python PiSD_Emulator/scripts/observe_browser.py --output browser-observation.json
```

Use the newly opened Chromium window for local emulator interactions. The observer records up to 400 severity/exception metadata events for the configured controller/PiSD ports; no raw text, stack traces, URLs, credentials or arguments. Capture is limited to this browser context, not existing browsers; if the PiSD port changes, launch a fresh observation. Exceptions have page-level attribution, not precise iframe attribution. Default observation is five minutes (adjust with --seconds); use STOP before closing the browser. The observer does not stop the runtime. Existing output files are never overwritten. Linux may require Playwright system dependencies. The new cross-platform live browser workflow is not yet qualified.


## Isolated unified AI03 recovery candidate (unqualified)

From the repository root, after installing the normal emulator dependencies, use a separate new empty workspace (never a PiSD production data directory):

```powershell
python PiSD_Emulator/run_emulator.py --qualify-unified-ai-watchdog --workspace "$env:TEMP/PiSD-AI03-qualification" --open-browser
```

This opt-in uses the existing hardware-disabled 20 Hz / 200 ms watchdog test profile. The same dedicated persistent workspace can be restarted; old CI1-B single-use workspaces remain refused. A new/missing/corrupt/open journal inhibits claims; the recovery button requires explicit confirmation and current neutral/session/generation readback. STOP does not clear it, no automatic claim after recovery or restart. A verified clean shutdown writes a clean marker; unresolved/uncertain shutdown leaves an open marker. Journal data is separate from user settings, models and recordings. Do not remove the journal to bypass recovery. Windows filesystem/power-loss durability and production behavior remain unqualified. This flag cannot enable hardware and no physical manual-throttle authorization is granted. Do not use this candidate on a physical Pi. Full mandatory CI and evidence review are required.
