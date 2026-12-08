"""Access-control decorators and lightweight rate limiting."""
from __future__ import annotations

import functools
import threading
import time
from collections import defaultdict, deque
from typing import Callable

from flask import abort, current_app, jsonify, request
from flask_login import current_user

from app.utils.security import client_ip

_rate_state: dict[str, deque] = defaultdict(deque)
_rate_lock = threading.Lock()


def rate_limit(bucket: str, limit: int, window_seconds: int = 60) -> Callable:
    """Simple in-process sliding-window rate limiter.

    Suitable for a single-process hackathon deployment.  For horizontally
    scaled deployments swap this for Flask-Limiter + Redis (see README).
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if not current_app.config.get("RATE_LIMIT_ENABLED", True):
                return func(*args, **kwargs)
            key = f"{bucket}:{client_ip()}"
            now = time.time()
            with _rate_lock:
                hits = _rate_state[key]
                while hits and now - hits[0] > window_seconds:
                    hits.popleft()
                if len(hits) >= limit:
                    retry = int(window_seconds - (now - hits[0])) + 1
                    if request.path.startswith("/api/") or request.is_json:
                        resp = jsonify(
                            {
                                "ok": False,
                                "error": "rate_limited",
                                "message": "Too many requests. Please slow down.",
                            }
                        )
                        resp.status_code = 429
                        resp.headers["Retry-After"] = str(retry)
                        return resp
                    abort(429)
                hits.append(now)
            return func(*args, **kwargs)

        return wrapper

    return decorator


def admin_required(func: Callable) -> Callable:
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            abort(401)
        if not current_user.is_admin:
            abort(403)
        return func(*args, **kwargs)

    return wrapper


def api_login_required(func: Callable) -> Callable:
    """Authenticate via browser session or an optional API key."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if current_user.is_authenticated:
            return func(*args, **kwargs)
        expected = current_app.config.get("PUBLIC_API_KEY", "")
        provided = request.headers.get("X-API-Key", "")
        if expected and provided and _constant_time_equals(expected, provided):
            return func(*args, **kwargs)
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "authentication_required",
                    "message": "Sign in or send a valid X-API-Key header.",
                }
            ),
            401,
        )

    return wrapper


def _constant_time_equals(a: str, b: str) -> bool:
    import hmac

    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
