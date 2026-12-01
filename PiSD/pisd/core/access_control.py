"""PiSD LAN authorization. Secrets stay outside saved runtime settings."""
from __future__ import annotations

import hmac
import math
import threading
import time
import ipaddress
import os
import secrets
from urllib.parse import urlsplit
from typing import Mapping

from pisd.core.errors import PiSDErrorCodes

MIN_TOKEN_LENGTH = 32
PIN_MAX_FAILURES = 5
PIN_LOCK_SECONDS = 1800


def configured_access_token(environment: Mapping[str, str] | None = None) -> str:
    env = os.environ if environment is None else environment
    token = str(env.get("PISD_ACCESS_TOKEN", "") or "")
    if token and (len(token) < MIN_TOKEN_LENGTH or len(token) > 4096 or
                  not token.isascii() or any(not 33 <= ord(ch) <= 126 for ch in token)):
        raise RuntimeError("PISD_ACCESS_TOKEN must be 32–4096 printable ASCII characters without spaces.")
    return token


def configured_operator_pin(environment: Mapping[str, str] | None = None) -> str:
    env = os.environ if environment is None else environment
    pin = str(env.get("PISD_OPERATOR_PIN", "") or "")
    if pin and (len(pin) != 4 or not pin.isascii() or not pin.isdecimal()):
        raise RuntimeError("PISD_OPERATOR_PIN must be exactly four ASCII digits.")
    return pin


def is_loopback(address: str | None) -> bool:
    try:
        return ipaddress.ip_address(str(address or "")).is_loopback
    except ValueError:
        return False


def validate_bind_host(host: str, environment: Mapping[str, str] | None = None) -> None:
    token = configured_access_token(environment)
    pin = configured_operator_pin(environment)
    if not (token or pin) and not (host == "localhost" or is_loopback(host)):
        raise RuntimeError("LAN binding requires PISD_ACCESS_TOKEN (32+ characters) or PISD_OPERATOR_PIN (four digits).")


