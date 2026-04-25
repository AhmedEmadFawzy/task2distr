# Secure Distributed System — Project Report

**Course:** Security of Distributed Systems  
**Assignment:** Task 2 — Implementation of a Secure Distributed System with Observability and Security Analysis

---

## 1. System Overview

We implemented a secure, observable, distributed system composed of six containerized services orchestrated with Docker Compose. Every component communicates over an internal Docker network (`backend`), and all external traffic is handled exclusively by Nginx over HTTPS.

---

## 2. Architecture

```
Client (HTTPS)
      │
      ▼
┌─────────────────────────────────────────┐
│  Nginx (Port 80/443)                    │
│  • TLS termination (self-signed cert)   │
│  • HTTP → HTTPS redirect                │
│  • Least-connections load balancing     │
│  • Rate limiting (10 req/s per IP)      │
└────────────┬────────────────────────────┘
             │ upstream: api_cluster
    ┌────────┼────────┐
    ▼        ▼        ▼
  api1     api2     api3
  (Flask)  (Flask)  (Flask)
    │        │        │
    └────────┼────────┘
             │ publish task
             ▼
        ┌─────────┐
        │RabbitMQ │   (queue: "tasks", durable)
        └────┬────┘
             │ consume
             ▼
          ┌────────┐
          │ Worker │
          └───┬────┘
              │ INSERT
              ▼
         ┌────────┐
         │ MySQL  │  (audit_logs + request_states)
         └────────┘
```

---

## 3. Component Details

### 3.1 Nginx (Gateway)

| Feature | Configuration |
|---------|--------------|
| HTTPS | TLSv1.2 / TLSv1.3, self-signed certificate generated at container startup |
| HTTP redirect | `return 301 https://$host$request_uri` |
| Load balancing | `least_conn` strategy across api1, api2, api3 |
| Rate limiting | `limit_req_zone` — 10 req/s per IP, burst of 20 |
| Rate limit response | HTTP 429 Too Many Requests |

### 3.2 API Service (×3 instances)

Built with **Flask + Flask-JWT-Extended + Gunicorn**.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/login` | POST | None | Returns a JWT access token |
| `/task` | POST | JWT | Submits a task for processing |
| `/health` | GET | None | Liveness check |
| `/states/<id>` | GET | JWT | Returns all state transitions for a request |

**Request lifecycle (API side):**
1. Nginx forwards request → API instance
2. JWT token validated via `@jwt_required()`
3. UUID generated for `request_id`
4. State `RECEIVED` logged to DB
5. State `AUTHENTICATED` logged to DB
6. Task published to RabbitMQ queue `tasks`
7. State `QUEUED` logged to DB
8. Response `202 Accepted` returned with `request_id` and `handled_by`

### 3.3 RabbitMQ

- Queue name: `tasks` (durable — survives broker restart)
- Management UI accessible at `http://localhost:15672` (guest/guest)
- Messages are published with `delivery_mode=2` (persistent)

### 3.4 Worker Service

- Connects to RabbitMQ, declares the same `tasks` queue
- `prefetch_count=1` — processes one message at a time (fair dispatch)
- **Service identity validation**: only messages from `api1`, `api2`, `api3` are accepted
- On success: logs `CONSUMED` → `PROCESSED`
- On failure: logs `CONSUMED` → `FAILED` with error details

### 3.5 Database (MySQL 8.0)

Two tables:

**`request_states`** — tracks state machine per request

| Column | Type | Description |
|--------|------|-------------|
| id | INT AUTO_INCREMENT | PK |
| request_id | VARCHAR(36) | UUID |
| state | ENUM | RECEIVED / AUTHENTICATED / QUEUED / CONSUMED / PROCESSED / FAILED |
| service_name | VARCHAR(50) | Which service logged this |
| timestamp | DATETIME | Auto-set |
| notes | TEXT | Extra context |

**`audit_logs`** — full event trail

| Column | Type | Description |
|--------|------|-------------|
| id | INT AUTO_INCREMENT | PK |
| timestamp | DATETIME | Auto-set |
| service_name | VARCHAR(50) | Service reporting the event |
| request_id | VARCHAR(36) | UUID (nullable for system events) |
| action | VARCHAR(100) | e.g. `jwt_validated`, `task_processed` |
| status | ENUM | `success` / `failure` |
| source | VARCHAR(50) | `client` or service name |
| details | JSON | Arbitrary metadata |

---

## 4. Security Mechanisms

### 4.1 JWT Authentication

- Every call to `/task` requires a valid `Authorization: Bearer <token>` header
- Tokens are signed with a shared secret (`JWT_SECRET` env variable)
- Invalid or missing tokens → HTTP 401 Unauthorized

### 4.2 HTTPS / TLS

- Nginx terminates TLS using a self-signed X.509 certificate (RSA 2048, 365-day validity)
- Certificate generated automatically at container startup via OpenSSL
- All HTTP traffic is permanently redirected to HTTPS (HTTP 301)
- Protocols: TLSv1.2 and TLSv1.3 only

