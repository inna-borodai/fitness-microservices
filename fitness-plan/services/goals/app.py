"""Сервіс управління цілями: короткострокові та довгострокові фітнес-цілі."""
from datetime import date

from flask import g, jsonify

from common import broker, db, web

SCHEMA = web.REVOKED_SCHEMA + """
CREATE TABLE IF NOT EXISTS goals (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    term TEXT NOT NULL,
    title TEXT NOT NULL,
    target_value REAL,
    deadline TEXT NOT NULL
);
"""
SCHEMA += "ALTER TABLE goals ADD COLUMN IF NOT EXISTS start_value REAL;"
TYPES = ("weight_loss", "muscle_gain", "health")
TERMS = ("short", "long")

db.init(SCHEMA)
app = web.create_app("goals")
consumer_ready = broker.consume("goals.events", {"user.logged_out": web.revoke})


@app.get("/ready")
def ready():
    return ("ok", 200) if consumer_ready.is_set() else ("waiting for broker", 503)


def goal_fields():
    data = web.body()
    title = data.get("title")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
        raise web.ApiError("Назва: від 1 до 120 символів")
    try:
        deadline = date.fromisoformat(data.get("deadline"))
    except (TypeError, ValueError):
        raise web.ApiError("Термін у форматі РРРР-ММ-ДД")
    if deadline < date.today():
        raise web.ApiError("Дата завершення не може бути в минулому")
    kind = web.choice(data, "type", TYPES)
    weight = kind == "weight_loss"
    start = web.number(data, "start_value", 25, 400, required=weight)
    target = web.number(data, "target_value", 25 if weight else 0, 400 if weight else 500, required=weight)
    if not weight and start is not None:
        raise web.ApiError("Початкова вага потрібна лише для схуднення")
    if weight and not 25 <= target < start:
        raise web.ApiError("Бажана вага має бути від 25 кг і меншою за початкову")
    return (kind, web.choice(data, "term", TERMS), title.strip(),
            target, start, deadline.isoformat())


@app.get("/goals")
@web.require_auth
def list_goals():
    return jsonify(db.query("SELECT * FROM goals WHERE user_id = %s ORDER BY deadline, id", (g.user_id,)))


@app.post("/goals")
@web.require_auth
def create_goal():
    goal = db.query(
        "INSERT INTO goals (user_id, type, term, title, target_value, start_value, deadline) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *", (g.user_id, *goal_fields()))[0]
    return jsonify(goal), 201


@app.put("/goals/<int:goal_id>")
@web.require_auth
def update_goal(goal_id):
    rows = db.query(
        "UPDATE goals SET type = %s, term = %s, title = %s, target_value = %s, start_value = %s, deadline = %s "
        "WHERE id = %s AND user_id = %s RETURNING *", (*goal_fields(), goal_id, g.user_id))
    if not rows:
        raise web.ApiError("Ціль не знайдено", 404)
    return jsonify(rows[0])


@app.delete("/goals/<int:goal_id>")
@web.require_auth
def delete_goal(goal_id):
    if not db.query("DELETE FROM goals WHERE id = %s AND user_id = %s RETURNING id", (goal_id, g.user_id)):
        raise web.ApiError("Ціль не знайдено", 404)
    return "", 204
