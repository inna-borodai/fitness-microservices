"""Обмін подіями між сервісами через RabbitMQ (topic exchange)."""
import json
import logging
import os
import threading
import time

import pika

EXCHANGE = "fitness.events"
log = logging.getLogger("broker")


def _connect():
    credentials = pika.PlainCredentials(os.environ["RABBITMQ_USER"], os.environ["RABBITMQ_PASSWORD"])
    conn = pika.BlockingConnection(
        pika.ConnectionParameters(host=os.environ["RABBITMQ_HOST"], credentials=credentials,
                                  socket_timeout=3, blocked_connection_timeout=5))
    channel = conn.channel()
    channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
    return conn, channel


def publish(event, payload):
    conn, channel = _connect()
    try:
        # Оголошуємо черги і з боку відправника на випадок першого старту.
        for queue in ("analytics.events", "goals.events"):
            if queue == "analytics.events" or event == "user.logged_out":
                channel.queue_declare(queue=queue, durable=True)
                channel.queue_bind(queue=queue, exchange=EXCHANGE, routing_key=event)
        channel.confirm_delivery()
        channel.basic_publish(mandatory=True,
            exchange=EXCHANGE, routing_key=event, body=json.dumps(payload),
            properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"))
    finally:
        conn.close()


def consume(queue, handlers):
    """Запускає фоновий споживач. Повертає Event: встановлений, коли черга готова."""
    ready = threading.Event()

    def on_message(channel, method, _properties, body):
        try:
            handlers[method.routing_key](json.loads(body))
            channel.basic_ack(method.delivery_tag)
        except (ValueError, KeyError):
            log.exception("Некоректне повідомлення, відкинуто")
            channel.basic_nack(method.delivery_tag, requeue=False)

    def run():
        while True:
            try:
                _, channel = _connect()
                channel.queue_declare(queue=queue, durable=True)
                for event in handlers:
                    channel.queue_bind(queue=queue, exchange=EXCHANGE, routing_key=event)
                channel.basic_qos(prefetch_count=1)
                channel.basic_consume(queue=queue, on_message_callback=on_message)
                ready.set()
                channel.start_consuming()
            except Exception:
                ready.clear()
                log.exception("Втрачено з'єднання з брокером, повтор через 3 с")
                time.sleep(3)

    threading.Thread(target=run, daemon=True).start()
    return ready
