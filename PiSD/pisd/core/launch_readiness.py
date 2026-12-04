"""Operator-run HTTP startup reporting; never grants motor authority."""
from __future__ import annotations

import http.client
import json
import sys
import threading
import time

from pisd.core.access_control import configured_access_token, configured_operator_pin
from pisd.core.errors import PiSDErrorCodes


def wait_for_http(host, port, *, hardware_requested, timeout=15.0, stop=None):
    """Bounded GET-only probe of the bound local server. No login attempts."""
    stop = stop if stop is not None else threading.Event()
    token = configured_access_token()
    pin = configured_operator_pin()
    headers = {"Authorization": "Bearer " + token} if token else {}
    deadline = time.monotonic() + timeout
    expected_mode = "hardware" if hardware_requested else "basic_simulation"
    while not stop.is_set() and time.monotonic() < deadline:
        connection = http.client.HTTPConnection(host, port, timeout=min(1.0, max(0.01, deadline-time.monotonic())))
        try:
            connection.request("GET", "/api/status", headers=headers)
            response = connection.getresponse()
            raw = response.read(1024 * 1024 + 1)
            if len(raw) <= 1024 * 1024:
                data = json.loads(raw)
                if isinstance(data, dict):
                    if (response.status == 200 and data.get("app") == "PiSD"
                            and data.get("hardware_requested") is hardware_requested
                            and data.get("runtime_mode") == expected_mode):
                        return "status verified"
                    if (response.status == 401 and pin and not token
                            and data.get("code") == PiSDErrorCodes.API_AUTH_REQUIRED):
                        return "operator authentication required; service status not verified"
        except (OSError, ValueError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        stop.wait(min(0.25, max(0.0, deadline-time.monotonic())))
    return None


def serve_with_readiness(app, host, port, *, hardware_requested):
    """Use the threaded Werkzeug WSGI server underlying Flask app.run.

    Bind before probing so an occupied port cannot report success.
    Preserve foreground shutdown; do not kill/restart a hardware runtime on
    an HTTP timeout. Readiness is HTTP reachability, not hardware admission.
    """
    from werkzeug.serving import make_server

    if host != "127.0.0.1":
        raise ValueError("Readiness reporting requires loopback.")
    server = make_server(host, port, app, threaded=True)
    stop = threading.Event()

    def report():
        result = wait_for_http(host, server.server_port, hardware_requested=hardware_requested,
                               stop=stop)
        if stop.is_set():
            return
        if result:
            print(f"[PiSD] HTTP READY: http://{host}:{server.server_port}/ ({result}). "
                  "Driving still requires explicit authorization.", flush=True)
        else:
            print("[PiSD] HTTP NOT READY: startup probe timed out. "
                  "Server remains in foreground; inspect the error and stop manually if needed.",
                  file=sys.stderr, flush=True)

    reporter = threading.Thread(target=report, name="pisd-http-readiness", daemon=True)
    try:
        reporter.start()
        server.serve_forever()
    finally:
        stop.set()
        server.server_close()
