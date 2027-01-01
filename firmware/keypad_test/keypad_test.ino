/*
 * KEYPAD-ONLY TEST - Smart Border Security System
 * ------------------------------------------------
 * Tests ONLY the 4x4 keypad. Nothing else needs to be connected
 * (no LCD, buzzer, LEDs, fingerprint or servo).
 *
 * SAME keypad wiring as the main code (no resistors, internal pull-ups):
 *   Keypad pin 1 (R1) -> GPIO32      Keypad pin 5 (C1) -> GPIO27
 *   Keypad pin 2 (R2) -> GPIO33      Keypad pin 6 (C2) -> GPIO14
 *   Keypad pin 3 (R3) -> GPIO4       Keypad pin 7 (C3) -> GPIO12
 *   Keypad pin 4 (R4) -> GPIO26      Keypad pin 8 (C4) -> GPIO13
 *
 * How to use:
 *   1. Board "ESP32 Dev Module", upload, Serial Monitor 115200.
 *   2. Press every key once. Serial prints each key.
 *   3. Optional: open the web page printed in Serial (same Wi-Fi) - keys turn green live.
 *   4. If one press shows two keys (e.g. 4+7) Serial names the two touching wires.
 * Typed keys: 0-9 add, * delete one, C clear, # submit.
 */
#include <WiFi.h>
#include <WebServer.h>

// Wi-Fi is only for the web page. The test works on Serial without it.
const char* WIFI_SSID  = "YOUR_WIFI_NAME";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";

const uint8_t ROW_PINS[4] = {32, 33, 4, 26};   // keypad pins 1-4  (same as main code)
const uint8_t COL_PINS[4] = {27, 14, 12, 13};  // keypad pins 5-8  (same as main code)
const char KEYMAP[4][4] = {
  {'1', '2', '3', 'A'},
  {'4', '5', '6', 'B'},
  {'7', '8', '9', 'C'},
  {'*', '0', '#', 'D'}
};

WebServer server(80);
String typed = "", lastKey = "-", history = "", lastSubmit = "";
unsigned long presses = 0, problems = 0;

// Same scan method as the main code: drive one column LOW, read the rows.
int scanAll(char* keys, int* rr, int* cc) {
  int n = 0;
  for (int c = 0; c < 4; c++) {
    pinMode(COL_PINS[c], OUTPUT);
    digitalWrite(COL_PINS[c], LOW);
    delayMicroseconds(30);
    for (int r = 0; r < 4; r++)
      if (digitalRead(ROW_PINS[r]) == LOW) { keys[n] = KEYMAP[r][c]; rr[n] = r; cc[n] = c; n++; }
    pinMode(COL_PINS[c], INPUT);
  }
  return n;
}

void onKey(char k) {
  presses++;
  lastKey = String(k);
  history += k;
  if (history.length() > 40) history.remove(0, history.length() - 40);
  if (k >= '0' && k <= '9') { if (typed.length() < 15) typed += k; }
  else if (k == '*') { if (typed.length()) typed.remove(typed.length() - 1); }
  else if (k == 'C') typed = "";
  else if (k == '#') { lastSubmit = typed; Serial.println("[SUBMIT] " + typed); typed = ""; }
  Serial.printf("[KEY] %c   typed: %s\n", k, typed.c_str());
}

void onProblem(int n, char* keys, int* rr, int* cc) {
  problems++;
  String s = "";
  for (int i = 0; i < n; i++) { if (i) s += "+"; s += keys[i]; }
  lastKey = s + " (WIRING PROBLEM)";
  Serial.print("[PROBLEM] one press read as " + s + " :");
  for (int i = 0; i < n; i++)
    Serial.printf("  '%c'=R%d(GPIO%d)+C%d(GPIO%d)", keys[i], rr[i] + 1, ROW_PINS[rr[i]], cc[i] + 1, COL_PINS[cc[i]]);
  Serial.println();
  Serial.println("  Same column = two ROW wires touching.  Same row = two COLUMN wires touching.");
}

