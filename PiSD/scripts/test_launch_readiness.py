"""Real loopback WSGI probe, with no physical adapters or mutation."""
import os
import threading
import unittest
from unittest.mock import patch

from flask import Flask, jsonify
from werkzeug.serving import make_server

from pisd.core.access_control import install_access_control
from pisd.core.launch_readiness import wait_for_http


class ReadinessTests(unittest.TestCase):
    def probe(self, *, token="", pin="", mode="basic_simulation", hardware=False,
              status=200, actual_app="PiSD"):
        with patch.dict(os.environ, {"PISD_ACCESS_TOKEN": token, "PISD_OPERATOR_PIN": pin}):
            app = Flask(__name__)
            install_access_control(app, token, operator_pin=pin)

            @app.get("/api/status")
            def read_status():
                return jsonify(app=actual_app, runtime_mode=mode, hardware_requested=False), status

            server = make_server("127.0.0.1", 0, app, threaded=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                return wait_for_http("127.0.0.1", server.server_port,
                                     hardware_requested=hardware, timeout=0.6)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_real_http_status(self):
        self.assertEqual(self.probe(), "status verified")

    def test_token_authentication(self):
        self.assertEqual(self.probe(token="x"*32), "status verified")

    def test_pin_authentication_without_login(self):
        self.assertEqual(self.probe(pin="1234"), "operator authentication required; service status not verified")

    def test_wrong_runtime_mode(self):
        self.assertIsNone(self.probe(mode="hardware"))

    def test_wrong_hardware_request(self):
        self.assertIsNone(self.probe(hardware=True))

    def test_wrong_app(self):
        self.assertIsNone(self.probe(actual_app="other"))

    def test_http_failure(self):
        self.assertIsNone(self.probe(status=500))


if __name__ == "__main__":
    unittest.main()
