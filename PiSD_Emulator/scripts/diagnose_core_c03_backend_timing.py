"""D02 passive backend/rate measurement and isolated integration probes.

No production watchdog wiring, deadline selection, hardware, or recovery.
Uses the actual trained synthetic fixture exported by qualified CI 46271014987.
The experiment is bounded, and all failures are retained.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("TF_NUM_INTEROP_THREADS", "1")
os.environ.setdefault("TF_NUM_INTRAOP_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "PiSD"), str(ROOT / "PiSD_Emulator")]
from pisd_emulator.runtime import PiSDRuntime
from pisd.core.ai_progress_watchdog import ProvisionalAIProgressWatchdog, ProgressRejected

PIN = "aca531fb7e5aef711e5c1720f76d4673867a9e86"
FIXTURES = {
    "keras": ("vd1k_synthetic.keras", "d2b15541fe704716cdd4f58d790f658a03d1d62785d54460a0d88dfdca843a44"),
    "tflite": ("vd1k_synthetic.tflite", "4ebcbeae269e6c52f065a975356f3dbb2494c444536a1503659c1af3159745de"),
}
RATES = (1, 5, 20, 60)
LOADS = ("idle", "recording")
CAP = 1024
# These are test fixture durations, NOT proposed production watchdog timing.
FAULT_TEST_BUDGET_NS = 400_000_000


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait(check, timeout=10):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        value = check()
        if value:
            return value
        time.sleep(.005)
    raise AssertionError("Test observation did not complete")


def open_runtime(workspace, fixture, expected_detail):
    port, control = free_port(), free_port()
    while control == port:
        control = free_port()
    runtime = PiSDRuntime(ROOT, workspace=workspace, port=port, control_port=control)
    try:
        runtime.start()
        camera, motor, ai, recording = (runtime._app.config["pisd_services"][k]
                                        for k in ("camera","motor","ai_drive","recording"))
        assert motor.hardware_enabled is False and motor.requested_hardware is False
        assert runtime.status()["gpio_access"] is False
        for p in (fixture, fixture.with_name(fixture.name+".manifest.json")):
            shutil.copy2(p, workspace/"models"/p.name)
        start = time.perf_counter_ns()
        result = ai.load_model(fixture.name)
        load_ns = time.perf_counter_ns() - start
        assert result.get("ok") is True, result
        status = ai.status()
        assert status["backend_detail"] == expected_detail, status
        wait(lambda: camera.get_jpeg_frame_info()[0])
        return runtime, camera, motor, ai, recording, load_ns
    except BaseException:
        runtime.close()
        raise


def output(runtime):
    m = runtime.engine.snapshot()["motor"]
    return {k:m[k] for k in ("left_intended","right_intended")}


def passive_case(fixture, expected_detail, rate, load, record, evidence):
    with tempfile.TemporaryDirectory(prefix="ci1c-backend-") as temp:
        runtime, camera, motor, ai, recorder, load_ns = open_runtime(Path(temp), fixture, expected_detail)
        samples = []
        lock = threading.Lock()
        local = threading.local()
        first_input = []
        original_frame, original_predict = ai._get_frame_info, ai._predict_from_jpeg
        original_commit = motor.commit_ai_generation
        original_once = ai.predict_once
        failures = []
        record["model_load_ns"] = load_ns
        record["backend_detail"] = ai.status()["backend_detail"]
        def frame(*args, **kwargs):
            value = original_frame(*args, **kwargs)
            local.current = {"frame_seq":int(value[1] or 0),
                             "frame_observed_ns":time.perf_counter_ns()}
            if not first_input:
                first_input.append(bytes(value[0]))
            return value
        def predict(*args, **kwargs):
            row = local.current
            row["inference_started_ns"] = time.perf_counter_ns()
            prediction = original_predict(*args, **kwargs)
            row["inference_finished_ns"] = time.perf_counter_ns()
            row["raw_prediction"] = list(map(float,prediction))
            return prediction
        def commit(generation, *, steering, throttle):
            row = dict(local.current)
            row.update(generation_before=generation, commit_started_ns=time.perf_counter_ns())
            result = original_commit(generation, steering=steering, throttle=throttle)
            row.update(commit_finished_ns=time.perf_counter_ns(), generation_after=result[2],
                       adapter_accepted_output=result[3]["adapter_accepted_output"],
                       intended={"left_intended":result[3]["last_intended_left"],
                                 "right_intended":result[3]["last_intended_right"]})
            row["virtual_output"] = output(runtime)
            row["virtual_sample_ns"] = time.perf_counter_ns()
            with lock:
                if len(samples) >= CAP:
                    raise AssertionError("Fixed evidence capacity exceeded")
                samples.append(row)
            return result
        def once(*args,**kwargs):
            result = original_once(*args,**kwargs)
            if not result.get("ok"):
                with lock:
                    failures.append(str(result.get("message","inference failure")))
            return result
        ai._get_frame_info, ai._predict_from_jpeg = frame,predict
        motor.commit_ai_generation = commit
        ai.predict_once = once
        try:
            ai.apply_settings({"update_hz":rate})
            assert ai._settings["update_hz"] == rate
            if load == "recording":
                started = recorder.start(camera,motor,label="d02_fixture",fps=10,
                    command_source="ai_safe_command",ai_status_provider=ai.status)
                assert started.get("ok") is True, started
            assert ai.start(camera,motor,mode="drive",safety_ack=True,enable_motor_output=True).get("ok") is True
            record["measurement_start_ns"] = time.perf_counter_ns()
            time.sleep(12 if rate == 1 else 6)
            record["measurement_end_ns"] = time.perf_counter_ns()
            record["stop"] = ai.stop(motor)
            assert record["stop"].get("ok") is True, record["stop"]
            assert output(runtime) == {"left_intended":0., "right_intended":0.}
            if load == "recording":
                record["recorded_frames"] = recorder.status()["frame_count"]
                assert recorder.stop().get("ok") is True
                assert record["recorded_frames"] > 0
            with lock:
                record["samples"] = list(samples)
                record["inference_failures"] = list(failures)
            assert not failures, failures
            fresh = [x for x in samples if "inference_finished_ns" in x]
            assert len(fresh) >= 2, "Insufficient fresh observations"
            for i,x in enumerate(samples):
                assert x["frame_seq"] > 0
                assert x["generation_after"] == x["generation_before"]+1
                if i:
                    assert x["generation_before"] == samples[i-1]["generation_after"]
                assert x["frame_observed_ns"] <= x["commit_started_ns"] <= x["commit_finished_ns"] <= x["virtual_sample_ns"]
                assert x["adapter_accepted_output"] is not None
                for side,v in x["intended"].items():
                    assert abs(v-x["virtual_output"][side]) <= .00011
                if "inference_finished_ns" in x:
                    assert x["frame_observed_ns"] <= x["inference_started_ns"] <= x["inference_finished_ns"] <= x["commit_started_ns"]
            assert all(a["frame_seq"] < b["frame_seq"] for a,b in zip(fresh,fresh[1:]))
            record["status"] = "pass"
        finally:
            # Keep partial measurements on failure.
            with lock:
                record["samples"] = list(samples)
                record["inference_failures"] = list(failures)
            if first_input:
                path = evidence / (record["id"]+"-first.jpg")
                path.write_bytes(first_input[0])
                record["first_frame"] = {"file":path.name,"sha256":digest(path)}
            runtime.close()


def isolated_fault_case(fixture, detail, active, record):
    """Actual loaded model/camera/virtual motor, synthetic held-result barrier.

    This deliberately does NOT wire the prototype into the live AI worker.
    A test-owned thread invokes the real model, holds its result, and attempts
    a late guarded commit after independent expiry while the camera progresses.
    """
    with tempfile.TemporaryDirectory(prefix="ci1c-fault-") as temp:
        runtime,camera,motor,ai,_,_ = open_runtime(Path(temp),fixture,detail)
        watchdog = ProvisionalAIProgressWatchdog(motor,test_budget_ns=FAULT_TEST_BUDGET_NS)
        entered,release = threading.Event(),threading.Event()
        failures=[]
        result={}
        worker=None
        try:
            gen=watchdog.begin_test_session(worker=True)
            if active:
                # Seed explicit test output (not a prediction accuracy claim).
                frame,seq,_,_=camera.get_jpeg_frame_info()
                now=time.monotonic_ns()
                gen=watchdog.commit(generation=gen,frame_seq=int(seq),steering=0.,throttle=.3,
                    reused=False,inference_started_ns=now,inference_finished_ns=now)[2]
                assert output(runtime)=={"left_intended":.3,"right_intended":.3}
            deadline=watchdog.status()["deadline_ns"]
            frame,seq,_,_=camera.get_jpeg_frame_info()
            record.update(test_budget_ns=FAULT_TEST_BUDGET_NS,deadline_ns=deadline,
                          camera_seq_before=seq,output_before=output(runtime),generation_before=gen)
            def held_result():
                try:
                    started=time.monotonic_ns()
                    prediction=ai._predict_from_jpeg(frame)
                    finished=time.monotonic_ns()
                    result.update(inference_started_ns=started,inference_finished_ns=finished,
                                  prediction=list(map(float,prediction)))
                    entered.set()
                    if not release.wait(10):
                        raise RuntimeError("Test barrier timeout")
                    try:
                        watchdog.commit(generation=gen,frame_seq=int(seq),steering=float(prediction[0]),
                            throttle=float(prediction[1]),reused=False,inference_started_ns=started,
                            inference_finished_ns=finished)
                    except ProgressRejected:
                        result["late_rejected"]=True
                    else:
                        raise AssertionError("Late result unexpectedly committed")
                except Exception as exc:
                    failures.append(repr(exc))
                    entered.set()
            worker=threading.Thread(target=held_result,name="C03RealHeldResult")
            worker.start()
            assert entered.wait(10)
            assert not failures,failures
            wait(lambda:watchdog.status()["state"]=="expired")
            terminal=watchdog.status()
            record["terminal"]=terminal
            record["output_at_expiry"]=output(runtime)
            assert terminal["neutral_confirmed"] is True
            assert record["output_at_expiry"]=={"left_intended":0.,"right_intended":0.}
            wait(lambda:camera.get_jpeg_frame_info()[1]>seq)
            record["camera_seq_after"]=camera.get_jpeg_frame_info()[1]
            record["generation_at_expiry"]=motor.output_generation()
            release.set()
            worker.join(10)
            assert not worker.is_alive() and not failures,failures
            assert result["late_rejected"] is True
            assert motor.output_generation()==record["generation_at_expiry"]
            assert output(runtime)=={"left_intended":0.,"right_intended":0.}
            record["status"]="pass"
        finally:
            release.set()
            if worker is not None:worker.join(10)
            watchdog.close()
            record["held_result"]=result
            record["errors"]=failures
            record["watchdog_after_close"]=watchdog.status()
            record["held_thread_alive"]=bool(worker and worker.is_alive())
            runtime.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture",type=Path,required=True)
    p.add_argument("--runtime",choices=("tensorflow","tflite_runtime","ai_edge_litert"),required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    head=git("rev-parse","HEAD")
    sources={}
    for name in ("PiSD/pisd/services/ai_drive_service.py","PiSD/pisd/services/motor_service.py",
                 "PiSD/pisd/core/ai_progress_watchdog.py","PiSD_Emulator/pisd_emulator/runtime.py"):
        raw=(ROOT/name).read_bytes()
        assert raw==subprocess.check_output(["git","-C",str(ROOT),"show",f"{PIN}:{name}"])
        sources[name]=hashlib.sha256(raw).hexdigest()
    packages=subprocess.check_output([sys.executable,"-m","pip","freeze"],text=True).splitlines()
    report={"schema":1,"source_revision":PIN,"diagnostic_head":head,"source_sha256":sources,
            "fixture_artifact":15313663661,"fixture_run":46271014987,
            "run_id":os.environ.get("GITHUB_RUN_ID"),"attempt":os.environ.get("GITHUB_RUN_ATTEMPT"),
            "runtime_requested":args.runtime,"platform":platform.platform(),"python":sys.version,
            "packages":packages,"cpu_count":os.cpu_count(),"clock":"time.perf_counter_ns",
            "clock_info":vars(time.get_clock_info("perf_counter")),"hardware_enabled":False,
            "production_deadline_selected":False,"production_watchdog_active":False,
            "rates":RATES,"loads":LOADS,"status":"running","trials":[],"fault_probes":[]}
    def save():
        path=args.output/"results.json"
        temp=path.with_suffix(".tmp")
        temp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        temp.replace(path)
    save()
    failed=False
    models=("keras","tflite") if args.runtime=="tensorflow" else ("tflite",)
    for kind in models:
        name,sha=FIXTURES[kind]
        fixture=args.fixture/"models"/name
        assert digest(fixture)==sha
        manifest=fixture.with_name(name+".manifest.json")
        assert json.loads(manifest.read_text())["model_sha256"]==sha
        for file in (fixture,manifest):shutil.copy2(file,args.output/file.name)
        detail="tensorflow.keras" if kind=="keras" else ("tensorflow.lite" if args.runtime=="tensorflow" else args.runtime)
        for rate in RATES:
            for load in LOADS:
                row={"id":f"{kind}-{rate}-{load}","model":name,"model_sha256":sha,
                     "expected_backend_detail":detail,"rate_hz":rate,"load":load,"status":"running"}
                report["trials"].append(row)
                try:passive_case(fixture,detail,rate,load,row,args.output)
                except Exception as exc:row.update(status="fail",error=repr(exc));failed=True
                save()
                print(row["id"],row["status"],flush=True)
        # Two fixed held-result integration cases per actual backend.
        for active in (False,True):
            row={"model":name,"backend_detail":detail,"case":"active" if active else "startup","status":"running"}
            report["fault_probes"].append(row)
            try:isolated_fault_case(fixture,detail,active,row)
            except Exception as exc:row.update(status="fail",error=repr(exc));failed=True
            save()
            print(kind,row["case"],row["status"],flush=True)
    report["status"]="failed" if failed else "measurement_complete_not_final_qualification"
    save()
    if failed:raise SystemExit(1)


if __name__=="__main__":
    main()
