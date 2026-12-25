"""Сервіс аналітики фізичної форми: заміри тіла та зміни складу тіла."""
from datetime import date

from flask import g, jsonify

from common import broker, db, web
from composition import composition

SCHEMA = web.REVOKED_SCHEMA + """
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER PRIMARY KEY,
    sex TEXT NOT NULL,
    age INTEGER NOT NULL,
    height_cm REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS measurements (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    measured_on TEXT NOT NULL,
    weight_kg REAL NOT NULL,
    neck_cm REAL,
    chest_cm REAL,
    waist_cm REAL,
    hips_cm REAL
);
"""
SCHEMA += """
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS version BIGINT DEFAULT 0;
ALTER TABLE measurements ADD COLUMN IF NOT EXISTS snapshot JSONB;
"""
CIRCUMFERENCES = ("neck_cm", "chest_cm", "waist_cm", "hips_cm")
COMPARED = ("weight_kg", *CIRCUMFERENCES, "fat_percent", "fat_mass_kg", "muscle_mass_kg")


def save_profile(p):
    """Локальна копія даних профілю, отримана подією від сервісу auth."""
    db.query("INSERT INTO profiles (user_id, sex, age, height_cm, version) VALUES (%s, %s, %s, %s, %s) "
             "ON CONFLICT (user_id) DO UPDATE SET sex = EXCLUDED.sex, age = EXCLUDED.age, "
             "height_cm = EXCLUDED.height_cm, version = EXCLUDED.version "
             "WHERE profiles.version < EXCLUDED.version",
             (p["user_id"], p["sex"], p["age"], p["height_cm"], p.get("version", 1)))


db.init(SCHEMA)
app = web.create_app("analytics")
consumer_ready = broker.consume("analytics.events",
                                {"user.profile_updated": save_profile, "user.logged_out": web.revoke})


@app.get("/ready")
def ready():
    return ("ok", 200) if consumer_ready.is_set() else ("waiting for broker", 503)


@app.post("/measurements")
@web.require_auth
def add_measurement():
    data = web.body()
    try:
        measured_on = date.fromisoformat(data.get("measured_on"))
    except (TypeError, ValueError):
        raise web.ApiError("Дата у форматі РРРР-ММ-ДД")
    if not date(1900, 1, 1) <= measured_on <= date.today():
        raise web.ApiError("Перевірте дату заміру")
    weight = web.number(data, "weight_kg", 25, 400)
    sizes = [web.number(data, key, 15, 250, required=False) for key in CIRCUMFERENCES]
    row = db.query(
        "INSERT INTO measurements (user_id, measured_on, weight_kg, neck_cm, chest_cm, waist_cm, hips_cm, snapshot) "
        "SELECT %s, %s, %s, %s, %s, %s, %s, to_jsonb(p) FROM profiles p WHERE user_id = %s RETURNING id",
        (g.user_id, measured_on.isoformat(), weight, *sizes, g.user_id))
    if not row:
        raise web.ApiError("Заповніть профіль і дочекайтеся синхронізації", 409)
    return jsonify(id=row[0]["id"]), 201


@app.get("/measurements")
@web.require_auth
def history():
    """Заміри з розрахованим складом тіла та зміною відносно попереднього."""
    profiles = db.query("SELECT * FROM profiles WHERE user_id = %s", (g.user_id,))
    rows = db.query("SELECT * FROM measurements WHERE user_id = %s ORDER BY measured_on, id", (g.user_id,))
    previous = None
    for row in rows:
        row.update(composition(row.pop("snapshot") or (profiles[0] if profiles else None), row))
        row["change"] = {
            key: round(row[key] - previous[key], 1)
            for key in COMPARED
            if previous and row[key] is not None and previous[key] is not None
        }
        previous = row
    return jsonify(profile_version=profiles[0]["version"] if profiles else 0, profile_ready=bool(profiles), items=rows)
