#!/usr/bin/env python3
"""Bounded CI1-A diagnosis: same strict worker, fixed three-revision crossover.

Not a replacement for the five-round mandatory strict camera acceptance gate.
No production modifications, hardware, user data, or adaptive trial selection.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time

import benchmark_camera_workloads as camera

ROOT = Path(__file__).resolve().parents[1]
REFS = {
    "baseline": "14c57c990ff0f9bae2003e4e8aa552d17a4227c7",
    "parent": "15f9b6b9c1b7c126380dcf77f65a22cb8fe69fcb",
    "candidate": "84d070cc5f062c7fe88e78d130a377d29c76e4d1",
}
WORKER = ROOT / "tools/benchmark_performance_strict.py"
FIXTURE = ROOT / "tools/benchmark_camera_workloads.py"
ORDERS = tuple(itertools.permutations(REFS))
CASES = ("idle", "concurrent")
TARGETS = {"idle": 25.0, "concurrent": 10.0}
DURATION = 8
ROWS = 30000


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return camera.git(*args)


def show_bytes(ref, path):
    return subprocess.check_output(["git", "-C", str(ROOT), "show", f"{ref}:{path}"])


def summary(trials, case):
    samples = {
        name: [x["result"] for x in trials if x["case"] == case and x["revision_role"] == name]
        for name in REFS
    }
    assert all(len(series) == 6 for series in samples.values())
    metric = "cpu_s_per_wall_s"
    medians = {name: statistics.median(x[metric] for x in series)
               for name, series in samples.items()}
    reduction = {name: 100 * (1 - medians[name] / medians["baseline"])
                 for name in ("parent", "candidate")}
    paired = []
    for i in range(6):
        b, p, c = [samples[name][i][metric] for name in REFS]
        paired.append({"round": i + 1,
                       "candidate_vs_parent_pct": 100 * (c / p - 1),
                       "parent_vs_baseline_reduction_pct": 100 * (1 - p / b),
                       "candidate_vs_baseline_reduction_pct": 100 * (1 - c / b)})
    workload = {}
    for name, series in samples.items():
        workload[name] = {
            "counts_per_trial": [x["counts"] for x in series],
            "capture_cpu_ms": [x["cpu_ms_per_capture"] for x in series],
            "viewer_frames": [[v["frames"] for v in x["viewers"]] for x in series],
            "inference_p95_ms": [x["inference_p95_ms"] for x in series],
        }
    return {"median_cpu_s_per_wall_s": medians,
            "median_reduction_pct": reduction,
            "existing_target_pct": TARGETS[case],
            "meets_target_in_diagnostic": {k: v >= TARGETS[case] for k, v in reduction.items()},
            "paired_rounds": paired, "workload": workload}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    for ref in REFS.values():
        camera.trusted(ref)
    diagnostic_head = git("rev-parse", "HEAD")
    # Only this harness and its workflow may differ from the pinned candidate.
    changes = git("diff", "--name-only", REFS["candidate"], diagnostic_head).splitlines()
    allowed = {"tools/diagnose_core_ci1a_camera.py", ".github/workflows/core-ci1a-camera-diagnostic.yml"}
    assert set(changes) == allowed, changes
    assert not git("status", "--porcelain"), "dirty diagnostic checkout"
    subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                    REFS["parent"], REFS["candidate"]], check=True)
    subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                    REFS["baseline"], REFS["parent"]], check=True)
    inputs = {}
    for path in (WORKER, FIXTURE):
        relative = path.relative_to(ROOT).as_posix()
        for ref in (REFS["parent"], REFS["candidate"]):
            assert path.read_bytes() == show_bytes(ref, relative), (ref, relative)
        inputs[relative] = sha256(path)
    tracked = ("PiSD/pisd/services/camera_service.py", "PiSD/pisd/services/recording_service.py",
               "PiSD/pisd/services/motor_service.py", "PiSD/pisd/services/ai_drive_service.py",
               "PiSD/pisd/app.py")
    report = {
        "schema": 1, "status": "running", "diagnostic_only": True,
        "diagnostic_head": diagnostic_head, "revisions": REFS,
        "revision_trees": {name: git("rev-parse", ref + "^{tree}") for name, ref in REFS.items()},
        "input_sha256": inputs,
        "source_sha256": {name: {path: hashlib.sha256(show_bytes(ref, path)).hexdigest()
                                  for path in tracked} for name, ref in REFS.items()},
        "plan": {"rounds": 6, "cases": CASES, "orders": ORDERS,
                 "concurrent_order": "reverse of idle order", "duration_target_s": DURATION,
                 "rows": ROWS, "targets_pct": TARGETS,
                 "attribution_runs": 0, "max_trials": 36,
                 "no_adaptive_retries": True},
        "environment": {"python": sys.version, "platform": platform.platform(),
                        "processor": platform.processor(), "cpu_count": os.cpu_count(),
                        "runner_image": os.environ.get("ImageVersion"),
                        "run_id": os.environ.get("GITHUB_RUN_ID"),
                        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
                        "pip_freeze": subprocess.check_output([sys.executable, "-m", "pip", "freeze"],
                                                              text=True).splitlines()},
        "trials": [], "summary": {},
    }

    def save():
        temporary = output.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        temporary.replace(output)

    save()
    with tempfile.TemporaryDirectory(prefix="pidrive-ci1a-matched-") as temp:
        checkouts = {name: Path(temp) / name for name in REFS}
        try:
            for name, ref in REFS.items():
                git("worktree", "add", "--detach", str(checkouts[name]), ref)
            for round_no, order in enumerate(ORDERS, start=1):
                case_order = CASES if round_no % 2 else CASES[::-1]
                for case in case_order:
                    run_order = order if case == "idle" else order[::-1]
                    for position, name in enumerate(run_order, start=1):
                        trial = {"case": case, "round": round_no, "position": position,
                                 "revision_role": name, "revision": REFS[name],
                                 "started_unix_s": time.time()}
                        report["trials"].append(trial)
                        save()
                        cmd = [sys.executable, str(WORKER), "--worker",
                               "--checkout", str(checkouts[name]), "--revision", REFS[name],
                               "--component", "PiSD", "--case", case,
                               "--duration", str(DURATION), "--rows", str(ROWS)]
                        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen",
                               "PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1",
                               "OMP_NUM_THREADS": "1", "MPLCONFIGDIR": str(Path(temp) / "mpl")}
                        run = subprocess.run(cmd, capture_output=True, text=True, timeout=180, env=env)
                        trial.update(returncode=run.returncode, stderr=run.stderr,
                                     ended_unix_s=time.time())
                        if run.returncode:
                            trial["stdout"] = run.stdout
                            raise RuntimeError(f"strict worker failed: {case} {name} round {round_no}")
                        result = json.loads(run.stdout)
                        assert result["wall_s"] >= DURATION
                        assert result["cpu_s"] > 0
                        assert math.isclose(result["cpu_s"] / result["wall_s"],
                                            result["cpu_s_per_wall_s"], rel_tol=1e-12)
                        assert result["counts"]["capture_requests"] > 0
                        trial["result"] = result
                        save()
                        print(case, round_no, name, result["cpu_s_per_wall_s"], flush=True)
            report["summary"] = {case: summary(report["trials"], case) for case in CASES}
            report["status"] = "measurement_complete_not_qualification"
        except BaseException as exc:
            report["status"] = "incomplete"
            report["error"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            save()
            for checkout in checkouts.values():
                if checkout.exists():
                    git("worktree", "remove", "--force", str(checkout))
    print(json.dumps(report["summary"], indent=2), flush=True)


if __name__ == "__main__":
    main()
