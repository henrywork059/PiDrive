"""Recording finalisation following a fenced unified AI deactivation.

Never acquire the recording operation lock or wait for storage on the
authority/STOP path. Serialize API recording mutations and the finalizer;
keep the failure state until an explicit, successful recording stop.
"""
from threading import Event, Lock, Thread


class AIRecordingTransition:
    def __init__(self, recorder):
        self.recorder = recorder
        self._state = Lock()
        self._operation = Lock()
        self._done = Event()
        self._done.set()
        self._phase = "idle"
        self._message = ""

    def status(self, *, wait=False):
        if wait:
            # UI observation budget only, not a motor/watchdog deadline.
            self._done.wait(5)
        with self._state:
            return {"state": self._phase, "message": self._message}

    def ready(self):
        with self._state:
            return self._phase == "idle"

    def _complete(self, error):
        with self._state:
            self._phase = "failed" if error else "idle"
            self._message = error or ""
            self._done.set()

    def request_stop(self):
        # Invoked only after authority revocation and the neutral attempt.
        # Do not inspect recorder state or wait on file I/O here.
        with self._state:
            if self._phase != "idle":
                return
            self._phase = "pending"
            self._message = "Finalising AI recording."
            self._done.clear()
        try:
            Thread(target=self._finish, name="PiSDAIRecordingFinalizer",
                   daemon=True).start()
        except Exception as exc:
            self._complete("Recording finalisation could not start: " + str(exc))

    @staticmethod
    def _confirmed_off(state):
        return (state.get("running") is False
                and state.get("finalising") is False
                and not state.get("active_session"))

    def _finish(self):
        with self._operation:
            try:
                state = self.recorder.status()
                if state.get("active_session"):
                    result = self.recorder.stop()
                    if result.get("ok") is not True:
                        raise RuntimeError(result.get("message") or "Recording STOP refused.")
                    state = result.get("recording") or {}
                if not self._confirmed_off(state):
                    raise RuntimeError("Recording finalisation not confirmed.")
            except Exception as exc:
                self._complete("Recording finalisation failed: " + str(exc))
            else:
                self._complete(None)

    def start(self, *args, **kwargs):
        with self._operation:
            if not self.ready():
                return {"ok": False, "message": "Finish or retry the previous AI recording first.",
                        "recording": self.recorder.status()}
            return self.recorder.start(*args, **kwargs)

    def stop(self):
        with self._operation:
            phase = self.status()["state"]
            if phase == "pending":
                return {"ok": False, "message": "AI recording finalisation is pending.",
                        "recording": self.recorder.status()}
            result = self.recorder.stop()
            if (phase == "failed" and result.get("ok") is True
                    and self._confirmed_off(result.get("recording") or {})):
                self._complete(None)
            return result
