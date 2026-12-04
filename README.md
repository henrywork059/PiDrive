# PiDrive

PiDrive is a monorepo for Raspberry Pi car runtime, steering-model training. Historical network onboarding remains archived in the repository.

This document is synchronized to the **current repository snapshot** (not historical patch lines).


## Raspberry Pi quick start (update and launch)

After installing PiSD's dependencies and cloning the authorized repository to `~/PiDrive`, stop existing driving processes, physically isolate motor power and supervise the Pi. For routine development testing of the owner-authorized, qualified `main` revision, run:

```bash
bash ~/PiDrive/run-pisd.sh
```

No interactive confirmation is required on the normal operator-run path. The launcher checks the configured origin, existing processes and port 5050, preserves local work, fast-forwards to fetched `origin/main`, prints the component, source directory, exact commit and Python interpreter, then launches the real `PiSD/PiSD.py --hardware --report-ready` in the foreground. It checks the local read-only HTTP status and prints HTTP READY or HTTP NOT READY; PIN-only mode verifies the authentication gate, not service status. No motor, camera, or model action is requested by the readiness probe. It stops on failures instead of launching a stale revision. Use your existing Python environment; no dependencies or systemd services are installed or changed. If the launcher itself changes during the update, it automatically re-executes the updated launcher once and repeats the checks. Existing runtimes are refused, not stopped automatically. On readiness timeout the foreground runtime is not killed or restarted; inspect the error. The default bind is loopback (`127.0.0.1:5050`); use your existing authorized SSH tunnel. Only when explicitly authorized for experimental physical overlay preview, append `--experimental-physical-overlay`.

This is an operator-run development convenience, not automatic deployment, a CI/release qualification check, or proof of the loaded runtime/physical safety. Verify the intended main SHA against its qualification before testing. The process/port checks are conservative and do not replace physical isolation or detect every possible competing service. No motor authorization or automatic driving resume is granted.

## Repository status (current snapshot)

### Actively used projects
- `PiSD/` — Pi-side driving runtime and web control
- `PiSD_Emulator/` — local simulator for the actual PiSD runtime and driving UI
- `PiServer/` — modular Flask runtime and web dashboard for camera/motor/control/model operations
- `piTrainer/` — desktop trainer for driving models (steer/throttle)

### Reference/archive artifacts
- `PiBooter/`, `CustomTrainer/` and `CustomDrive/` — inactive as of 2026-11-24; existing code retained, no further development unless explicitly requested.
- Legacy piCar snapshots, if present, are reference only.
- `PiServer_0_3_4/`, `PiServer_0_4_1/`
- timestamped `.zip` snapshots at repo root

## Runtime/version markers found in code

- `PiSD/pisd/__init__.py` — PiSD version
- `PiServer/piserver/app.py` — PiServer version
- `piTrainer/piTrainer/version.py` — piTrainer version

See the [stabilization acceptance gate](docs/stabilization_acceptance.md) for the merged and pending versions at the recorded inspection date.

> If patch-note files mention newer numbers than the constants above, treat those patch notes as historical documentation unless matching code is present.

## Requirements matrix

| Project | Python | Install command |
|---|---|---|
| PiSD | Check PiSD README | `pip install -r PiSD/requirements.txt` |
| PiServer | 3.10+ (3.11 preferred) | `pip install -r PiServer/requirements.txt` |
| piTrainer | 3.10+ (3.11 preferred) | `pip install -r piTrainer/requirements.txt` |

Pi-only optional runtime dependencies include `picamera2`, `RPi.GPIO` (or its rpi-lgpio alternative), and `tflite-runtime`. See [active dependency groups](docs/dependency_groups.md) and [candidate patch validation](docs/patch_package.md).

## Standard setup pattern

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
```

Then install the specific project requirements file.

## Launch commands (canonical)

- PiSD (simulation): `python PiSD/PiSD.py`
- PiSD Emulator: `python PiSD_Emulator/run_emulator.py --open-browser`
- PiServer: `python PiServer/server.py`
- piTrainer: `python piTrainer/main.py`

## Instructional docs index

- Engineering, refinement, and UI/UX update plans: [Development roadmaps](docs/roadmaps/README.md)
- Developer reference and engineering playbooks: [Developer handbook](docs/development/README.md)
- Development history and errors: [Development and regression log](docs/roadmaps/DEVELOPMENT_AND_ERROR_LOG.md)
- Repository maintenance/process: `INSTRUCTIONS.md`
- Cross-project bug prevention guidance: `BUG_PREVENTION_NOTES.md`
- PiServer usage: `PiServer/README.md`
- PiSD usage: `PiSD/README.md`
- piTrainer docs: `piTrainer/README.md`
- [Stabilization and release acceptance](docs/stabilization_acceptance.md)

## Known doc-version caveat

Some `PATCH_NOTES/` files document attempted or forward patches that may not match this checkout exactly. Validate behavior against code constants and entry points before deploying.

## Current integration status

The PiSD, PiServer, and piTrainer software roadmap is 56/56 and 9/9. PiSD Emulator is a new workstream; its current implementation and remaining browser-verification work are documented in `PiSD_Emulator/README.md`. See the [release-candidate handover](docs/roadmaps/RELEASE_CANDIDATE_HANDOVER.md) for the existing projects' verified versions, owner-approved web baseline, merge history and remaining physical/native acceptance gates.
