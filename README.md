# CCMS Feeder Blackout Monitor

A complete CCMS (Customer Complaint Management System) feeder outage detection system that monitors Pakistani electricity utility feeders via the PITC CCMS portal and detects blackouts using ESP8266/ESP32 heartbeats.

## Overview

This project monitors CCMS feeder status from https://ccms.pitc.com.pk/FeederDetails using reference numbers. When a feeder goes OFF (blackout), it alerts via console, webhook, or Telegram.

## Features

- ✅ Polls CCMS portal every 5 minutes (configurable)
- ✅ Detects real-time blackout from 24-hour schedule data
- ✅ Early warning 2 hours before scheduled outages
- ✅ Auto-CSRF token handling
- ✅ Multiple alert channels: console, webhook, Telegram
- ✅ ESP8266 NodeMCU minimal heartbeat detector
- ✅ ESP32-C3 alternative with no voltage divider
- ✅ Flask receiver server for heartbeat endpoint
- ✅ Comparison script to verify CCMS accuracy

## Quick Start

### 1. Monitor your feeder (Python)

```bash
python ccms_feeder_monitor.py --reference <YOUR_14_DIGIT_REF> --interval 300
```

Set up your server and flash the ESP8266 (see below).

### 2. Set up the heartbeat receiver

```bash
python esp32_receiver.py
```

### 3. Flash the ESP8266

Flash `nodemcu_outage_detector.ino` to your NodeMCU, setting your WiFi credentials and server IP.

### 4. Compare results

After a few days:

```bash
python compare_ccms_esp32.py
```

## Files

| File | Purpose |
|------|---------|
| `ccms_feeder_monitor.py` | Main CCMS Feeder Blackout Monitor script |
| `nodemcu_outage_detector.ino` | Minimal ESP8266 NodeMCU heartbeat detector |
| `esp32_receiver.py` | Flask server — marks DOWN after 60s of missed heartbeats |
| `compare_ccms_esp32.py` | Compares real outage log vs CCMS data |
| `HARDWARE_GUIDE.md` | General hardware guide |
| `NODEMCU_HARDWARE_GUIDE.md` | ESP8266-specific wiring guide |
| `ESP32C3_HARDWARE_GUIDE.md` | ESP32-C3 wiring (no voltage divider) |
| `requirements.txt` | Python dependencies |

## How to Test

1. Get your 14-digit reference number from the CCMS portal (https://ccms.pitc.com.pk/FeederDetails)
2. Run the monitor with your reference: `python ccms_feeder_monitor.py --reference YOUR_REF --interval 300`
3. Flash the ESP8266 and set its WiFi + server URL
4. After heartbeats are flowing, run `python compare_ccms_esp32.py` to compare real outages vs CCMS schedule

## License

MIT