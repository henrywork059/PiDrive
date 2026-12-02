"""M02 process-local authority contract, simulation only."""
import tempfile
import time
import unittest
from unittest.mock import patch
from pisd.app import create_app


class AuthorityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=create_app(hardware_enabled=False,runtime_root=self.tmp.name)
        self.client=self.app.test_client()
        self.motor=self.app.config["pisd_services"]["motor"]
        self.ai=self.app.config["pisd_services"]["ai_drive"]
        self.fence=self.app.config["pisd_authority_fence"]

    def tearDown(self):
        self.client.post("/api/control/stop",json={})
        self.ai.close()
        self.motor.close()
        self.app.config["pisd_services"]["camera"].stop()
        self.tmp.cleanup()

    def claim(self):
        r=self.client.post("/api/v17/authority/claim",json={"safety_ack":True,"enable_motor_output":True})
        self.assertEqual(r.status_code,200,r.get_json())
        return r.get_json()["authority_token"]

    def send(self,token,seq,throttle=.2):
        return self.client.post("/api/control/manual",json={"steering":0,"throttle":throttle,"safety_ack":True,"enable_motor_output":True},
                                headers={"X-PiSD-V17":"1","X-PiSD-Authority":token,"X-PiSD-Sequence":str(seq)})

    def test_experimental_physical_overlay_stays_explicit_and_hardware_only(self):
        self.assertEqual(self.client.get("/drive?mode=manual&overlay=physical_v1").status_code,403)
        page=self.client.get("/drive?mode=manual")
        self.assertEqual(page.status_code,200)
        self.assertNotIn(b'data-v17-physical-hardware-preview="true"',page.data)
        with self.assertRaisesRegex(ValueError,"requires explicit hardware mode"):
            create_app(hardware_enabled=False,experimental_physical_overlay=True,runtime_root=self.tmp.name)
        with self.assertRaisesRegex(ValueError,"requires explicit hardware mode"):
            create_app(hardware_enabled=False,experimental_physical_overlay="true",runtime_root=self.tmp.name)

    def test_opted_in_hardware_cockpit_defaults_to_physical_v1_without_actuation(self):
        # Actual app/templates with deliberately hardware-disabled services:
        # test the route contract only, never construct real GPIO adapters.
        from pisd.services.camera_service import CameraService
        from pisd.services.motor_service import MotorService
        def camera(*args, **kwargs):
            kwargs["hardware_enabled"] = False
            return CameraService(*args, **kwargs)
        def motor(*args, **kwargs):
            kwargs["hardware_enabled"] = False
            return MotorService(*args, **kwargs)
        with tempfile.TemporaryDirectory() as root:
            with patch("pisd.app.CameraService", side_effect=camera), patch("pisd.app.MotorService", side_effect=motor):
                app=create_app(hardware_enabled=True,experimental_physical_overlay=True,runtime_root=root)
            try:
                client=app.test_client()
                for path in ("/drive", "/drive?mode=manual", "/drive?mode=ai", "/drive?mode=manual&overlay=physical_v1"):
                    page=client.get(path)
                    self.assertEqual(page.status_code,200)
                    self.assertIn(b'data-v17-physical-hardware-preview="true"',page.data)
                    self.assertIn(b'data-v17-physical-candidate="true"',page.data)
                status=client.get("/api/ai/status").get_json()
                self.assertIn("emulator",status)
                self.assertIsNone(status["emulator"])
                self.assertTrue(status["hardware_requested"])
                state=app.config["pisd_services"]["motor"].status()
                self.assertFalse(state["hardware_enabled"])
                self.assertFalse(state["manual_lease_active"])
                self.assertEqual(state["last_left"],0)
                self.assertEqual(state["last_right"],0)
            finally:
                services=app.config["pisd_services"]
                services["ai_drive"].close()
                services["camera"].stop()
                services["motor"].close()

    def test_explicit_claim_survives_acknowledged_manual_neutral_then_fresh_input(self):
        token=self.claim()
        self.assertEqual(self.send(token,1).status_code,200)
        release=self.send(token,2,throttle=0)
        self.assertEqual(release.status_code,200)
        state=release.get_json()["motor"]
        self.assertFalse(state["manual_lease_active"])
        for key in ("last_left","last_right","last_intended_left","last_intended_right"):
            self.assertEqual(state[key],0)
        self.assertEqual(self.send(token,2).status_code,409)
        self.assertEqual(self.send(token,3).status_code,200)
        self.client.post("/api/control/stop",json={})
        self.assertNotEqual(self.send(token,4).status_code,200)

    def test_manual_throttle_unfenced_and_non_emulator_refused(self):
        self.assertEqual(self.client.post("/api/ai/manual-throttle", json={"throttle": .5}).status_code,403)
        token=self.claim()
        headers={"X-PiSD-V17":"1","X-PiSD-Authority":token,"X-PiSD-Sequence":"1"}
        response=self.client.post("/api/ai/manual-throttle",json={
            "throttle":.5,"safety_ack":True,"enable_motor_output":True},headers=headers)
        self.assertNotEqual(response.status_code,200)
        self.assertEqual(self.motor.last_left,0)
        self.assertEqual(self.motor.last_right,0)

    def test_manual_throttle_source_limits_and_zero_release(self):
        self.ai.apply_settings({"output_mode":"steering_manual_throttle","max_throttle":.2,
                                "max_steering":.6,"steering_smoothing":0,"throttle_smoothing":1})
        self.assertEqual(self.ai.apply_safety(.9,.9),{"steering":0.0,"throttle":0.0})
        # Unit-level state only, real hardware-free motor adapter; not a
        # replacement for the integrated emulator/browser authority suite.
        with self.ai._lock:
            self.ai._running=True
            self.ai._drive_output_enabled=True
            self.ai._mode="drive"
            self.ai._drive_motor_generation=self.motor.output_generation()
        try:
            self.assertTrue(self.ai.set_manual_throttle(.5,self.motor)["ok"])
            self.assertAlmostEqual(self.ai.apply_safety(.9,-1)["throttle"],.1)
            self.assertAlmostEqual(self.ai.apply_safety(.9,-1)["steering"],.6)
            self.assertTrue(self.ai.set_manual_throttle(0,self.motor)["ok"])
            self.assertEqual(self.ai.apply_safety(.9,1),{"steering":0.0,"throttle":0.0})
            self.assertEqual(self.motor.last_left,0)
            # AIM-D03 supersedes the former signed reverse-input expectation.
            for invalid in (-.5, -1, 1.01, float("nan"), float("inf"), True, "0.5", None):
                self.assertFalse(self.ai.set_manual_throttle(invalid,self.motor)["ok"])
                self.assertEqual(self.ai.apply_safety(.9,1),{"steering":0.0,"throttle":0.0})
            self.assertTrue(self.ai.set_manual_throttle(.5,self.motor)["ok"])
            with self.ai._lock:
                self.ai._manual_throttle_deadline=time.monotonic()-1
            self.assertTrue(self.ai.manual_throttle_expired())
            self.assertFalse(self.ai.set_manual_throttle(.5,self.motor)["ok"])
            self.assertEqual(self.ai.apply_safety(.9,1),{"steering":0.0,"throttle":0.0})
        finally:
            self.ai.stop(self.motor)

    def test_fenced_ai_drive_requires_explicit_model_load(self):
        token=self.claim()
        with patch.object(self.ai, "_ensure_model_ready_for_run", side_effect=AssertionError("Implicit model load forbidden")) as load:
            result=self.client.post("/api/ai/start",json={"mode":"drive","safety_ack":True,"enable_motor_output":True},
                headers={"X-PiSD-V17":"1","X-PiSD-Authority":token,"X-PiSD-Sequence":"1"})
            self.assertEqual(result.status_code,409,result.get_json())
            self.assertIn("Load a ready AI model",result.get_json()["message"])
            load.assert_not_called()
        self.assertFalse(self.ai.status()["drive_output_enabled"])
        self.assertEqual(self.motor.last_left,0)
        self.assertEqual(self.motor.last_right,0)

    def test_unified_recording_finalisation_blocks_new_drive_on_failure(self):
        recorder=self.app.config["pisd_services"]["recording"]
        transition=self.fence.recording_transition
        token=self.claim()
        # Set the same session marker established by a successful fenced
        # unified start; real recording service + neutral/revocation route.
        with self.fence.lock:
            self.fence.unified_ai_used=True
        started=self.client.post("/api/recording/start",json={"label":"ai_mode","fps":6})
        self.assertEqual(started.status_code,200,started.get_json())
        sid=started.get_json()["recording"]["active_session"]["session_id"]
        original=recorder._finalise_manifest_locked
        def fail_closed(*args, **kwargs):
            if kwargs.get("open_session"):
                return original(*args, **kwargs)
            raise OSError("injected finalisation failure")
        try:
            with patch.object(recorder,"_finalise_manifest_locked",side_effect=fail_closed):
                stop=self.client.post("/api/control/stop",json={})
                self.assertEqual(stop.status_code,200,stop.get_json())
                self.assertEqual(self.motor.last_left,0)
                self.assertEqual(self.motor.last_right,0)
                state=self.client.get("/api/recording/status?await_ai_finalization=1").get_json()
                self.assertEqual(state["ai_recording_transition"]["state"],"failed",state)
                self.assertEqual(state["recording"]["active_session"]["session_id"],sid)
                denied=self.client.post("/api/ai/start",json={"mode":"drive","safety_ack":True,"enable_motor_output":True})
                self.assertEqual(denied.status_code,409,denied.get_json())
                self.assertIn("finalisation failed",denied.get_json()["message"])
                self.assertFalse(self.ai.status()["drive_output_enabled"])
            retry=self.client.post("/api/recording/stop",json={})
            self.assertEqual(retry.status_code,200,retry.get_json())
            self.assertTrue(transition.ready())
            self.assertFalse(recorder.status()["active_session"])
        finally:
            if recorder.status()["active_session"]:
                recorder.stop()
            recorder.close()

    def test_fixed_throttle_mutation_refused_before_save(self):
        original=self.client.get("/api/settings").get_json()["settings"]
        with self.ai._lock:
            self.ai._drive_output_enabled=True
        try:
            for endpoint,payload in (("/api/settings",{"ai_mode":{"fixed_throttle":.91}}),
                                     ("/api/settings/apply",{"ai_mode":{"fixed_throttle":.91}}),
                                     ("/api/ai/config",{"fixed_throttle":.91}),
                                     ("/api/settings/reset",{"confirm":True})):
                response=self.client.post(endpoint,json=payload)
                self.assertEqual(response.status_code,409,(endpoint,response.get_json()))
            self.assertEqual(self.client.get("/api/settings").get_json()["settings"],original)
        finally:
            with self.ai._lock:
                self.ai._drive_output_enabled=False

    def test_fence_sequence_stop_and_legacy(self):
        self.assertEqual(self.client.post("/api/v17/authority/claim",json={"safety_ack":"true","enable_motor_output":True}).status_code,403)
        token=self.claim()
        self.assertEqual(self.client.post("/api/v17/authority/claim",json={"safety_ack":True,"enable_motor_output":True}).status_code,409)
        self.assertEqual(self.client.post("/api/control/manual",json={"throttle":.3}).status_code,409)
        self.assertEqual(self.send(token,2).status_code,200)
        self.assertGreater(self.motor.last_left,0)
        self.assertEqual(self.send(token,1).status_code,409)
        self.assertEqual(self.send(token,2).status_code,409)
        self.assertEqual(self.client.post("/api/control/stop",json={}).status_code,200)
        self.assertEqual(self.send(token,3).status_code,409)
        self.assertEqual(self.motor.last_left,0)
        fresh=self.claim()
        self.assertNotEqual(fresh,token)
        self.assertEqual(self.send(token,4).status_code,409)
        self.assertEqual(self.send(fresh,1).status_code,200)
        self.client.post("/api/control/stop",json={})
        self.assertEqual(self.client.post("/api/control/manual",json={"throttle":.2}).status_code,200)

    def test_timeout_no_replay(self):
        token=self.claim()
        self.assertEqual(self.send(token,1).status_code,200)
        deadline=time.monotonic()+2.5
        while self.fence.token is not None and time.monotonic()<deadline:
            time.sleep(.02)
        self.assertIsNone(self.fence.token)
        self.assertEqual(self.motor.last_left,0)
        self.assertEqual(self.send(token,2).status_code,409)
        self.assertEqual(self.client.post("/api/v17/authority/renew",headers={"X-PiSD-Authority":token}).status_code,409)

    def test_fault_and_takeover_require_new_claim(self):
        token=self.claim()
        with self.ai._lock:
            self.ai._drive_output_enabled=True
            self.ai._mode="drive"
        self.assertEqual(self.send(token,1).status_code,409)
        self.assertFalse(self.ai.status()["drive_output_enabled"])
        self.assertEqual(self.motor.last_left,0)
        self.assertEqual(self.send(token,2).status_code,409)
        fresh=self.claim()
        with self.ai._lock:
            self.ai._camera_frame_fault_latched=True
        self.assertEqual(self.send(fresh,1).status_code,409)
        self.assertTrue(self.ai.safety_status()["latched"])
        self.assertEqual(self.client.post("/api/v17/authority/claim",json={"safety_ack":True,"enable_motor_output":True}).status_code,423)

    def test_revoked_start_ticket_cannot_commit(self):
        token=self.claim()
        with self.fence.lock:
            self.assertTrue(self.fence.authorize(token,"1"))
            ticket=(self.fence.epoch,self.fence.sequence,token)
        self.client.post("/api/control/stop",json={})
        with self.fence.start_guard(ticket) as permitted:
            self.assertFalse(permitted)

    def test_camera_stop_revokes_active_claim(self):
        token=self.claim()
        self.assertEqual(self.send(token,1).status_code,200)
        self.client.post("/api/camera/stop",json={})
        self.assertIsNone(self.fence.token)
        self.assertEqual(self.motor.last_left,0)
        self.assertEqual(self.send(token,2).status_code,409)

    def test_nonascii_token_and_failed_stop_require_explicit_recovery(self):
        token=self.claim()
        self.assertEqual(self.send("é"*64,1).status_code,409)
        self.assertEqual(self.send(token,1).status_code,200)
        with patch.object(self.motor.left,"stop",return_value=False):
            result=self.client.post("/api/control/stop",json={})
            self.assertEqual(result.status_code,503)
        self.assertTrue(self.fence.neutral_unconfirmed)
        self.assertEqual(self.client.post("/api/v17/authority/claim",json={"safety_ack":True,"enable_motor_output":True}).status_code,503)
        self.assertEqual(self.client.post("/api/control/stop",json={}).status_code,200)
        self.assertFalse(self.fence.neutral_unconfirmed)
        self.assertNotEqual(self.claim(),token)

    def test_scoped_release_cannot_revoke_new_owner(self):
        old=self.claim()
        self.client.post("/api/control/stop",json={})
        fresh=self.claim()
        self.assertEqual(self.client.post("/api/v17/authority/release",headers={"X-PiSD-Authority":old}).status_code,409)
        self.assertEqual(self.send(fresh,1).status_code,200)
        self.assertEqual(self.client.post("/api/v17/authority/release",headers={"X-PiSD-Authority":fresh}).status_code,200)
        self.assertEqual(self.motor.last_left,0)
        self.assertEqual(self.send(fresh,2).status_code,409)

    def test_claim_discards_old_correction(self):
        self.ai.set_manual_correction(.4,.3)
        self.claim()
        self.assertFalse(self.ai.status()["manual_correction"]["active"])
        self.assertEqual(self.ai.status()["manual_correction"]["throttle"],0)

    def test_manual_renewal_requires_current_authority(self):
        token=self.claim()
        result=self.send(token,1)
        self.assertEqual(result.status_code,200)
        lease=result.get_json()["manual_lease_id"]
        self.assertTrue(lease)
        for headers in ({}, {"X-PiSD-V17":"1","X-PiSD-Authority":"a"*64}):
            self.assertEqual(self.client.post("/api/control/heartbeat",json={"lease_id":lease},headers=headers).status_code,409)
        self.assertEqual(self.client.post("/api/control/heartbeat",json={"lease_id":lease},headers={"X-PiSD-V17":"1","X-PiSD-Authority":token}).status_code,200)
        self.assertEqual(self.fence.sequence,1)
        self.client.post("/api/control/stop",json={})
        self.assertEqual(self.client.post("/api/control/heartbeat",json={"lease_id":lease},headers={"X-PiSD-V17":"1","X-PiSD-Authority":token}).status_code,409)
        classic=self.client.post("/api/control/manual",json={"throttle":.2})
        self.assertEqual(classic.status_code,200)
        self.assertEqual(self.client.post("/api/control/heartbeat",json={"lease_id":classic.get_json()["manual_lease_id"]}).status_code,200)

    def test_manual_supersedes_preparing_legacy_ai_start(self):
        with self.fence.lock:
            ticket=(self.fence.epoch,self.fence.sequence,None)
        self.assertEqual(self.client.post("/api/control/manual",json={"throttle":.2}).status_code,200)
        with self.fence.start_guard(ticket) as permitted:
            self.assertFalse(permitted)
        self.assertGreater(self.motor.last_left,0)

    def test_failed_neutral_claim(self):
        with patch.object(self.motor.left,"stop",return_value=False):
            r=self.client.post("/api/v17/authority/claim",json={"safety_ack":True,"enable_motor_output":True})
            self.assertEqual(r.status_code,503)
        self.assertIsNone(self.fence.token)


if __name__=="__main__":
    unittest.main()