void handleRoot() {
  server.send(200, "text/html",
    "<!DOCTYPE html><html><head><meta name=viewport content='width=device-width,initial-scale=1'>"
    "<title>Keypad test</title><style>body{font-family:sans-serif;max-width:420px;margin:20px auto;padding:0 12px}"
    ".big{font-size:44px;font-weight:bold;color:#0b3d91}.box{border:1px solid #ccc;border-radius:8px;padding:12px;margin:10px 0}"
    "table{border-collapse:collapse}td{border:1px solid #999;width:64px;height:48px;text-align:center;font-size:22px}"
    ".on{background:#4caf50;color:#fff}.bad{color:#c62828}</style></head><body><h2>ESP32 Keypad Test</h2>"
    "<div class=box>Last key<div class=big id=k>-</div></div>"
    "<table id=g></table><p>Each key turns green after you press it. Press all 16.</p>"
    "<div class=box>Typed: <b id=t></b><br>Last # submit: <b id=s></b><br>"
    "Presses: <b id=p>0</b> &nbsp; Wiring problems: <b id=x class=bad>0</b><br>History: <span id=h></span></div>"
    "<script>const M=['123A','456B','789C','*0#D'];const g=document.getElementById('g');"
    "M.forEach(r=>{const tr=g.insertRow();[...r].forEach(c=>{const td=tr.insertCell();td.textContent=c;td.id='c'+c.charCodeAt(0)})});"
    "async function u(){try{const d=await (await fetch('/state')).json();k.textContent=d.last;t.textContent=d.typed;"
    "s.textContent=d.submit;p.textContent=d.presses;x.textContent=d.problems;h.textContent=d.history;"
    "[...d.history].forEach(c=>{const e=document.getElementById('c'+c.charCodeAt(0));if(e)e.className='on'})}catch(e){}}"
    "setInterval(u,300);u();</script></body></html>");
}

void handleState() {
  server.send(200, "application/json",
    "{\"last\":\"" + lastKey + "\",\"typed\":\"" + typed + "\",\"submit\":\"" + lastSubmit +
    "\",\"history\":\"" + history + "\",\"presses\":" + String(presses) + ",\"problems\":" + String(problems) + "}");
}

// Keeps trying Wi-Fi in the background; starts the web page once connected and
// prints its address every 10 s so you can always find it in the Serial Monitor.
void wifiCheck() {
  static bool serverStarted = false;
  static unsigned long lastTry = 0, lastPrint = 0;
  unsigned long now = millis();
  if (WiFi.status() == WL_CONNECTED) {
    if (!serverStarted) { server.begin(); serverStarted = true; lastPrint = 0; }
    if (now - lastPrint > 10000) {
      lastPrint = now;
      Serial.println("Web page: http://" + WiFi.localIP().toString() + "/   (Wi-Fi OK, signal " + String(WiFi.RSSI()) + " dBm)");
    }
  } else if (now - lastTry > 10000) {
    lastTry = now;
    Serial.printf("Wi-Fi not connected yet (status %d) - retrying. Check name/password and 2.4 GHz hotspot.\n", WiFi.status());
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  }
}

void setup() {
  Serial.begin(115200);
  delay(300);
  for (int r = 0; r < 4; r++) pinMode(ROW_PINS[r], ROW_PINS[r] >= 34 ? INPUT : INPUT_PULLUP);
  for (int c = 0; c < 4; c++) pinMode(COL_PINS[c], INPUT);
  Serial.println("\n=== KEYPAD-ONLY TEST ===  rows 32,33,4,26    cols 27,14,12,13");

  Serial.print("Rows idle (must be 1111): ");        // no key pressed -> all HIGH
  for (int r = 0; r < 4; r++) Serial.print(digitalRead(ROW_PINS[r]));
  Serial.println();

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  server.on("/", handleRoot);
  server.on("/state", handleState);
  Serial.println("Connecting to Wi-Fi \"" + String(WIFI_SSID) + "\" (keys work meanwhile)...");
  Serial.println("Press the keys now...");
}

void loop() {
  static char lastRaw = 0, stable = 0;
  static uint8_t same = 0;
  static bool problemShown = false;

  char keys[16]; int rr[16], cc[16];
  int n = scanAll(keys, rr, cc);

  if (n >= 2) {                                    // one press read as 2+ keys = wiring problem
    if (!problemShown) { delay(30); n = scanAll(keys, rr, cc);
      if (n >= 2) { onProblem(n, keys, rr, cc); problemShown = true; } }
  } else if (n == 0) problemShown = false;

  char raw = (n == 1) ? keys[0] : 0;               // debounce: stable for 30 ms
  if (raw == lastRaw) { if (same < 255) same++; } else { lastRaw = raw; same = 0; }
  if (same == 3 && raw != stable) {
    if (raw && stable == 0 && !problemShown) onKey(raw);   // one key per press
    stable = raw;
  }

  wifiCheck();
  if (WiFi.status() == WL_CONNECTED) server.handleClient();
  delay(10);
}
