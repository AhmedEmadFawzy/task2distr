# 🔐 Secure Distributed System

A complete secure distributed system demonstrating load balancing, HTTPS, JWT authentication, RabbitMQ message brokering, rate limiting, and full audit logging — all containerized with Docker.

## Quick Start

```bash
# 1. Clone the repo
git clone <your-repo-url>
cd secure-distributed-system

# 2. Start everything
docker compose up --build

# 3. Run tests (in another terminal)
pip install requests urllib3
python test_client.py
```

## Services

| Service | Description | Port |
|---------|-------------|------|
| Nginx | HTTPS gateway + load balancer | 80, 443 |
| api1/2/3 | Flask API instances | internal |
| RabbitMQ | Message broker | 5672, 15672 (UI) |
| Worker | Task processor | internal |
| MySQL | Audit database | internal |

## API Endpoints

```bash
# Get JWT token
curl -k -X POST https://localhost/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"password"}'

# Submit a task
curl -k -X POST https://localhost/task \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"job":"process_order","order_id":"123"}'

# Check request states
curl -k https://localhost/states/<request_id> \
  -H "Authorization: Bearer <token>"
```

## Architecture

See `REPORT.md` for full documentation and `database/schema.sql` for the DB schema.
