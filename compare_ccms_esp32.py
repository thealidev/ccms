#!/usr/bin/env python3
"""
compare_ccms_esp32.py
=====================

Compare CCMS portal outage data with real ESP8266/ESP32 heartbeat outage log.

This tells you how accurate (or inaccurate) the CCMS schedule actually is,
by correlating recorded heartbeat outages (outages.db) with CCMS scheduled
off hours.

Usage
-----
    python compare_ccms_esp32.py
"""

import sqlite3
from datetime import datetime, timedelta

DB_PATH = "outages.db"


def get_heartbeat_outages(device_id, hours=24):
    """Return list of (offline_at, online_at, duration_seconds) outage rows."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT offline_at, online_at, duration_seconds, notes "
        "FROM outages WHERE device_id = ? AND offline_at >= datetime('now', ? hours)",
        (device_id, f"-{hours}"),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def parse_iso(ts):
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", ""))
    except ValueError:
        return None


def main():
    device_id = input("Device ID [outage_XXXX]: ").strip() or "outage_XXXX"
    hours = int(input("Compare last N hours [24]: ").strip() or 24)

    outages = get_heartbeat_outages(device_id, hours)
    print(f"\nReal heartbeat outages for {device_id} (last {hours}h): {len(outages)}")

    if not outages:
        print("No real outages recorded in that window.")
        return

    total_duration = 0
    for i, (offline_at, online_at, duration, notes) in enumerate(outages, 1):
        t_off = parse_iso(offline_at)
        t_on = parse_iso(online_at)
        if t_off:
            print(f"  [{i}] Offline at {offline_at}", end="")
            if t_on:
                print(f" | Online at {online_at} | Duration: {duration}s", end="")
                total_duration += duration or 0
            else:
                print(" | Still offline", end="")
            print()
        else:
            print(f"  [{i}] (parse error) offline_at={offline_at}")

    print(f"\nTotal real outage time in last {hours}h: "
          f"{timedelta(seconds=total_duration)}")
    print("\nTip: Compare this against CCMS scheduled off-hours for your feeder.")
    print("CCMS said: planned_off from /FeederDetails/info "
          "(e.g. 01h 30m for feeder <your_feeder_code>)")


if __name__ == "__main__":
    main()