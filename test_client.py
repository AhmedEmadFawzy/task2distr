#!/usr/bin/env python3
"""
test_client.py
--------------
Automated test script for the Secure Distributed System.

Tests:
  1. Normal request (should succeed)
  2. Unauthorized request — no token (should fail 401)
  3. Rate limiting — flood requests (should get 429)
  4. Load balancing — multiple requests, check distribution
  5. State tracking — verify states stored in DB
"""

import sys
import time
import requests
import json
from collections import Counter

# ── Config ───────────────────────────────────────────────────────
BASE_URL = "https://localhost"          # change to http:// for HTTP mode
VERIFY_SSL = False                      # self-signed cert → skip verification

# Suppress SSL warnings
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

SEP = "=" * 60


def get_token():
    resp = requests.post(
        f"{BASE_URL}/login",
        json={"username": "admin", "password": "password"},
        verify=VERIFY_SSL,
    )
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    return resp.json()["access_token"]


def headers(token):
    return {"Authorization": f"Bearer {token}"}


# ── Test 1: Normal request ───────────────────────────────────────
def test_normal_request(token):
    print(f"\n{SEP}")
    print("TEST 1 — Normal Request")
    print(SEP)
    resp = requests.post(
        f"{BASE_URL}/task",
        json={"job": "send_email", "recipient": "user@example.com"},
        headers=headers(token),
        verify=VERIFY_SSL,
    )
    print(f"Status : {resp.status_code}")
    data = resp.json()
    print(f"Response: {json.dumps(data, indent=2)}")
    assert resp.status_code == 202, "Expected 202 Accepted"
    print("✅ PASSED")
    return data.get("request_id")


# ── Test 2: Unauthorized request ─────────────────────────────────
def test_unauthorized():
    print(f"\n{SEP}")
    print("TEST 2 — Unauthorized Request (no token)")
    print(SEP)
    resp = requests.post(
        f"{BASE_URL}/task",
        json={"job": "hack"},
        verify=VERIFY_SSL,
    )
    print(f"Status : {resp.status_code}")
    print(f"Response: {resp.text[:200]}")
    assert resp.status_code == 401, "Expected 401 Unauthorized"
    print("✅ PASSED")


# ── Test 3: Rate limiting ─────────────────────────────────────────
def test_rate_limiting(token):
    print(f"\n{SEP}")
    print("TEST 3 — Rate Limiting (sending 30 rapid requests)")
    print(SEP)
    statuses = []
    for i in range(30):
        resp = requests.post(
            f"{BASE_URL}/task",
            json={"job": f"flood_{i}"},
            headers=headers(token),
            verify=VERIFY_SSL,
        )
        statuses.append(resp.status_code)

    counts = Counter(statuses)
    print(f"Status distribution: {dict(counts)}")
    assert 429 in counts, "Expected at least one 429 Too Many Requests"
    print("✅ PASSED — Rate limiting is working")


# ── Test 4: Load balancing ────────────────────────────────────────
def test_load_balancing(token):
    print(f"\n{SEP}")
    print("TEST 4 — Load Balancing (sending 15 requests)")
    print(SEP)
    handlers = []
    for i in range(15):
        resp = requests.post(
            f"{BASE_URL}/task",
            json={"job": f"task_{i}"},
            headers=headers(token),
            verify=VERIFY_SSL,
        )
        if resp.status_code == 202:
            handled_by = resp.json().get("handled_by", "unknown")
            handlers.append(handled_by)

    dist = Counter(handlers)
    print(f"Request distribution across APIs: {dict(dist)}")
    if len(dist) > 1:
        print("✅ PASSED — Requests distributed across multiple instances")
    else:
        print("⚠️  All requests hit a single instance (check Nginx config)")


# ── Test 5: State tracking ────────────────────────────────────────
def test_state_tracking(token, request_id):
    print(f"\n{SEP}")
    print(f"TEST 5 — State Tracking for request_id: {request_id}")
    print(SEP)
    time.sleep(1)   # Give worker time to process
    resp = requests.get(
        f"{BASE_URL}/states/{request_id}",
        headers=headers(token),
        verify=VERIFY_SSL,
    )
    print(f"Status : {resp.status_code}")
    data = resp.json()
    states = [s["state"] for s in data.get("states", [])]
    print(f"States recorded: {states}")

    expected = ["RECEIVED", "AUTHENTICATED", "QUEUED"]
    for s in expected:
        if s in states:
            print(f"  ✅ {s}")
        else:
            print(f"  ❌ {s} — MISSING")


# ── Main ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"\n{'#'*60}")
    print("  Secure Distributed System — Test Suite")
    print(f"  Target: {BASE_URL}")
    print(f"{'#'*60}")

    try:
        print("\nObtaining JWT token...")
        token = get_token()
        print(f"Token: {token[:40]}...")

        request_id = test_normal_request(token)
        test_unauthorized()
        test_rate_limiting(token)
        test_load_balancing(token)
        if request_id:
            test_state_tracking(token, request_id)

        print(f"\n{'#'*60}")
        print("  All tests completed!")
        print(f"{'#'*60}\n")

    except requests.exceptions.ConnectionError:
        print("\n❌ Cannot connect to server. Is the system running?")
        print(f"   Run: docker compose up --build")
        sys.exit(1)
    except AssertionError as e:
        print(f"\n❌ Test failed: {e}")
        sys.exit(1)
