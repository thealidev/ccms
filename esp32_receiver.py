#!/usr/bin/env python3
"""
Flask receiver server for ESP8266/ESP32 heartbeat / outage detection.

Listens on POST /heartbeat. If a device has not sent a heartbeat for
60 seconds, it is marked OFFLINE and an outage event is recorded in
outages.db (SQLite).

Usage
-----
    python esp32_receiver.py

Endpoints:
    POST /heartbeat        {"device_id": "...", "uptime_ms": ..., "rssi": ...}
    GET  /status/<device>  current status of a device
    GET  /heartbeats       list recent heartbeat records

Database: outages.db (heartbeats table + outages table)
"""

import sqlite3
import time
from datetime import datetime
from flask import Flask, request, jsonify

app = Flask(__name__)

DB_PATH = "outages.db"
TIMEOUT_SECONDS = 60  # no heartbeat for this long => device OFFLINE

last_heartbeat = {}  # device_id -> time.time()


def init_db():
    """Create the SQLite database with required tables."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS heartbeats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id TEXT NOT NULL,
            uptime_ms INTEGER,
            rssi INTEGER,
            received_at TEXT NOT NULL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS outages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id TEXT NOT NULL,
            offline_at TEXT NOT NULL,
            online_at TEXT,
            duration_seconds INTEGER,
            notes TEXT
        )
    """)
    conn.commit()
    conn.close()


init_db()


def log_heartbeat(device_id, uptime_ms, rssi):
    now = datetime.utcnow().isoformat() + "Z"
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO heartbeats (device_id, uptime_ms, rssi, received_at) VALUES (?, ?, ?, ?)",
        (device_id, uptime_ms, rssi, now),
    )
    conn.commit()
    conn.close()


def close_outage(device_id):
    """Mark the device OFFLINE (called once). Records an outage event."""
    offline_at = datetime.utcnow().isoformat() + "Z"
    duration = int(time.time() - last_heartbeat[device_id]) if device_id in last_heartbeat else None
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO outages (device_id, offline_at, online_at, duration_seconds, notes) "
        "VALUES (?, ?, NULL, ?, 'no heartbeat for 60s')",
        (device_id, offline_at, duration),
    )
    conn.commit()
    conn.close()


@app.route("/heartbeat", methods=["POST"])
def heartbeat():
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id", "unknown")
    last_heartbeat[device_id] = time.time()
    log_heartbeat(device_id, data.get("uptime_ms"), data.get("rssi"))
    return jsonify({"status": "ok", "device_id": device_id})


def check_devices():
    """Background-ish check: find devices that missed the heartbeat timeout."""
    now = time.time()
    for device_id in list(last_heartbeat.keys()):
        if now - last_heartbeat[device_id] > TIMEOUT_SECONDS:
            close_outage(device_id)
            del last_heartbeat[device_id]


@app.route("/status/<device_id>", methods=["GET"])
def device_status(device_id):
    check_devices()
    last_ts = last_heartbeat.get(device_id)
    if last_ts and (time.time() - last_ts) < TIMEOUT_SECONDS:
        return jsonify({
            "device_id": device_id,
            "status": "ONLINE",
            "last_heartbeat_seconds_ago": int(time.time() - last_ts),
        })
    return jsonify({
        "device_id": device_id,
        "status": "OFFLINE",
        "last_heartbeat_seconds_ago": 9999,
    })


@app.route("/heartbeats", methods=["GET"])
def list_heartbeats():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT device_id, uptime_ms, rssi, received_at FROM heartbeats ORDER BY id DESC LIMIT 20")
    rows = c.fetchall()
    conn.close()
    return jsonify({"heartbeats": [dict(zip(["device_id", "uptime_ms", "rssi", "received_at"], r)) for r in rows]})


@app.route("/outages", methods=["GET"])
def list_outages():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT device_id, offline_at, online_at, duration_seconds, notes FROM outages ORDER BY id DESC LIMIT 20")
    rows = c.fetchall()
    conn.close()
    return jsonify({"outages": [dict(zip(["device_id", "offline_at", "online_at", "duration_seconds", "notes"], r)) for r in rows]})


if __name__ == "__main__":
    print("ESP32/ESP8266 Heartbeat Receiver Server")
    print("Listening on http://0.0.0.0:5000/heartbeat")
    print("POST JSON: {\"device_id\": \"outage_XXXX\", \"uptime_ms\": 1234, \"rssi\": -45}")
    print("Status: GET /status/<device_id>")
    app.run(host="0.0.0.0", port=5000, debug=False)