### 4.3 Rate Limiting

- Configured in Nginx: `limit_req_zone $binary_remote_addr zone=api_limit:10m rate=10r/s`
- Applied on the `/task` route with a burst allowance of 20
- Excessive requests receive HTTP 429

### 4.4 Service Identity Validation (Worker)

- The worker checks the `service_origin` field in every message
- Only messages from `{api1, api2, api3}` are processed
- Untrusted origins → task marked `FAILED`, message acknowledged and discarded

---

## 5. MITM Attack Simulation (Wireshark)

### 5.1 HTTP Mode (Vulnerable)

**Steps to reproduce:**
1. Comment out the HTTPS server block in `nginx/nginx.conf` and replace with a plain HTTP `proxy_pass`
2. `docker compose up --build`
3. Open Wireshark, capture on `lo` (loopback) or the Docker bridge interface
4. Filter: `http`
5. Send a request: `curl -X POST http://localhost/task -H "Authorization: Bearer <token>" -d '{"job":"test"}'`

**Observed in Wireshark (HTTP):**
- Full HTTP headers visible in plaintext
- `Authorization: Bearer eyJ...` token fully exposed
- Request body (`{"job":"test"}`) readable in the packet
- An attacker can copy the token and replay requests

### 5.2 HTTPS Mode (Protected)

**Steps to reproduce:**
1. Restore the HTTPS configuration in `nginx.conf`
2. `docker compose up --build`
3. Open Wireshark, capture the same interface
4. Filter: `tcp.port == 443`
5. Send: `curl -k -X POST https://localhost/task -H "Authorization: Bearer <token>" -d '{"job":"test"}'`

**Observed in Wireshark (HTTPS):**
- All packets show as `TLSv1.3 Application Data`
- Payload is fully encrypted — no readable content
- Headers, token, and body are all invisible to a network observer
- Only metadata (source IP, destination IP, packet size, timing) is visible

### 5.3 Conclusion

| Aspect | HTTP | HTTPS |
|--------|------|-------|
| JWT Token | ❌ Exposed in plaintext | ✅ Encrypted |
| Request body | ❌ Readable | ✅ Encrypted |
| Headers | ❌ Visible | ✅ Encrypted |
| Replay attack risk | ❌ High | ✅ None (TLS prevents) |

---

## 6. How to Run

### Prerequisites
- Docker Desktop (or Docker Engine + Docker Compose plugin)
- Python 3.x (for `test_client.py`)

### Start the system

```bash
git clone <your-repo-url>
cd secure-distributed-system
docker compose up --build
```

### Run tests

```bash
pip install requests urllib3
python test_client.py
```

### Access services

| Service | URL |
|---------|-----|
| API Gateway | https://localhost |
| RabbitMQ UI | http://localhost:15672 |

---

## 7. Request Flow — Step by Step

```
1.  Client          →  POST https://localhost/task  (with JWT)
2.  Nginx           →  Rate check → forwards to api1/api2/api3 (least conn)
3.  API (apiN)      →  Validates JWT → generates UUID request_id
4.  API (apiN)      →  DB: INSERT state=RECEIVED
5.  API (apiN)      →  DB: INSERT state=AUTHENTICATED
6.  API (apiN)      →  RabbitMQ: publish { request_id, service_origin, data }
7.  API (apiN)      →  DB: INSERT state=QUEUED
8.  API (apiN)      →  Client: 202 { request_id, handled_by }
9.  Worker          →  RabbitMQ: consume message
10. Worker          →  DB: INSERT state=CONSUMED
11. Worker          →  Validates service_origin ∈ {api1,api2,api3}
12. Worker          →  Processes task
13. Worker          →  DB: INSERT state=PROCESSED (or FAILED)
```

---

## 8. Design Decisions

| Decision | Rationale |
|----------|-----------|
| Flask + Gunicorn | Lightweight, easy to containerize, multiple worker processes per instance |
| MySQL over MongoDB | Relational model fits structured audit logs; ENUM types enforce valid states |
| `least_conn` in Nginx | More balanced than round-robin when tasks have variable processing time |
| Durable RabbitMQ queue | Messages survive broker restarts — no data loss |
| `prefetch_count=1` in Worker | Ensures fair distribution if multiple workers are added later |
| Self-signed TLS | Sufficient for a local demo; in production, use Let's Encrypt |
| JWT secret via env var | Allows secret rotation without code changes |

---

## 9. GitHub Repository Structure

```
secure-distributed-system/
├── docker-compose.yml
├── test_client.py
├── README.md  (this report)
├── database/
│   └── schema.sql
├── nginx/
│   ├── Dockerfile
│   ├── docker-entrypoint.sh
│   └── nginx.conf
├── api/
│   ├── Dockerfile
│   ├── app.py
│   ├── requirements.txt
│   └── wait-for-it.sh
└── worker/
    ├── Dockerfile
    ├── worker.py
    ├── requirements.txt
    └── wait-for-it.sh
```

---

*Report prepared by the project team. All team members participated in implementation, testing, and documentation.*
