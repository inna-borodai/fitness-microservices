"""Спільна основа сервісів: перевірка JWT, помилки, метрики."""
import functools
import os
import threading
import time
from collections import Counter

import jwt
from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException

from common import db

REVOKED_SCHEMA = """
CREATE TABLE IF NOT EXISTS revoked_tokens (jti TEXT PRIMARY KEY, expires_at BIGINT NOT NULL);
"""


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def jwt_secret():
    secret = os.environ["JWT_SECRET"]
    if len(secret) < 32:
        raise RuntimeError("JWT_SECRET має містити щонайменше 32 символи")
    return secret


def revoke(payload):
    db.query("INSERT INTO revoked_tokens (jti, expires_at) VALUES (%s, %s) ON CONFLICT DO NOTHING",
             (payload["jti"], payload["exp"]))
    db.query("DELETE FROM revoked_tokens WHERE expires_at < %s", (int(time.time()),))


def require_auth(view):
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme != "Bearer" or not token:
            raise ApiError("Потрібна авторизація", 401)
        try:
            claims = jwt.decode(token, jwt_secret(), algorithms=["HS256"],
                                options={"require": ["exp", "sub", "jti"]})
        except jwt.InvalidTokenError:
            raise ApiError("Недійсний або прострочений токен", 401)
        if db.query("SELECT 1 AS x FROM revoked_tokens WHERE jti = %s", (claims["jti"],)):
            raise ApiError("Сесію завершено", 401)
        g.user_id, g.claims = int(claims["sub"]), claims
        return view(*args, **kwargs)
    return wrapper


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Очікується JSON-об'єкт")
    return data


def number(data, key, low, high, required=True):
    value = data.get(key)
    if value is None or value == "":
        if required:
            raise ApiError(f"Поле {key} є обов'язковим")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ApiError(f"Поле {key}: число від {low} до {high}")
    return value


def choice(data, key, allowed):
    value = data.get(key)
    if value not in allowed:
        raise ApiError(f"Поле {key}: одне зі значень {', '.join(allowed)}")
    return value


def create_app(service):
    jwt_secret()  # не стартуємо без секрету
    app = Flask(service)
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
    requests_total, seconds_total, lock = Counter(), Counter(), threading.Lock()

    @app.before_request
    def start_timer():
        g.started = time.perf_counter()

    @app.after_request
    def record(response):
        if request.path not in ("/metrics", "/health", "/ready"):
            with lock:
                requests_total[response.status_code] += 1
                seconds_total[response.status_code] += time.perf_counter() - g.started
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.errorhandler(ApiError)
    def api_error(error):
        return jsonify(error=error.message), error.status

    @app.errorhandler(Exception)
    def unexpected(error):
        if isinstance(error, HTTPException):
            return jsonify(error=error.description), error.code
        app.logger.exception("Внутрішня помилка")
        return jsonify(error="Внутрішня помилка сервера"), 500

    @app.get("/health")
    def health():
        db.query("SELECT 1 AS x")
        return jsonify(status="ok", service=service)

    @app.get("/metrics")
    def metrics():
        lines = ["# TYPE http_requests_total counter",
                 "# TYPE http_request_duration_seconds_total counter"]
        with lock:
            for status, count in requests_total.items():
                labels = f'{{service="{service}",status="{status}"}}'
                lines.append(f"http_requests_total{labels} {count}")
                lines.append(f"http_request_duration_seconds_total{labels} {seconds_total[status]:.6f}")
        return "\n".join(lines) + "\n", 200, {"Content-Type": "text/plain; version=0.0.4"}

    return app
