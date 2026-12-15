/*
 * ===================================================================
 *  Smart Border Security System - ESP32 MAIN CONTROLLER
 *  Board : ESP32 DevKit V1 (30-pin, ESP-WROOM-32)
 * ===================================================================
 *  Connected parts : R307S fingerprint, 4x4 keypad, 16x2 I2C LCD,
 *                    6 LEDs, active buzzer, SG90 servo (gate)
 *  The laptop (Flask app.py) is the "brain". This board:
 *    - polls the laptop ~3 times per second and mirrors the state on LCD/LEDs
 *    - sends the UID typed on the keypad
 *    - reads the fingerprint and sends the matched slot number
 *    - runs fingerprint ENROLLMENT when the website asks for it
 *    - opens the gate (servo) on ACCESS GRANTED
 *
 *  Keypad:  0-9 = type UID   * = backspace   C = clear   # = submit
 *           D   = cancel the current check
 *
 *  Libraries (Arduino IDE > Library Manager):
 *    - Adafruit Fingerprint Sensor Library  (Adafruit)
 *    - LiquidCrystal I2C                     (Frank de Brabander)
 *    - ESP32Servo                            (Kevin Harrington)
 *    - ArduinoJson  v7.x                     (Benoit Blanchon)
 *  No Keypad library needed - the keypad is scanned by this sketch.
 *
 *  Serial Monitor @115200, type "help" for debug commands.
 * ===================================================================
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <Adafruit_Fingerprint.h>
#include <ESP32Servo.h>

// ===================== 1. SETTINGS - EDIT THESE =====================
const char* WIFI_SSID  = "YOUR_WIFI_NAME";
const char* WIFI_PASS  = "YOUR_WIFI_PASSWORD";
const char* SERVER_URL = "http://192.168.1.69:5000";  // printed by app.py at startup
const char* DEVICE_KEY = "BSS-DEVICE-2026";           // must equal DEVICE_KEY in config.py
const uint8_t LCD_ADDR = 0x27;                        // try 0x3F if the LCD stays blank

const uint8_t  UID_LENGTH   = 6;
const int      SERVO_CLOSED = 0;      // degrees
const int      SERVO_OPEN   = 90;
const uint32_t GATE_OPEN_MS = 5000;
const uint32_t POLL_MS      = 300;

// Keypad on/off.
//  1 = keypad connected. The laptop decides if it is used: "UID entry" button on the website
//      (Laptop = keypad not scanned at all, ESP32 keypad = keypad used for the UID).
//  0 = keypad not connected / faulty: never scanned, whatever the website says.
#define USE_KEYPAD 1

// ===================== 2. PINS (conflict-free, no extra resistors) =====================
// R307S fingerprint (UART2). RX only receives, so it uses an input-only pin.
#define PIN_FP_RX   35   // ESP32 RX  <-  R307S TX
#define PIN_FP_TX   17   // ESP32 TX  ->  R307S RX
// 16x2 LCD with PCF8574 I2C backpack
#define PIN_SDA     21
#define PIN_SCL     22
// LEDs (each: GPIO -> 220 ohm -> LED anode, LED cathode -> GND)
#define LED_UID     23   // stage 1 done
#define LED_FINGER  19   // stage 2 done
#define LED_FACE    18   // stage 3 done
#define LED_QR       4   // stage 4 done
#define LED_GRANTED  2   // green (also the on-board blue LED)
#define LED_DENIED  15   // red
// Outputs
#define PIN_BUZZER   5   // active buzzer (through NPN transistor)
#define PIN_SERVO   16   // SG90 signal
// 4x4 keypad: 8 wires in a row on the LEFT header (D32 ... D13), no resistors needed.
// Rows use the ESP32's internal pull-ups. Do not hold a key while powering on.
const uint8_t ROW_PINS[4] = {32, 33, 25, 26};   // keypad pins 1-4 = R1..R4
const uint8_t COL_PINS[4] = {27, 14, 12, 13};   // keypad pins 5-8 = C1..C4
const char KEYMAP[4][4] = {
  {'1', '2', '3', 'A'},
  {'4', '5', '6', 'B'},
  {'7', '8', '9', 'C'},
  {'*', '0', '#', 'D'}
};

// ===================== 3. GLOBALS =====================
HardwareSerial     fpSerial(2);
Adafruit_Fingerprint finger(&fpSerial);
LiquidCrystal_I2C  lcd(LCD_ADDR, 16, 2);
Servo              gateServo;

String   step = "BOOT";          // state reported by the server
long     seq = -1;               // server change counter
int      lastEnrollJob = 0;
bool     fpOk = false;
bool     serverOk = false;
volatile bool keypadOn = false; // laptop says: use the ESP32 keypad for the UID? (off until told)
String   typed = "";             // UID being typed
String   srvL1 = "", srvL2 = "";  // LCD text sent by the server
uint32_t lastPoll = 0, tempUntil = 0, gateCloseAt = 0, lastWifiTry = 0;

// ===================== 4. SMALL HELPERS =====================
String fit16(String s) {
  if (s.length() > 16) s = s.substring(0, 16);
  while (s.length() < 16) s += ' ';
  return s;
}

// Writes only when text changed -> no flicker, no lcd.clear() needed
void lcdShow(const String& a, const String& b) {
  static String la, lb;
  String A = fit16(a), B = fit16(b);
  if (A == la && B == lb) return;
  la = A; lb = B;
  lcd.setCursor(0, 0); lcd.print(A);
  lcd.setCursor(0, 1); lcd.print(B);
}

// Message that stays for `ms` before normal screens resume
void showTemp(const String& a, const String& b, uint32_t ms) {
  lcdShow(a, b);
  tempUntil = millis() + ms;
}

void beep(int ms) {
  digitalWrite(PIN_BUZZER, HIGH); delay(ms); digitalWrite(PIN_BUZZER, LOW);
}

void beepPattern(int n, int onMs, int offMs) {
  for (int i = 0; i < n; i++) { beep(onMs); if (i < n - 1) delay(offMs); }
}

void setStageLeds(const String& s) {
  int lvl = (s == "WAITING_FINGER") ? 1 : (s == "WAITING_FACE") ? 2 :
            (s == "WAITING_QR") ? 3 : (s == "GRANTED") ? 4 : 0;
  digitalWrite(LED_UID,    lvl >= 1);
  digitalWrite(LED_FINGER, lvl >= 2);
  digitalWrite(LED_FACE,   lvl >= 3);
  digitalWrite(LED_QR,     lvl >= 4);
  digitalWrite(LED_GRANTED, s == "GRANTED");
  digitalWrite(LED_DENIED,  s == "DENIED");
}

// ===================== 5. KEYPAD (own scanner, debounced, background task) =====================
// The keypad is scanned every 10 ms by its own FreeRTOS task, so key presses are never
// lost while the main loop waits for Wi-Fi / HTTP. Pressed keys go into a queue.
QueueHandle_t keyQueue;
TaskHandle_t  keypadTaskHandle = NULL;

void keypadPinsInit() {
  for (int r = 0; r < 4; r++) pinMode(ROW_PINS[r], INPUT_PULLUP);   // internal pull-ups
  for (int c = 0; c < 4; c++) pinMode(COL_PINS[c], INPUT);          // columns idle = floating
}

char scanKeypadRaw() {
  for (int c = 0; c < 4; c++) {
    pinMode(COL_PINS[c], OUTPUT);            // drive one column LOW, others float
    digitalWrite(COL_PINS[c], LOW);
    delayMicroseconds(30);                   // let the line settle (internal pull-ups are weak)
    for (int r = 0; r < 4; r++) {
      if (digitalRead(ROW_PINS[r]) == LOW) {
        pinMode(COL_PINS[c], INPUT);
        return KEYMAP[r][c];
      }
    }
    pinMode(COL_PINS[c], INPUT);
  }
  return 0;
}

void keypadTask(void*) {
  char lastRaw = 0, stable = 0;
  uint8_t same = 0;
  for (;;) {
    if (!keypadOn) {                          // laptop mode: keypad not scanned at all
      lastRaw = stable = 0; same = 0;
      vTaskDelay(pdMS_TO_TICKS(50));
      continue;
    }
    char raw = scanKeypadRaw();
    if (raw == lastRaw) { if (same < 255) same++; } else { lastRaw = raw; same = 0; }
    if (same == 3 && raw != stable) {       // stable for ~30 ms = real press / release
      // Send a key only on a fresh press (all keys were released before), so a
      // flickering contact or two touching wires can never repeat keys while held.
      if (raw && stable == 0) xQueueSend(keyQueue, &raw, 0);
      stable = raw;
    }
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}

char readKey() {   // next pressed key from the queue, 0 if none
  char k = 0;
  if (!keyQueue) return 0;
  return xQueueReceive(keyQueue, &k, 0) == pdTRUE ? k : 0;
}

// ===================== 6. HTTP =====================
bool apiCall(const char* method, const String& path, const String& body, JsonDocument& resp) {
  if (WiFi.status() != WL_CONNECTED) { serverOk = false; return false; }
  HTTPClient http;
  http.setConnectTimeout(1500);
  http.setTimeout(3000);
  if (!http.begin(String(SERVER_URL) + path)) { serverOk = false; return false; }
  http.addHeader("X-Device-Key", DEVICE_KEY);
  int code;
  if (strcmp(method, "GET") == 0) {
    code = http.GET();
  } else {
    http.addHeader("Content-Type", "application/json");
    code = http.POST(body);
  }
  bool ok = false;
  if (code > 0) {
    ok = !deserializeJson(resp, http.getString());
    if (code == 403) Serial.println("[HTTP] 403 -> DEVICE_KEY does not match config.py");
  } else {
    Serial.printf("[HTTP] %s %s failed: %s\n", method, path.c_str(), http.errorToString(code).c_str());
  }
  http.end();
  serverOk = code > 0;
  return ok;
}

bool postJson(const String& path, JsonDocument& req, JsonDocument& resp) {
  String body;
  serializeJson(req, body);
  return apiCall("POST", path, body, resp);
}

// ===================== 7. GATE / STATE =====================
void openGate() {
  gateServo.write(SERVO_OPEN);
  gateCloseAt = millis() + GATE_OPEN_MS;
  Serial.println("[GATE] open");
}

// UID typing is allowed whenever no check is running: idle, result screen, or before
// the first server reply. (The server starts a new check even during the result screen.)
bool canType() {
  return !step.startsWith("WAITING_") && step != "ENROLL";
}

void onStateChange(const String& newStep, long newSeq) {
  String prev = step;
  step = newStep;
  seq = newSeq;
  if (step != prev) {
    tempUntil = 0;                      // new step overrides temporary messages
    setStageLeds(step);
    Serial.printf("[STATE] %s -> %s\n", prev.c_str(), step.c_str());
    if (!canType()) typed = "";         // a check / enrollment started: drop half-typed UID
    if (keyQueue) xQueueReset(keyQueue);   // ignore keys pressed while the board was busy
    if (step == "GRANTED") { openGate(); beepPattern(2, 120, 120); }
    else if (step == "DENIED") beepPattern(3, 250, 150);
    else if (step == "WAITING_FINGER") beep(60);
  }
}

void render() {
  if (millis() < tempUntil) return;
  if (canType() && typed.length() > 0) { lcdShow("Enter UID + #", "UID: " + typed + "_"); return; }
  if (WiFi.status() != WL_CONNECTED) { lcdShow("WiFi lost", "Reconnecting..."); return; }
  if (!serverOk) { lcdShow("Server offline", "Check laptop/IP"); return; }
  lcdShow(srvL1, srvL2);
}

// ===================== 8. FINGERPRINT =====================
void waitFingerRemoved(uint32_t timeoutMs) {
  uint32_t t = millis();
  while (finger.getImage() != FINGERPRINT_NOFINGER && millis() - t < timeoutMs) delay(50);
}

bool waitFingerPlaced(uint32_t timeoutMs) {
  uint32_t t = millis();
  while (millis() - t < timeoutMs) {
    if (finger.getImage() == FINGERPRINT_OK) return true;
    digitalWrite(LED_FINGER, (millis() / 250) % 2);   // blink while waiting
    delay(60);
  }
  return false;
}

void checkFinger() {           // verification, called while step == WAITING_FINGER
  static uint32_t last = 0;
  if (!fpOk || millis() - last < 120) return;
  last = millis();
  if (finger.getImage() != FINGERPRINT_OK) return;

  showTemp("Reading finger", "Please wait", 4000);
  if (finger.image2Tz() != FINGERPRINT_OK) {
    showTemp("Image unclear", "Place again", 1500);
    waitFingerRemoved(3000);
    return;
  }
  int id = -1, conf = 0;
  uint8_t p = finger.fingerFastSearch();
  if (p == FINGERPRINT_OK) { id = finger.fingerID; conf = finger.confidence; }
  else if (p != FINGERPRINT_NOTFOUND) { showTemp("Sensor error", "Try again", 1500); return; }
  Serial.printf("[FP] search -> slot %d, confidence %d\n", id, conf);

  JsonDocument req, resp;
  req["finger_id"] = id;
  req["confidence"] = conf;
  if (postJson("/api/device/finger", req, resp)) {
    bool ok = resp["ok"] | false;
    showTemp(ok ? "Finger matched" : "Not matched", resp["msg"] | "", 1500);
    if (!ok) beepPattern(2, 80, 80);
  }
  waitFingerRemoved(3000);
  lastPoll = 0;   // poll immediately
}

// Sends progress to the website. Returns false if the job was cancelled.
bool enrollReport(int job, const char* status, const String& msg, int foundSlot = 0) {
  JsonDocument req, resp;
  req["job"] = job;
  req["status"] = status;
  req["message"] = msg;
  if (foundSlot) req["found_slot"] = foundSlot;
  if (!postJson("/api/device/enroll", req, resp)) return true;   // network glitch: carry on
  return resp["continue"] | false;
}

void enrollFail(int job, const String& msg) {
  Serial.println("[ENROLL] failed: " + msg);
  enrollReport(job, "fail", msg);
  lcdShow("Enroll failed", msg);
  digitalWrite(LED_DENIED, HIGH);
  beepPattern(3, 200, 120);
  delay(2000);
  digitalWrite(LED_DENIED, LOW);
}

void runEnrollment(int job, int slot) {
  Serial.printf("[ENROLL] job %d -> slot %d\n", job, slot);
  if (!fpOk) { enrollFail(job, "Sensor not found"); return; }

  for (int pass = 1; pass <= 2; pass++) {
    lcdShow("Enroll slot " + String(slot), pass == 1 ? "Place finger" : "Place again");
    if (!enrollReport(job, "progress", pass == 1 ? "Place finger on the sensor"
                                                 : "Place the SAME finger again")) {
      lcdShow("Enroll", "Cancelled"); delay(1200); return;
    }
    if (!waitFingerPlaced(20000)) { enrollFail(job, "No finger (timeout)"); return; }
    if (finger.image2Tz(pass) != FINGERPRINT_OK) { enrollFail(job, "Image unclear"); return; }

    if (pass == 1) {
      // Duplicate check: is this finger already stored in another slot?
      if (finger.fingerFastSearch() == FINGERPRINT_OK && finger.fingerID != slot) {
        int found = finger.fingerID;
        if (!enrollReport(job, "progress", "Finger found in slot " + String(found), found)) {
          lcdShow("Already enrolled", "Slot " + String(found));
          beepPattern(3, 200, 120); delay(2000);
          return;
        }
      }
      beep(80);
      lcdShow("Remove finger", "");
      enrollReport(job, "progress", "Remove finger");
      waitFingerRemoved(10000);
      delay(400);
    }
  }
  uint8_t p = finger.createModel();
  if (p == FINGERPRINT_ENROLLMISMATCH) { enrollFail(job, "Prints mismatch"); return; }
  if (p != FINGERPRINT_OK)             { enrollFail(job, "Model error"); return; }
  if (finger.storeModel(slot) != FINGERPRINT_OK) { enrollFail(job, "Store failed"); return; }

  enrollReport(job, "ok", "Stored in slot " + String(slot));
  Serial.printf("[ENROLL] stored in slot %d\n", slot);
  lcdShow("Enrolled OK!", "Slot " + String(slot));
  digitalWrite(LED_GRANTED, HIGH);
  beepPattern(2, 120, 100);
  delay(1500);
  digitalWrite(LED_GRANTED, LOW);
}

// ===================== 9. SERVER POLL =====================
void poll() {
  JsonDocument d;
  String path = "/api/device/poll?fp=" + String(fpOk ? 1 : 0) + "&rssi=" + String(WiFi.RSSI());
  if (!apiCall("GET", path, "", d)) return;
  bool kp = (d["kp"] | 1) == 1;
  if (kp != keypadOn) {
    keypadOn = kp;
    typed = "";
    if (keyQueue) xQueueReset(keyQueue);
    Serial.println(keypadOn ? "[KEYPAD] ON - UID typed on this keypad"
                            : "[KEYPAD] OFF - UID typed on the laptop (website: UID entry = Laptop)");
  }
  srvL1 = String(d["lcd1"] | "");
  srvL2 = String(d["lcd2"] | "");
  long s = d["seq"] | -1L;
  if (s != seq) onStateChange(String(d["step"] | "IDLE"), s);

  int job = d["job"] | 0;
  if (step == "ENROLL" && job != 0 && job != lastEnrollJob) {
    lastEnrollJob = job;
    runEnrollment(job, d["slot"] | 0);
    lastPoll = 0;
  }
}

// ===================== 10. KEY HANDLING =====================
void submitUid() {
  showTemp("Checking UID...", typed, 4000);
  JsonDocument req, resp;
  req["uid"] = typed;
  typed = "";
  if (!postJson("/api/device/uid", req, resp)) { showTemp("Server error", "Try again", 2000); return; }
  tempUntil = 0;
  lastPoll = 0;
}

void handleKey(char k) {
  if (!keypadOn) {                                 // laptop mode: keypad ignored
    Serial.printf("[KEY] %c ignored (UID entry = Laptop)\n", k);
    return;
  }
  Serial.printf("[KEY] %c\n", k);
  beep(25);
  if (k == 'D') {                                  // cancel
    if (step.startsWith("WAITING_")) {
      JsonDocument req, resp;
      postJson("/api/device/cancel", req, resp);
      showTemp("Cancelled", "", 1200);
      lastPoll = 0;
    }
    typed = "";
    return;
  }
  if (!canType()) return;                          // a check is running: only D works
  if (k >= '0' && k <= '9') { if (typed.length() < UID_LENGTH) typed += k; }
  else if (k == '*') { if (typed.length()) typed.remove(typed.length() - 1); }
  else if (k == 'C') { typed = ""; }
  else if (k == '#') {
    if (typed.length() == UID_LENGTH) submitUid();
    else if (typed.length()) showTemp("UID needs " + String(UID_LENGTH), "digits", 1500);
  }
}

// ===================== 11. SERIAL DEBUG COMMANDS =====================
void selfTest() {
  Serial.println("[TEST] LEDs, buzzer, servo");
  const int leds[] = {LED_UID, LED_FINGER, LED_FACE, LED_QR, LED_GRANTED, LED_DENIED};
  for (int pin : leds) { digitalWrite(pin, HIGH); delay(250); digitalWrite(pin, LOW); }
  beep(150);
  gateServo.write(SERVO_OPEN); delay(800); gateServo.write(SERVO_CLOSED);
  setStageLeds(step);
}

void handleSerial() {
  if (!Serial.available()) return;
  String cmd = Serial.readStringUntil('\n');
  cmd.trim(); cmd.toLowerCase();
  if (cmd == "help") {
    Serial.println("Commands: status | test | i2c | fp | fpclear | key | keyraw");
  } else if (cmd == "status") {
    Serial.printf("WiFi %s  IP %s  RSSI %d  server %s  step %s  fp %s\n",
                  WiFi.status() == WL_CONNECTED ? "OK" : "DOWN", WiFi.localIP().toString().c_str(),
                  WiFi.RSSI(), serverOk ? "OK" : "OFFLINE", step.c_str(), fpOk ? "OK" : "MISSING");
  } else if (cmd == "test") {
    selfTest();
  } else if (cmd == "i2c") {
    for (uint8_t a = 1; a < 127; a++) {
      Wire.beginTransmission(a);
      if (Wire.endTransmission() == 0) Serial.printf("I2C device at 0x%02X\n", a);
    }
  } else if (cmd == "fp") {
    if (!fpOk) { Serial.println("Fingerprint sensor not detected"); return; }
    finger.getTemplateCount();
    Serial.printf("Sensor OK, %d templates stored\n", finger.templateCount);
  } else if (cmd == "fpclear") {
    Serial.println(finger.emptyDatabase() == FINGERPRINT_OK ? "All templates deleted" : "Failed");
  } else if ((cmd == "key" || cmd == "keyraw") && !keypadTaskHandle) {
    Serial.println("Keypad disabled in firmware (USE_KEYPAD 0)");
  } else if (cmd == "key" && !keypadOn) {
    Serial.println("Keypad is OFF (website UID entry = Laptop). Use 'keyraw' to test the wiring.");
  } else if (cmd == "key") {
    Serial.println("Press keys for 10 s...");
    uint32_t t = millis();
    while (millis() - t < 10000) { char k = readKey(); if (k) Serial.printf("  key %c\n", k); delay(5); }
  } else if (cmd == "keyraw") {
    // Wiring check: with no key pressed every row must read 1 (pulled up).
    Serial.print("Row levels R1..R4 (no key pressed, expect 1111): ");
    for (int r = 0; r < 4; r++) Serial.print(digitalRead(ROW_PINS[r]));
    Serial.println();
    Serial.println("Now press each key - prints row/column for 10 s...");
    vTaskSuspend(keypadTaskHandle);       // stop the normal scanner during the test
    uint32_t t = millis();
    while (millis() - t < 10000) {
      for (int c = 0; c < 4; c++) {
        pinMode(COL_PINS[c], OUTPUT); digitalWrite(COL_PINS[c], LOW); delayMicroseconds(30);
        for (int r = 0; r < 4; r++)
          if (digitalRead(ROW_PINS[r]) == LOW)
            Serial.printf("  R%d (GPIO%d) + C%d (GPIO%d) -> '%c'\n", r + 1, ROW_PINS[r],
                          c + 1, COL_PINS[c], KEYMAP[r][c]);
        pinMode(COL_PINS[c], INPUT);
      }
      delay(150);
    }
    vTaskResume(keypadTaskHandle);
  } else if (cmd.length()) {
    Serial.println("Unknown command. Type help");
  }
}

// ===================== 12. SETUP / LOOP =====================
void connectWifi(uint32_t timeoutMs) {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  uint32_t t = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t < timeoutMs) {
    lcdShow("Connecting WiFi", String(WIFI_SSID));
    delay(300);
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("[WIFI] connected, IP " + WiFi.localIP().toString());
    showTemp("WiFi connected", WiFi.localIP().toString(), 1500);
  } else {
    Serial.println("[WIFI] not connected yet - will keep retrying");
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n=== Border Security - ESP32 Main Controller ===");

  const int outs[] = {LED_UID, LED_FINGER, LED_FACE, LED_QR, LED_GRANTED, LED_DENIED, PIN_BUZZER};
  for (int pin : outs) { pinMode(pin, OUTPUT); digitalWrite(pin, LOW); }
#if USE_KEYPAD
  keypadPinsInit();
  keyQueue = xQueueCreate(16, sizeof(char));
  xTaskCreatePinnedToCore(keypadTask, "keypad", 2048, NULL, 2, &keypadTaskHandle, 1);
#else
  Serial.println("[KEYPAD] disabled in firmware (USE_KEYPAD 0) - UID must be typed on the laptop");
#endif

  Wire.begin(PIN_SDA, PIN_SCL);
  lcd.init();
  lcd.backlight();
  lcdShow("Border Security", "Booting...");

  gateServo.setPeriodHertz(50);
  gateServo.attach(PIN_SERVO, 500, 2400);
  gateServo.write(SERVO_CLOSED);

  // finger.begin() re-opens the UART with default pins on some ESP32 cores,
  // so our pins are applied after it.
  finger.begin(57600);
  fpSerial.begin(57600, SERIAL_8N1, PIN_FP_RX, PIN_FP_TX);
  delay(100);
  fpOk = finger.verifyPassword();
  Serial.println(fpOk ? "[FP] R307S detected" : "[FP] R307S NOT detected - check wiring/5V");
  showTemp("Fingerprint", fpOk ? "sensor OK" : "NOT FOUND!", 1500);
  delay(1500);

  selfTest();
  connectWifi(15000);
  Serial.println("Ready. Type 'help' for debug commands.");
}

void loop() {
  // Wi-Fi watchdog
  if (WiFi.status() != WL_CONNECTED && millis() - lastWifiTry > 5000) {
    lastWifiTry = millis();
    Serial.println("[WIFI] reconnecting...");
    WiFi.reconnect();
  }

  char k = readKey();
  if (k) handleKey(k);

  if (millis() - lastPoll >= POLL_MS) {
    lastPoll = millis();
    poll();
  }

  if (step == "WAITING_FINGER") checkFinger();

  if (gateCloseAt && millis() > gateCloseAt) {
    gateServo.write(SERVO_CLOSED);
    gateCloseAt = 0;
    Serial.println("[GATE] closed");
  }

  // Slow red blink when the server cannot be reached
  if (!serverOk) digitalWrite(LED_DENIED, (millis() / 700) % 2);
  else if (step != "DENIED") digitalWrite(LED_DENIED, LOW);
  if (step == "ENROLL") digitalWrite(LED_FINGER, (millis() / 300) % 2);

  render();
  handleSerial();
}
