#!/usr/bin/env python3
"""M07 diagnostic only. Run after strict workloads with identical installed
dependencies. Never alter production camera, workload, quality or thresholds.
Test exact frame and JPEG bytes before any timing comparisons."""
import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import cv2

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"PiSD"))
from pisd.services.camera_service import CameraService

def run():
    p=argparse.ArgumentParser()
    p.add_argument("--revision",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    sha=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    assert sha==a.revision
    assert np.__version__.split(".")[0]=="1"
    assert tuple(int(x) for x in cv2.__version__.split(".")[:2])<(4,12)
    def make_state(w,h):
        return SimpleNamespace(config=SimpleNamespace(width=w,height=h,preview_quality=65),
            frame_seq=0,_sim_geometry=None,_note_encode_time=lambda _:None)
    def original(s):
        return CameraService._make_simulated_frame(s)
    def alternative(s,kind):
        w,h,seq=s.config.width,s.config.height,s.frame_seq
        if s._sim_geometry is None or s._sim_geometry[0]!=(w,h):
            x=np.linspace(0,255,w,dtype=np.uint8)
            y=np.linspace(0,255,h,dtype=np.uint8)[:,None]
            s._sim_geometry=((w,h),x,y,x[None,:]//2+y//2,np.arange(256,dtype=np.uint8))
        _,x,y,blue_base,codes=s._sim_geometry
        horizontal=((x[None,:]+seq*3)%255).astype(np.uint8,copy=False)
        vertical=((y+seq*5)%255).astype(np.uint8,copy=False)
        lut=((codes+seq*7)%255).astype(np.uint8)
        if kind=="repeat":
            frame=cv2.merge((cv2.repeat(horizontal,h,1),cv2.repeat(vertical,1,w),cv2.LUT(blue_base,lut)))
        else:
            frame=np.empty((h,w,3),dtype=np.uint8)
            frame[:,:,0]=horizontal
            frame[:,:,1]=vertical
            frame[:,:,2]=cv2.LUT(blue_base,lut)
        cv2.putText(frame,f"PiSD SIM {seq}",(12,max(24,h//8)),cv2.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),2,cv2.LINE_AA)
        return frame
    def encode(s,frame):
        data=CameraService._encode_jpeg(s,frame)
        assert data
        return data
    kinds=["repeat","assign"]
    result={"revision":sha,"numpy":np.__version__,"opencv":cv2.__version__,
            "source_sha256":hashlib.sha256((ROOT/"PiSD/pisd/services/camera_service.py").read_bytes()).hexdigest(),
            "quality":65,"parity":[],"timing":[],"note":"Diagnostic, not strict workload acceptance. No production change."}
    for w,h in [(64,48),(426,240),(640,480),(1280,720),(390,844)]:
        ref=make_state(w,h)
        variants={k:make_state(w,h) for k in kinds}
        for seq in list(range(0,256))+[257,1024,9362,65535,65536,1000000]:
            ref.frame_seq=seq
            expected=original(ref)
            assert expected.flags.owndata
            expected_jpeg=encode(ref,expected)
            for k,state in variants.items():
                state.frame_seq=seq
                actual=alternative(state,k)
                assert actual.flags.owndata and np.array_equal(actual,expected),(w,h,seq,k)
                assert encode(state,actual)==expected_jpeg,(w,h,seq,k,"jpeg")
                result["parity"].append({"size":[w,h],"sequence":seq,"variant":k,"frame_sha256":hashlib.sha256(expected.tobytes()).hexdigest(),"jpeg_sha256":hashlib.sha256(expected_jpeg).hexdigest()})
    for w,h in [(426,240),(640,480)]:
        for include_jpeg in [False,True]:
            for round_id in range(7):
                order=["original"]+kinds
                shift=round_id%len(order)
                order=order[shift:]+order[:shift]
                for kind in order:
                    s=make_state(w,h)
                    def generate():
                        return original(s) if kind=="original" else alternative(s,kind)
                    for seq in range(20):
                        s.frame_seq=seq
                        frame=generate()
                        if include_jpeg:encode(s,frame)
                    start=time.process_time_ns()
                    for seq in range(20,220):
                        s.frame_seq=seq
                        frame=generate()
                        if include_jpeg:encode(s,frame)
                    elapsed=time.process_time_ns()-start
                    result["timing"].append({"size":[w,h],"include_jpeg":include_jpeg,"round":round_id,"variant":kind,"frames":200,"cpu_ns":elapsed})
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2))
    print("Exact frame and JPEG parity cases",len(result["parity"]),"timed samples",len(result["timing"]))

if __name__=="__main__":
    run()
