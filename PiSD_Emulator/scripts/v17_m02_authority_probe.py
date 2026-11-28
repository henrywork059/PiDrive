"""M02 actual HTTP authority checks on the isolated running emulator."""
import json
import time
from pathlib import Path


def capture_v17_authority(browser,runtime,origin,output,revision):
    report={"revision":revision,"hardware_enabled":False,"checks":[]}
    path=Path(output)/"v17-m02-authority.json"
    assert runtime.status()["hardware_enabled"] is False
    ctx=browser.new_context()
    try:
        api=ctx.request
        def post(route,data=None,headers=None):
            return api.post(origin+route,data=data or {},headers=headers or {})
        def neutral():
            m=runtime.status()["engine"]["motor"]
            assert abs(m["left_intended"])<.001 and abs(m["right_intended"])<.001,m
            return [m["left_intended"],m["right_intended"]]
        def claim():
            r=post("/api/v17/authority/claim",{"safety_ack":True,"enable_motor_output":True})
            assert r.ok,r.status
            return r.json()["authority_token"]
        def send(token,seq):
            return post("/api/control/manual",{"steering":0,"throttle":.2,"safety_ack":True,"enable_motor_output":True},
                        {"X-PiSD-V17":"1","X-PiSD-Authority":token,"X-PiSD-Sequence":str(seq)})
        assert post("/api/control/stop").ok
        token=claim()
        assert post("/api/control/manual",{"throttle":.2}).status==409
        movement=send(token,2)
        assert movement.ok
        lease=movement.json()["manual_lease_id"]
        assert post("/api/control/heartbeat",{"lease_id":lease}).status==409
        assert post("/api/control/heartbeat",{"lease_id":lease},{"X-PiSD-V17":"1","X-PiSD-Authority":token}).ok
        report["checks"].append({"case":"owner_bound_manual_renewal","legacy_status":409,"owner_status":200})
        m=runtime.status()["engine"]["motor"]
        assert m["left_intended"]>0 and m["right_intended"]>0,m
        assert send(token,1).status==409 and send(token,2).status==409
        report["checks"].append({"case":"exclusive_sequence","virtual_output":[m["left_intended"],m["right_intended"]]})
        assert post("/api/control/stop").ok
        assert send(token,3).status==409
        assert post("/api/control/heartbeat",{"lease_id":lease},{"X-PiSD-V17":"1","X-PiSD-Authority":token}).status==409
        report["checks"].append({"case":"stale_after_stop","output":neutral(),"stale_renewal_status":409})
        fresh=claim()
        assert fresh!=token and send(token,4).status==409 and send(fresh,1).ok
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            m=runtime.status()["engine"]["motor"]
            if abs(m["left_intended"])<.001 and abs(m["right_intended"])<.001:
                break
            time.sleep(.03)
        # Renew cannot recreate expired authority. Allow the independent
        # authority watchdog one existing check interval after motor expiry.
        time.sleep(.3)
        assert send(fresh,2).status==409
        assert post("/api/v17/authority/renew",headers={"X-PiSD-Authority":fresh}).status==409
        report["checks"].append({"case":"network_timeout_no_replay","output":neutral()})
    finally:
        try: post("/api/control/stop")
        finally:
            ctx.close()
            path.write_text(json.dumps(report,indent=2),encoding="utf-8")