def _matches(supplied, expected: str) -> bool:
    return (isinstance(supplied, str) and len(supplied) <= 4096 and
            hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")))


def _same_origin(request, *, require_proof: bool) -> bool:
    """Reject explicit cross-origin requests and require browser provenance for cookies.

    Modern same-origin fetch, native forms and sendBeacon provide Origin and/or
    Sec-Fetch-Site. This avoids adding an async CSRF-token dependency to STOP.
    Never trust X-Forwarded-* headers to establish the origin.
    """
    origin = request.headers.get("Origin")
    site = request.headers.get("Sec-Fetch-Site")
    if origin is not None and origin != request.host_url.rstrip("/"):
        return False
    if site is not None and site != "same-origin":
        return False
    return not require_proof or origin is not None or site == "same-origin"


def install_access_control(app, token: str, *, operator_pin: str = "", emulator_frame_port: int | None = None) -> None:
    if emulator_frame_port is not None and (type(emulator_frame_port) is not int or not 1024 <= emulator_frame_port <= 65535):
        raise ValueError("Invalid emulator control port.")
    from flask import jsonify, redirect, render_template, request, session, url_for

    # One bounded, process-wide PIN budget: changing IPs or cookies cannot
    # bypass it. Keep the lock check and comparison atomic across threads.
    required = bool(token or operator_pin)
    pin_lock = threading.Lock()
    pin_failures = 0
    pin_locked_until = 0.0
    app.secret_key = secrets.token_bytes(32)
    app.config.update(
        PISD_TOKEN_REQUIRED=required,
        SESSION_COOKIE_NAME="pisd_operator_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=os.environ.get("PISD_SESSION_SECURE") == "1",
    )

    def denied(message, status=403):
        return jsonify(ok=False, code=PiSDErrorCodes.API_AUTH_REQUIRED if status == 401
                       else PiSDErrorCodes.API_ACCESS_DENIED, message=message), status

    @app.before_request
    def protect_routes():
        mutation = request.method not in {"GET", "HEAD", "OPTIONS"}
        if not required:
            try:
                host = urlsplit(request.host_url).hostname
            except ValueError:
                host = None
            # Also reject DNS-rebinding hostnames even when peer is loopback.
            if not is_loopback(request.remote_addr) or not (host == "localhost" or is_loopback(host)):
                return denied("Remote access requires an operator token.")
            if mutation and not _same_origin(request, require_proof=False):
                return denied("Cross-origin request denied.")
            # Legacy local scripts can omit browser headers; reject simple HTML
            # form bodies without provenance (possible old-browser CSRF).
            if mutation and request.mimetype in {"application/x-www-form-urlencoded", "multipart/form-data", "text/plain"} and not _same_origin(request, require_proof=True):
                return denied("Browser request origin could not be verified.")
            return None

        if request.endpoint in {"pisd_login", "pisd_login_submit"}:
            if mutation and not _same_origin(request, require_proof=True):
                return denied("Login origin could not be verified.")
            return None

        # Explicit bearer credentials are not ambient browser cookies.
        authorization = request.headers.get("Authorization", "")
        if token and authorization.startswith("Bearer ") and _matches(authorization[7:], token):
            if mutation and not _same_origin(request, require_proof=False):
                return denied("Cross-origin request denied.")
            return None

        if session.get("pisd_authorized") is not True:
            if request.method == "GET" and not request.path.startswith(("/api/", "/testing/static/")) and request.path != "/video_feed":
                return redirect(url_for("pisd_login"))
            return denied("Operator authentication required.", 401)

        if mutation and not _same_origin(request, require_proof=True):
            return denied("Browser request origin could not be verified.")
        return None

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        if (emulator_frame_port is not None and app.config.get("pisd_runtime_mode") == "emulator"
                and is_loopback(request.remote_addr) and request.host.split(":", 1)[0] == "127.0.0.1"):
            # CSP checks all ancestors; trust only the selected controller origin.
            response.headers.pop("X-Frame-Options", None)
            response.headers.add("Content-Security-Policy", f"frame-ancestors http://127.0.0.1:{emulator_frame_port}")
        else:
            response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if not request.path.startswith("/testing/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def login_page(error="", status=200, retry_after=None):
        response = app.make_response((render_template("login.html", error=error,
                                                       pin_mode=bool(operator_pin)), status))
        if retry_after is not None:
            response.headers["Retry-After"] = str(retry_after)
        return response

    @app.get("/login")
    def pisd_login():
        if not required or session.get("pisd_authorized") is True:
            return redirect(url_for("v17_drive"))
        return login_page()

    @app.post("/login")
    def pisd_login_submit():
        nonlocal pin_failures, pin_locked_until
        if not required:
            return redirect(url_for("v17_drive"), code=303)
        # Neither credential is persisted in URLs, cookies, logs or settings.
        supplied = request.form.get("token")
        if operator_pin:
            with pin_lock:
                now = time.monotonic()
                if pin_locked_until and now >= pin_locked_until:
                    pin_locked_until = 0.0
                    pin_failures = 0
                if now < pin_locked_until:
                    session.clear()
                    return login_page("Too many incorrect PIN attempts. Try again later.", 429,
                                      max(1, math.ceil(pin_locked_until - now)))
                if not _matches(supplied, operator_pin):
                    pin_failures += 1
                    session.clear()
                    if pin_failures >= PIN_MAX_FAILURES:
                        pin_locked_until = now + PIN_LOCK_SECONDS
                        return login_page("Too many incorrect PIN attempts. Try again later.", 429,
                                          PIN_LOCK_SECONDS)
                    return login_page("Incorrect operator PIN.", 401)
                pin_failures = 0
        elif not _matches(supplied, token):
            session.clear()
            return login_page("Incorrect operator token.", 401)
        session.clear()
        session["pisd_authorized"] = True
        return redirect(url_for("v17_drive"), code=303)
