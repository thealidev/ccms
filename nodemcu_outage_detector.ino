/*
 * Minimal Heartbeat Outage Detector - ESP8266 NodeMCU
 * Plug USB into mains charger. No heartbeat = outage.
 *
 * Configuration (edit before flashing):
 *   WIFI_SSID / WIFI_PASS  - WiFi credentials
 *   SERVER_URL             - http://YOUR_SERVER:5000/heartbeat
 *   DEVICE_ID              - unique per device, e.g. outage_XXXX
 */

#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>

const char* WIFI_SSID = "YOUR_WIFI";
const char* WIFI_PASS = "YOUR_PASS";
const char* SERVER_URL = "http://YOUR_SERVER:5000/heartbeat";
const char* DEVICE_ID = "outage_XXXX";

const int LED_PIN = 2;
const unsigned long HEARTBEAT_INTERVAL = 30000;  // 30s

unsigned long lastHeartbeat = 0;

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, HIGH);  // LED on = power present
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) delay(500);
  sendHeartbeat();
}

void loop() {
  unsigned long now = millis();
  if (now - lastHeartbeat >= HEARTBEAT_INTERVAL) {
    sendHeartbeat();
    lastHeartbeat = now;
  }
  digitalWrite(LED_PIN, (now / 500) % 2);  // blink while running
  delay(100);
}

void sendHeartbeat() {
  if (WiFi.status() != WL_CONNECTED) return;
  WiFiClient client;
  HTTPClient http;
  http.begin(client, SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  String json = "{\"device_id\":\"" + String(DEVICE_ID) +
                 "\",\"uptime_ms\":\"" + String(millis()) +
                 "\",\"rssi\":\"" + String(WiFi.RSSI()) + "\"}";
  http.POST(json);
  http.end();
}
