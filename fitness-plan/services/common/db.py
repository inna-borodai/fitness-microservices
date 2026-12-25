"""Підключення до власної БД сервісу."""
import os
import time

import psycopg
from psycopg.rows import dict_row


def connect():
    return psycopg.connect(
        host=os.environ["DB_HOST"], port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ["DB_NAME"], user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"], row_factory=dict_row,
    )


def query(sql, params=()):
    """Виконує запит у транзакції та повертає список рядків."""
    with connect() as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []


def init(schema, attempts=30):
    for attempt in range(attempts):
        try:
            with connect() as conn:
                for statement in filter(str.strip, schema.split(";")):
                    conn.execute(statement)
            return
        except psycopg.OperationalError:
            if attempt == attempts - 1:
                raise
            time.sleep(2)
