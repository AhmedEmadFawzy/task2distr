"""
API Service
-----------
- Exposes POST /task
- Validates JWT tokens
- Generates UUID per request
- Logs states: RECEIVED → AUTHENTICATED → QUEUED
- Publishes tasks to RabbitMQ
"""

import os
import uuid
import json
import logging
import time

import pika
import mysql.connector
from flask import Flask, request, jsonify
from flask_jwt_extended import (
    JWTManager, jwt_required, get_jwt_identity, create_access_token
)

# ── App setup ────────────────────────────────────────────────────
app = Flask(__name__)
app.config["JWT_SECRET_KEY"] = os.environ.get("JWT_SECRET", "supersecretkey")
jwt = JWTManager(app)

SERVICE_NAME = os.environ.get("SERVICE_NAME", "api")

logging.basicConfig(level=logging.INFO,
                    format=f"[%(asctime)s] [{SERVICE_NAME}] %(levelname)s - %(message)s")
log = logging.getLogger(__name__)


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
    """Insert a row into request_states."""
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO request_states (request_id, state, service_name, notes) "
            "VALUES (%s, %s, %s, %s)",
            (request_id, state, SERVICE_NAME, notes)
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        log.error(f"DB state log error: {e}")


def log_audit(request_id, action, status, source, details=None):
    """Insert a row into audit_logs."""
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO audit_logs "
            "(service_name, request_id, action, status, source, details) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (SERVICE_NAME, request_id, action, status, source,
             json.dumps(details) if details else None)
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        log.error(f"DB audit log error: {e}")


# ── RabbitMQ helper ──────────────────────────────────────────────
def publish_to_queue(payload: dict):
    params = pika.ConnectionParameters(
        host=os.environ.get("RABBITMQ_HOST", "rabbitmq"),
        port=int(os.environ.get("RABBITMQ_PORT", 5672)),
        credentials=pika.PlainCredentials(
            os.environ.get("RABBITMQ_USER", "guest"),
            os.environ.get("RABBITMQ_PASS", "guest"),
        ),
        heartbeat=60,
    )
    conn = pika.BlockingConnection(params)
    ch = conn.channel()
    ch.queue_declare(queue="tasks", durable=True)
    ch.basic_publish(
        exchange="",
        routing_key="tasks",
        body=json.dumps(payload),
        properties=pika.BasicProperties(delivery_mode=2),  # persistent
    )
    conn.close()


# ── Routes ───────────────────────────────────────────────────────

@app.route("/login", methods=["POST"])
def login():
    """Issue a JWT token (demo endpoint)."""
    data = request.get_json(silent=True) or {}
    username = data.get("username", "")
    password = data.get("password", "")

    # Simple hardcoded check for demo purposes
    if username == "admin" and password == "password":
        token = create_access_token(identity=username)
        return jsonify(access_token=token), 200
    return jsonify(error="Invalid credentials"), 401


@app.route("/task", methods=["POST"])
@jwt_required()
def submit_task():
    identity = get_jwt_identity()
    request_id = str(uuid.uuid4())
    client_ip = request.headers.get("X-Real-IP", request.remote_addr)

    log.info(f"Request {request_id} received from {client_ip} by user '{identity}'")

    # ── RECEIVED ──────────────────────────────────────────────────
    log_state(request_id, "RECEIVED", f"from {client_ip}")
    log_audit(request_id, "request_received", "success", "client",
              {"ip": client_ip, "user": identity})

    # ── AUTHENTICATED ─────────────────────────────────────────────
    log_state(request_id, "AUTHENTICATED", f"user: {identity}")
    log_audit(request_id, "jwt_validated", "success", "client",
              {"user": identity})

    body = request.get_json(silent=True) or {}

    # ── Publish to RabbitMQ ───────────────────────────────────────
    payload = {
        "request_id": request_id,
        "service_origin": SERVICE_NAME,
        "user": identity,
        "data": body,
    }
    try:
        publish_to_queue(payload)
        log_state(request_id, "QUEUED", "published to RabbitMQ")
        log_audit(request_id, "task_queued", "success", SERVICE_NAME, payload)
        log.info(f"Request {request_id} queued successfully")
    except Exception as e:
        log.error(f"Queue publish failed: {e}")
        log_state(request_id, "FAILED", str(e))
        log_audit(request_id, "task_queue_failed", "failure", SERVICE_NAME,
                  {"error": str(e)})
        return jsonify(error="Failed to queue task"), 500

    return jsonify(
        request_id=request_id,
        status="QUEUED",
        handled_by=SERVICE_NAME,
        message="Task accepted and queued for processing",
    ), 202


@app.route("/health", methods=["GET"])
def health():
    return jsonify(service=SERVICE_NAME, status="ok"), 200


@app.route("/states/<request_id>", methods=["GET"])
@jwt_required()
def get_states(request_id):
    """Return all state transitions for a given request_id."""
    try:
        conn = get_db()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT * FROM request_states WHERE request_id=%s ORDER BY timestamp",
            (request_id,)
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        # datetime → string
        for r in rows:
            r["timestamp"] = str(r["timestamp"])
        return jsonify(request_id=request_id, states=rows), 200
    except Exception as e:
        return jsonify(error=str(e)), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
