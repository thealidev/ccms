#!/usr/bin/env python3
"""
CCMS Feeder Blackout Monitor
============================

Polls the PITC CCMS portal (https://ccms.pitc.com.pk/FeederDetails) for feeder
outage status using a 14-digit reference number or 6-digit feeder code.

Discovers CSRF token, POSTs to /FeederDetails/info for feeder details, and
GETs /FeederDetails/schedule?reference=XXX for 24-hour schedule data.

Detects:
  - Real-time blackout (current hour status OFF)
  - Early warning (2 hours before scheduled outage)

Alerts via console, webhook, and/or Telegram.

Usage
-----
    python ccms_feeder_monitor.py --reference <REF> --interval 300
    python ccms_feeder_monitor.py --feeder <FEEDER_CODE> --interval 60 --webhook <URL>
    python ccms_feeder_monitor.py --reference <REF> --telegram-token <TOKEN> --telegram-chat <CHAT_ID>
"""

import argparse
import json
import re
import signal
import sys
import time
from datetime import datetime, timedelta

import requests

BASE_URL = "https://ccms.pitc.com.pk"

# CSRF token handling: auto-refresh on each request

class CCMSMonitor:
    def __init__(self, reference=None, feeder=None, interval=300,
                 webhook=None, telegram_token=None, telegram_chat=None):
        self.reference = reference
        self.feeder = feeder
        self.interval = interval
        self.webhook = webhook
        self.telegram_token = telegram_token
        self.telegram_chat = telegram_chat
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/120.0 Safari/537.36",
        })
        self.csrf_token = None
        self._running = True

        signal.signal(signal.SIGINT, self._stop)
        signal.signal(signal.SIGTERM, self._stop)

    def _stop(self, signum, frame):
        self._running = False

    def _refresh_csrf(self):
        r = self.session.get(f"{BASE_URL}/FeederDetails", timeout=30)
        r.raise_for_status()
        m = re.search(r'name="csrf-token"\s+content="([^"]+)"', r.text)
        if m:
            self.csrf_token = m.group(1)
        else:
            m2 = re.search(r'name="_token"\s+value="([^"]+)"', r.text)
            if m2:
                self.csrf_token = m2.group(1)

    def get_feeder_info(self):
        """POST to /FeederDetails/info to fetch feeder details HTML."""
        if not self.csrf_token:
            self._refresh_csrf()
        data = {}
        if self.reference:
            data["reference"] = self.reference
        elif self.feeder:
            data["identity"] = self.feeder
        r = self.session.post(
            f"{BASE_URL}/FeederDetails/info",
            data={"_token": self.csrf_token, **data},
            timeout=60,
        )
        r.raise_for_status()
        try:
            resp = r.json()
        except ValueError:
            return {"html": r.text}
        return resp if isinstance(resp, dict) else {"html": str(resp)}

    def get_schedule(self):
        """GET /FeederDetails/schedule?reference=XXX -> 24h schedule JSON."""
        ref = self.reference or self.feeder
        if not ref:
            raise ValueError("No reference/feeder configured")
        r = self.session.get(
            f"{BASE_URL}/FeederDetails/schedule",
            params={"reference": ref},
            timeout=30,
        )
        r.raise_for_status()
        try:
            return r.json()
        except ValueError:
            return {}

    def check(self):
        """Run one check cycle. Returns (status_dict, alert_or_None)."""
        info = self.get_feeder_info()
        schedule = self.get_schedule()

        status = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "feeder": info.get("feeder") or info.get("feeder_name") or "Unknown",
            "grid": info.get("grid") or "Unknown",
            "consumer_name": info.get("consumer_name") or "Unknown",
            "ref_no": self.reference or self.feeder,
            "feeder_status": info.get("feeder_status") or "UNKNOWN",
            "current_hour_status": "UNKNOWN",
            "is_blackout_now": False,
            "is_blackout_soon": False,
            "soon_hour": None,
            "soon_status": None,
            "planned_off": info.get("planned_off") or "0",
            "actual_off": info.get("actual_off"),
            "schedule": schedule,
        }

        # Extract current hour status from schedule (list of 24 hourly 0/1)
        sched = schedule
        now_hour = datetime.now().hour
        hourly = sched.get("today_schedule") or sched.get("today_actual") or []
        if isinstance(hourly, list) and len(hourly) > now_hour:
            status["current_hour_status"] = "OFF" if hourly[now_hour] == 0 else "ON"
            status["is_blackout_now"] = hourly[now_hour] == 0
        else:
            # Fall back to feeder_status field
            status["current_hour_status"] = status["feeder_status"]
            status["is_blackout_now"] = status["feeder_status"] == "OFF"

        # Early warning: check next 2 hours
        for ahead in (1, 2):
            idx = (now_hour + ahead) % 24
            if isinstance(hourly, list) and len(hourly) > idx and hourly[idx] == 0:
                status["is_blackout_soon"] = True
                status["soon_hour"] = idx
                status["soon_status"] = "OFF"
                break

        alert = self._build_alert(status)
        return status, alert

    def _build_alert(self, status):
        """Build an alert message if a blackout is now or soon."""
        if status["is_blackout_now"]:
            return (f"BLACKOUT ALERT: Feeder {status['feeder']} "
                    f"is currently OFF (blackout)! Grid: {status['grid']}")
        if status["is_blackout_soon"]:
            return (f"EARLY WARNING: Feeder {status['feeder']} "
                    f"scheduled OFF at hour {status['soon_hour']} "
                    f"(in ~{status['soon_hour']}h). Grid: {status['grid']}")
        return None

    def send_alert(self, alert):
        if not alert:
            return
        print(f"\n[ALERT] {alert}")
        if self.webhook:
            try:
                requests.post(self.webhook, json={"text": alert}, timeout=10)
            except Exception as e:
                print(f"Webhook error: {e}")
        if self.telegram_token and self.telegram_chat:
            try:
                url = (f"https://api.telegram.org/bot{self.telegram_token}/sendMessage")
                requests.post(url, json={
                    "chat_id": self.telegram_chat,
                    "text": alert,
                }, timeout=10)
            except Exception as e:
                print(f"Telegram error: {e}")

    def run_forever(self):
        print(f"CCMS Feeder Monitor started (ref={self.reference or self.feeder})")
        print(f"Interval: {self.interval}s | Ctrl+C to stop\n")
        while self._running:
            try:
                status, alert = self.check()
                ts = status["timestamp"]
                feeder = status["feeder"]
                cur = status["current_hour_status"]
                now = "OFFLINE" if status["is_blackout_now"] else "online"
                soon = ""
                if status["is_blackout_soon"]:
                    soon = f" | EARLY WARNING: OFF at h{status['soon_hour']}"
                print(f"[{ts}] {feeder}: {cur} ({now}){soon}")
                self.send_alert(alert)
            except Exception as e:
                print(f"Check error: {e}")
            if self._running:
                time.sleep(self.interval)
        print("\nMonitor stopped.")


def main():
    parser = argparse.ArgumentParser(description="CCMS Feeder Blackout Monitor")
    parser.add_argument("--reference", help="14-digit reference number from your electricity bill")
    parser.add_argument("--feeder", help="6-digit feeder code from CCMS portal")
    parser.add_argument("--interval", type=int, default=300,
                        help="Poll interval in seconds (default: 300)")
    parser.add_argument("--webhook", help="Webhook URL for alerts")
    parser.add_argument("--telegram-token", help="Telegram bot token")
    parser.add_argument("--telegram-chat", help="Telegram chat ID")
    parser.add_argument("--once", action="store_true",
                        help="Run a single check and exit")
    args = parser.parse_args()

    if not args.reference and not args.feeder:
        parser.error("Provide --reference or --feeder")

    monitor = CCMSMonitor(
        reference=args.reference,
        feeder=args.feeder,
        interval=args.interval,
        webhook=args.webhook,
        telegram_token=args.telegram_token,
        telegram_chat=args.telegram_chat,
    )

    if args.once:
        status, alert = monitor.check()
        print(json.dumps(status, indent=2))
        if alert:
            print(f"\nALERT: {alert}")
            monitor.send_alert(alert)
    else:
        monitor.run_forever()


if __name__ == "__main__":
    main()