/*
 * ===================================================================
 *  Smart Border Security System - ESP32-CAM QR SCANNER (step 4)
 *  Board : AI-Thinker ESP32-CAM (OV2640 / OV3660)
 * ===================================================================
 *  Continuously decodes QR codes and sends the text to the laptop:
 *     POST /api/device/qr   {"data": "BSS:123455:AB12CD34"}
 *  The server only accepts it while the checkpoint is at step 4 (WAITING_QR),
 *  so scans at other times are ignored safely.
 *  Result (granted / denied) is shown on the main controller's LCD.
 *
 *  On-board red LED (GPIO33, active LOW):
 *     slow blink = no Wi-Fi,  solid = ready,  quick flicker = QR sent
 *
 *  Libraries: ESP32QRCodeReader (alvarowolfx), ArduinoJson v7
 *  Board settings: "AI Thinker ESP32-CAM", PSRAM enabled,
 *                  Partition "Huge APP (3MB No OTA/1MB SPIFFS)"
 * ===================================================================
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiUdp.h>
#include <SHA2Builder.h>
#include <HMACBuilder.h>
#include <ArduinoJson.h>
#include <ESP32QRCodeReader.h>

// ===================== SETTINGS - EDIT THESE =====================
const char* WIFI_SSID  = "YOUR_WIFI_NAME";
const char* WIFI_PASS  = "YOUR_WIFI_PASSWORD";
const char* SERVER_URL = "";   // leave "" = find the laptop automatically (recommended)
                               // or a fixed address like "http://192.168.1.20:5000"
                               // or a fixed address like "http://192.168.1.20:5000"
const char* DEVICE_KEY = "BSS-DEVICE-2026";           // must equal DEVICE_KEY in config.py
const uint16_t DISCOVERY_PORT = 5005;                 // must equal DISCOVERY_PORT in config.py

#define LED_STATUS 33      // on-board red LED, active LOW
#define LED_FLASH   4      // big white flash LED - kept OFF

const uint32_t SAME_QR_COOLDOWN_MS = 4000;   // ignore the same code for 4 s
const uint32_t HEARTBEAT_MS        = 10000;

ESP32QRCodeReader reader(CAMERA_MODEL_AI_THINKER);
String   lastData = "";
uint32_t lastSentAt = 0, lastBeat = 0, lastWifiTry = 0;

void statusLed(bool on) { digitalWrite(LED_STATUS, on ? LOW : HIGH); }

// ===================== FIND THE LAPTOP AUTOMATICALLY =====================
// No laptop IP is needed in this file. The board broadcasts "BSS?<random>" on the Wi-Fi
// (UDP DISCOVERY_PORT); the laptop running app.py answers "BSS!<port>!<signature>".
// The signature (DEVICE_KEY + laptop IP) is checked, so only the real server is accepted.
// If the laptop's IP changes later, the board notices failed requests and searches again.
String   serverBase = "";      // e.g. "http://192.168.1.20:5000" once found
uint8_t  httpFails = 0;
uint32_t lastDiscover = 0;

// HMAC-SHA256 with the ESP32 core's Hash library; returns the first 32 hex characters.
String hmacHex32(const String& msg) {
  SHA256Builder sha;
  HMACBuilder hmac(&sha);
  hmac.setKey(DEVICE_KEY);
  hmac.begin();
  hmac.add(msg);
  hmac.calculate();
  String h = hmac.toString();
  h.toLowerCase();
  return h.substring(0, 32);
}

bool findServer() {
  if (strlen(SERVER_URL)) { serverBase = SERVER_URL; return true; }   // fixed address given
  if (WiFi.status() != WL_CONNECTED) return false;
  if (lastDiscover && millis() - lastDiscover < 4000) return serverBase.length() > 0;
  lastDiscover = millis();
  WiFiUDP udp;
  if (!udp.begin(DISCOVERY_PORT + 1)) return false;
  char nonce[17];
  snprintf(nonce, sizeof(nonce), "%08lx%08lx", (unsigned long)esp_random(), (unsigned long)esp_random());
  for (int attempt = 0; attempt < 3; attempt++) {
    udp.beginPacket(WiFi.broadcastIP(), DISCOVERY_PORT);
    udp.print(String("BSS?") + nonce);
    udp.endPacket();
    uint32_t t = millis();
    while (millis() - t < 600) {
      int n = udp.parsePacket();
      if (n > 0) {
        char buf[64] = {0};
        udp.read(buf, sizeof(buf) - 1);
        String r = String(buf);                       // BSS!<port>!<sig>
        int a = r.indexOf('!'), b = r.lastIndexOf('!');
        if (r.startsWith("BSS!") && b > a) {
          String port = r.substring(a + 1, b), sig = r.substring(b + 1);
          // the laptop signs its own IP too: a reply copied and re-sent by another device fails
          String msg = "BSS-DISCOVERY:" + String(nonce) + ":" + udp.remoteIP().toString() + ":" + port;
          if (sig == hmacHex32(msg)) {
            serverBase = "http://" + udp.remoteIP().toString() + ":" + port;
            Serial.println("[NET] laptop found: " + serverBase);
            udp.stop();
            httpFails = 0;
            return true;
          }
          Serial.println("[NET] answer with wrong signature ignored (DEVICE_KEY differs?)");
        }
      }
      delay(10);
    }
  }
  udp.stop();
  Serial.println("[NET] laptop not found - is app.py / START.bat running on the same Wi-Fi?");
  return false;
}

// call after every request: after 3 failures in a row, search for the laptop again
void noteHttpResult(bool reached) {
  if (reached) { httpFails = 0; return; }
  if (++httpFails >= 3 && !strlen(SERVER_URL)) { serverBase = ""; httpFails = 0; lastDiscover = 0; }
}

int httpRequest(const String& path, const String& body, String& out) {
  if (WiFi.status() != WL_CONNECTED) return -1;
  if (!serverBase.length() && !findServer()) { out = "laptop not found"; return -1; }
  HTTPClient http;
  http.setConnectTimeout(1500);
  http.setTimeout(3000);
  if (!http.begin(serverBase + path)) return -1;
  http.addHeader("X-Device-Key", DEVICE_KEY);
  int code;
  if (body.length()) {
    http.addHeader("Content-Type", "application/json");
    code = http.POST(body);
  } else {
    code = http.GET();
  }
  out = code > 0 ? http.getString() : http.errorToString(code);
  http.end();
  noteHttpResult(code > 0);
  return code;
}

void sendQr(const String& data) {
  JsonDocument doc;
  doc["data"] = data;
  String body, resp;
  serializeJson(doc, body);
  for (int i = 0; i < 6; i++) { statusLed(i % 2); delay(40); }   // flicker = sending
  int code = httpRequest("/api/device/qr", body, resp);
  Serial.printf("[QR] sent -> HTTP %d  %s\n", code, resp.c_str());
  if (code == 403) Serial.println("[QR] DEVICE_KEY does not match config.py");
  if (code == 409) Serial.println("[QR] ignored: checkpoint is not at the QR step");
  statusLed(true);
}

void heartbeat() {
  String resp;
  int code = httpRequest("/api/device/heartbeat?dev=cam&rssi=" + String(WiFi.RSSI()), "", resp);
  if (code != 200) Serial.printf("[NET] heartbeat failed: %d %s\n", code, resp.c_str());
}

void connectWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("[WIFI] connecting");
  uint32_t t = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t < 15000) {
    statusLed((millis() / 500) % 2);
    Serial.print(".");
    delay(250);
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED)
    Serial.println("[WIFI] connected, IP " + WiFi.localIP().toString());
  else
    Serial.println("[WIFI] failed - will retry in loop");
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n=== Border Security - ESP32-CAM QR Scanner ===");
  pinMode(LED_STATUS, OUTPUT);
  pinMode(LED_FLASH, OUTPUT);
  digitalWrite(LED_FLASH, LOW);
  statusLed(false);

  if (!psramFound()) {
    Serial.println("ERROR: PSRAM not found. Select 'AI Thinker ESP32-CAM' and enable PSRAM.");
    while (true) { statusLed(true); delay(100); statusLed(false); delay(100); }
  }

  connectWifi();

  if (reader.setup() != SETUP_OK) {
    Serial.println("ERROR: camera setup failed - check ribbon cable and 5V 2A supply.");
    while (true) { statusLed(true); delay(100); statusLed(false); delay(100); }
  }

  // Camera tuning (tested settings for clear QR decoding)
  sensor_t* s = esp_camera_sensor_get();
  if (s) {
    s->set_framesize(s, FRAMESIZE_QVGA);   // 320x240 - best speed for QR
    s->set_quality(s, 8);
    s->set_brightness(s, 2);
    s->set_contrast(s, 2);
    s->set_saturation(s, -2);
    s->set_sharpness(s, 2);
    s->set_denoise(s, 1);
    s->set_gainceiling(s, GAINCEILING_8X);
    s->set_whitebal(s, 1);
    s->set_awb_gain(s, 1);
    s->set_wb_mode(s, 0);
    s->set_vflip(s, 1);
    s->set_hmirror(s, s->id.PID == OV3660_PID ? 0 : 1);   // OV3660: 0, OV2640: 1
    Serial.printf("[CAM] sensor PID 0x%02X\n", s->id.PID);
  }

  reader.beginOnCore(1);
  statusLed(true);
  Serial.println("Ready. Hold the QR pass 10-20 cm from the camera.");
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    statusLed((millis() / 500) % 2);
    if (millis() - lastWifiTry > 5000) {
      lastWifiTry = millis();
      Serial.println("[WIFI] reconnecting...");
      WiFi.reconnect();
    }
  }

  struct QRCodeData qr;
  if (reader.receiveQrCode(&qr, 100)) {
    if (qr.valid) {
      String data = String((const char*)qr.payload);
      data.trim();
      bool repeat = (data == lastData) && (millis() - lastSentAt < SAME_QR_COOLDOWN_MS);
      if (!repeat && data.length()) {
        Serial.println("[QR] decoded: " + data);
        lastData = data;
        lastSentAt = millis();
        sendQr(data);
      }
    } else {
      Serial.println("[QR] seen but not decoded - hold steady / improve light");
    }
  }

  if (millis() - lastBeat > HEARTBEAT_MS && WiFi.status() == WL_CONNECTED) {
    lastBeat = millis();
    heartbeat();
  }
  delay(20);
}
