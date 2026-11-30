"""Fixed hardware-disabled C03 diagnostic; no production activation or D02 selection."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import subprocess
import sys
import threading
import time

from pisd.core.ai_progress_watchdog import ProvisionalAIProgressWatchdog, ProgressRejected
from pisd.services.motor_service import MotorService

ROOT = Path(__file__).resolve().parents[2]
PIN = "e7b9672870420ea8e4f50cc4470ed15b1dd4e1c2"
CASES = ("startup_held", "active_held", "reused_result", "new_owner")
# Explicit diagnostic fixtures ONLY. Not a recommended production deadline.
BUDGETS = (200_000_000, 400_000_000)
LOADS = ("idle", "python_thread")
REPEATS = 2
TEST_WAIT_S = 5


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def raw_trial(case, budget, load, record):
    events = []
    event_lock = threading.Lock()
    stop_load = threading.Event()
    release = threading.Event()
    entered = threading.Event()
    rejected = []
    errors = []
    load_thread = inference_thread = wd = motor = None
    def sink(payload):
        with event_lock:
            events.append({"ns": time.monotonic_ns(), "left": payload["left_hardware"],
                           "right": payload["right_hardware"]})
    def busy():
        n = 0
        while not stop_load.is_set():
            n = (n + 1) % 1000003
    def fresh(gen, seq):
        start = time.monotonic_ns()
        return wd.commit(generation=gen, frame_seq=seq, steering=0., throttle=.3,
                         reused=False, inference_started_ns=start,
                         inference_finished_ns=time.monotonic_ns())[2]
    try:
        motor = MotorService(hardware_enabled=False, output_sink=sink)
        assert motor.hardware_enabled is False and motor.requested_hardware is False
        if load == "python_thread":
            load_thread = threading.Thread(target=busy, name="C03DiagnosticLoad")
            load_thread.start()
        wd = ProvisionalAIProgressWatchdog(motor, test_budget_ns=budget)
        gen = wd.begin_test_session(worker=True)
        if case != "startup_held":
            gen = fresh(gen, 1)
        record["initial_deadline_ns"] = wd.status()["deadline_ns"]
        record["initial_generation"] = gen
        if case in ("startup_held", "active_held"):
            def held():
                start = time.monotonic_ns()
                entered.set()
                if not release.wait(TEST_WAIT_S * 2):
                    errors.append("held test barrier timed out")
                    return
                try:
                    wd.commit(generation=gen, frame_seq=1 if case == "startup_held" else 2,
                              steering=0., throttle=.8, reused=False,
                              inference_started_ns=start, inference_finished_ns=time.monotonic_ns())
                except ProgressRejected:
                    rejected.append(True)
                except Exception as exc:
                    errors.append(repr(exc))
                else:
                    errors.append("late inference unexpectedly accepted")
            inference_thread = threading.Thread(target=held, name="C03DiagnosticHeldInference")
            inference_thread.start()
            assert entered.wait(TEST_WAIT_S)
        elif case == "reused_result":
            # One reuse at a fixed fraction of the remaining test duration.
            # No adaptive retries; an early expiry is retained as a failed trial.
            time.sleep(budget / 4 / 1e9)
            gen = wd.commit(generation=gen, frame_seq=1, steering=0., throttle=.3,
                            reused=True)[2]
            record["after_reuse_deadline_ns"] = wd.status()["deadline_ns"]
            assert record["after_reuse_deadline_ns"] == record["initial_deadline_ns"]
        elif case == "new_owner":
            assert motor.stop()
            motor.update(0., .4, control_source="other")
            record["new_owner_generation"] = motor.output_generation()
        until = time.monotonic() + TEST_WAIT_S
        # Observe only. The independent worker, not poll(), enforces expiry.
        while wd.status()["state"] == "armed" and time.monotonic() < until:
            time.sleep(.002)
        terminal = wd.status()
        record["terminal"] = terminal
        record["motor_before_cleanup"] = motor.status()
        if case == "new_owner":
            assert terminal["state"] == "superseded", terminal
            assert motor.status()["adapter_accepted_output"] == {"left":.4,"right":.4}
            assert terminal["neutral_confirmed"] is None
        else:
            assert terminal["state"] == "expired", terminal
            assert terminal["neutral_confirmed"] is True
            assert motor.status()["adapter_accepted_output"] == {"left":0.,"right":0.}
            record["expiry_jitter_ns"] = terminal["expired_at_ns"] - record["initial_deadline_ns"]
            record["neutral_completion_ns"] = terminal["stop_finished_at_ns"] - record["initial_deadline_ns"]
            assert record["neutral_completion_ns"] >= record["expiry_jitter_ns"] >= 0
        if inference_thread is not None:
            release.set()
            inference_thread.join(TEST_WAIT_S)
            assert not inference_thread.is_alive()
            assert rejected == [True] and not errors, (rejected, errors)
        else:
            try:
                fresh(gen, 2)
            except ProgressRejected:
                rejected.append(True)
            else:
                raise AssertionError("Late result accepted")
        wd.close()
        assert not wd.status()["worker_alive"]
        with event_lock:
            record["outputs_before_cleanup"] = list(events)
        pairs = [(e["left"],e["right"]) for e in record["outputs_before_cleanup"]]
        expected = {
            "startup_held": [(0.,0.)],
            "active_held": [(.3,.3),(0.,0.)],
            "reused_result": [(.3,.3),(.3,.3),(0.,0.)],
            "new_owner": [(.3,.3),(0.,0.),(.4,.4)],
        }[case]
        assert pairs == expected, (pairs, expected)
        record["status"] = "pass"
    finally:
        release.set()
        stop_load.set()
        if inference_thread is not None:
            inference_thread.join(TEST_WAIT_S)
        if wd is not None:
            wd.close()
        if motor is not None:
            motor.close()
        if load_thread is not None:
            load_thread.join(TEST_WAIT_S)
        with event_lock:
            record["all_outputs"] = list(events)
        record["late_rejected"] = rejected
        record["thread_errors"] = errors
        record["threads_after_cleanup"] = [t.name for t in threading.enumerate()
            if t.name in ("PiSDProvisionalAIWatchdog","C03DiagnosticLoad","C03DiagnosticHeldInference")]
        assert not record["threads_after_cleanup"], record["threads_after_cleanup"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    head = git("rev-parse", "HEAD")
    assert set(git("diff","--name-only",PIN,head).splitlines()) == {
        "PiSD/scripts/diagnose_core_c03_watchdog.py",
        ".github/workflows/core-ci1c-watchdog-diagnostic.yml"}
    inputs = {}
    for name in ("PiSD/pisd/core/ai_progress_watchdog.py","PiSD/pisd/services/motor_service.py"):
        raw = (ROOT / name).read_bytes()
        assert raw == subprocess.check_output(["git","-C",str(ROOT),"show",f"{PIN}:{name}"])
        inputs[name] = hashlib.sha256(raw).hexdigest()
    report = {"schema":1,"diagnostic_only":True,"production_deadline_selected":False,
              "hardware_enabled":False,"source_revision":PIN,"diagnostic_head":head,
              "source_tree":git("rev-parse",PIN+"^{tree}"),"source_sha256":inputs,
              "run_id":os.environ.get("GITHUB_RUN_ID"),"run_attempt":os.environ.get("GITHUB_RUN_ATTEMPT"),
              "python":sys.version,"platform":platform.platform(),"cpu_count":os.cpu_count(),
              "clock":"time.monotonic_ns","clock_info":vars(time.get_clock_info("monotonic")),
              "test_budgets_ns":BUDGETS,"loads":LOADS,"cases":CASES,"repeats":REPEATS,
              "max_trials":len(CASES)*len(BUDGETS)*len(LOADS)*REPEATS,
              "limits":"Synthetic held inference; virtual sink; observation overhead; not physical or worst-case timing.",
              "status":"running","trials":[]}
    def save():
        temp = args.output.with_suffix(".tmp")
        temp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        temp.replace(args.output)
    save()
    failed = False
    for rep in range(REPEATS):
        for budget in BUDGETS:
            for load in LOADS:
                for case in CASES:
                    row={"repeat":rep+1,"test_budget_ns":budget,"load":load,"case":case,
                         "status":"running","started_ns":time.monotonic_ns()}
                    report["trials"].append(row)
                    try:
                        raw_trial(case,budget,load,row)
                    except Exception as exc:
                        failed=True
                        row.update(status="fail",error=repr(exc))
                    row["finished_ns"]=time.monotonic_ns()
                    save()
                    print(rep+1,budget,load,case,row["status"],flush=True)
    report["status"]="failed" if failed else "measurement_complete_not_qualification"
    save()
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
