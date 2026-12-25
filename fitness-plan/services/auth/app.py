"""Сервіс автентифікації та авторизації: реєстрація, вхід, вихід, профіль."""
import re
import threading
from psycopg.types.json import Jsonb
import time
import uuid

import jwt
import psycopg
from flask import g, jsonify
from werkzeug.security import check_password_hash, generate_password_hash

from common import broker, db, web

SCHEMA = web.REVOKED_SCHEMA + """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    sex TEXT,
    age INTEGER,
    height_cm REAL
);
"""
SCHEMA += """
CREATE TABLE IF NOT EXISTS profile_events (
    id BIGSERIAL PRIMARY KEY, payload JSONB NOT NULL
);
"""
TOKEN_TTL = 3600
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
DUMMY_HASH = generate_password_hash("dummy-password")

db.init(SCHEMA)
app = web.create_app("auth")


def credentials():
    data = web.body()
    email, password = data.get("email"), data.get("password")
    if not isinstance(email, str) or len(email) > 254 or not EMAIL.fullmatch(email.strip()):
        raise web.ApiError("Некоректний email")
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise web.ApiError("Пароль: від 8 до 128 символів")
    return email.strip().lower(), password


def profile_of(user_id):
    rows = db.query("SELECT id, email, name, sex, age, height_cm FROM users WHERE id = %s", (user_id,))
    if not rows:
        raise web.ApiError("Користувача не знайдено", 404)
    return rows[0]


pending = threading.Event()


def relay_profiles():
    while True:
        try:
            with db.connect() as conn:
                event = conn.execute("SELECT * FROM profile_events ORDER BY id LIMIT 1 FOR UPDATE").fetchone()
                if event:
                    broker.publish("user.profile_updated", dict(event["payload"], version=event["id"]))
                    conn.execute("DELETE FROM profile_events WHERE id = %s", (event["id"],))
                    continue
        except Exception:
            app.logger.exception("Повторна спроба синхронізації профілю за 3 с")
        pending.wait(3)
        pending.clear()


threading.Thread(target=relay_profiles, daemon=True).start()


@app.post("/register")
def register():
    email, password = credentials()
    try:
        user = db.query("INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id",
                        (email, generate_password_hash(password)))[0]
    except psycopg.errors.UniqueViolation:
        raise web.ApiError("Такий email вже зареєстровано", 409)
    return jsonify(id=user["id"]), 201


@app.post("/login")
def login():
    email, password = credentials()
    rows = db.query("SELECT id, password_hash FROM users WHERE email = %s", (email,))
    # Хеш перевіряється завжди, щоб час відповіді не видавав наявність email.
    valid = check_password_hash(rows[0]["password_hash"] if rows else DUMMY_HASH, password)
    if not rows or not valid:
        raise web.ApiError("Неправильний email або пароль", 401)
    claims = {"sub": str(rows[0]["id"]), "jti": uuid.uuid4().hex, "exp": int(time.time()) + TOKEN_TTL}
    return jsonify(token=jwt.encode(claims, web.jwt_secret(), algorithm="HS256"))


@app.post("/logout")
@web.require_auth
def logout():
    # Спочатку сповіщаємо інші сервіси: якщо брокер недоступний, вихід треба повторити.
    try:
        broker.publish("user.logged_out", {"jti": g.claims["jti"], "exp": g.claims["exp"]})
    except Exception:
        app.logger.exception("Брокер недоступний")
        raise web.ApiError("Вихід не підтверджено. Повторіть спробу за кілька секунд", 503)
    web.revoke(g.claims)
    return "", 204


@app.get("/profile")
@web.require_auth
def get_profile():
    return jsonify(profile_of(g.user_id))


@app.put("/profile")
@web.require_auth
def update_profile():
    data = web.body()
    name = data.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise web.ApiError("Ім'я: від 1 до 80 символів")
    sex = web.choice(data, "sex", ("male", "female"))
    age = web.number(data, "age", 14, 100)
    if not isinstance(age, int):
        raise web.ApiError("Вік має бути цілим числом")
    height = web.number(data, "height_cm", 100, 250)
    payload = {"user_id": g.user_id, "sex": sex, "age": age, "height_cm": height}
    with db.connect() as conn:
        conn.execute("UPDATE users SET name = %s, sex = %s, age = %s, height_cm = %s WHERE id = %s",
                     (name.strip(), sex, age, height, g.user_id))
        version = conn.execute("INSERT INTO profile_events (payload) VALUES (%s) RETURNING id", (Jsonb(payload),)).fetchone()["id"]
    pending.set()
    return jsonify(**profile_of(g.user_id), version=version)
