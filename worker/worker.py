"""
Worker Service
--------------
- Consumes messages from RabbitMQ 'tasks' queue
- Validates service identity
- Logs states: CONSUMED → PROCESSED (or FAILED)
- Writes all events to audit_logs + request_states
"""

import os
import json
import time
import logging

import pika
import mysql.connector

SERVICE_NAME = "worker"

logging.basicConfig(
    level=logging.INFO,
    format=f"[%(asctime)s] [{SERVICE_NAME}] %(levelname)s - %(message)s",
)
log = logging.getLogger(__name__)

ALLOWED_ORIGINS = {"api1", "api2", "api3"}


# ── Database helpers ─────────────────────────────────────────────
def get_db():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "db"),
        port=int(os.environ.get("DB_PORT", 3306)),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", "rootpass"),
        database=os.environ.get("DB_NAME", "audit_db"),
    )


def log_state(request_id: str, state: str, notes: str = ""):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO request_states (request_id, state, service_name, notes) "
            "VALUES (%s, %s, %s, %s)",
            (request_id, state, SERVICE_NAME, notes),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        log.error(f"DB state log error: {e}")


def log_audit(request_id, action, status, source, details=None):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO audit_logs "
            "(service_name, request_id, action, status, source, details) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (SERVICE_NAME, request_id, action, status, source,
             json.dumps(details) if details else None),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        log.error(f"DB audit log error: {e}")


# ── Task processing ──────────────────────────────────────────────
def process_task(payload: dict) -> bool:
    """Simulate task processing. Returns True on success."""
    log.info(f"Processing task data: {payload.get('data')}")
    time.sleep(0.1)   # Simulate work
    return True


# ── RabbitMQ callback ────────────────────────────────────────────
def on_message(ch, method, properties, body):
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as e:
        log.error(f"Invalid JSON message: {e}")
        ch.basic_ack(delivery_tag=method.delivery_tag)
        return

    request_id = payload.get("request_id", "unknown")
    origin = payload.get("service_origin", "")

    log.info(f"Message received — request_id={request_id}, origin={origin}")

    # ── CONSUMED ──────────────────────────────────────────────────
    log_state(request_id, "CONSUMED", f"from queue, origin={origin}")
    log_audit(request_id, "message_consumed", "success", origin, payload)

    # ── Identity validation ───────────────────────────────────────
    if origin not in ALLOWED_ORIGINS:
        log.warning(f"Untrusted origin '{origin}' for request {request_id}")
        log_state(request_id, "FAILED", f"untrusted origin: {origin}")
        log_audit(request_id, "identity_validation", "failure", origin,
                  {"reason": "untrusted origin"})
        ch.basic_ack(delivery_tag=method.delivery_tag)
        return

    log_audit(request_id, "identity_validated", "success", origin,
              {"origin": origin})

    # ── Process ───────────────────────────────────────────────────
    try:
        success = process_task(payload)
        if success:
            log_state(request_id, "PROCESSED", "task completed successfully")
            log_audit(request_id, "task_processed", "success", SERVICE_NAME,
                      {"result": "ok"})
            log.info(f"Request {request_id} PROCESSED successfully")
        else:
            raise RuntimeError("Processing returned False")
    except Exception as e:
        log.error(f"Processing failed for {request_id}: {e}")
        log_state(request_id, "FAILED", str(e))
        log_audit(request_id, "task_processing_failed", "failure", SERVICE_NAME,
                  {"error": str(e)})

    ch.basic_ack(delivery_tag=method.delivery_tag)


# ── Main loop ────────────────────────────────────────────────────
def main():
    params = pika.ConnectionParameters(
        host=os.environ.get("RABBITMQ_HOST", "rabbitmq"),
        port=int(os.environ.get("RABBITMQ_PORT", 5672)),
        credentials=pika.PlainCredentials(
            os.environ.get("RABBITMQ_USER", "guest"),
            os.environ.get("RABBITMQ_PASS", "guest"),
        ),
        heartbeat=60,
        blocked_connection_timeout=300,
    )

    log.info("Connecting to RabbitMQ...")
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    channel.queue_declare(queue="tasks", durable=True)
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue="tasks", on_message_callback=on_message)

    log.info("Worker ready — waiting for messages. Press CTRL+C to exit.")
    channel.start_consuming()


if __name__ == "__main__":
    # Retry loop in case RabbitMQ isn't ready yet
    for attempt in range(10):
        try:
            main()
            break
        except pika.exceptions.AMQPConnectionError as e:
            log.warning(f"RabbitMQ not ready ({e}), retrying in 5s... ({attempt+1}/10)")
            time.sleep(5)
