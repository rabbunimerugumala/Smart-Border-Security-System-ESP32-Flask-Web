# Wiring Guide (final connections)

This is the **final, working wiring** for the Smart Border Security System.
It matches the current firmware (`firmware/esp32_main_controller/esp32_main_controller.ino`).

> ✅ **No resistors and no transistor anywhere.** Keypad uses the built-in pull-ups; LEDs and buzzer
> connect straight to the pins (the firmware limits each pin's current).
> ✅ Every pin is used once. No pin conflicts.
> ⚠️ Don't hold a keypad key while switching the board on (GPIO12 is a boot pin).

---

## 1. Main board: ESP32 DevKit V1 (30-pin), all connections

| # | Component | Component pin | → ESP32 pin | Extra part | Power |
|---|---|---|---|---|---|
| 1 | **R307S fingerprint** | VCC (red) | – | – | **5V** |
| 2 | | GND (black) | – | – | GND |
| 3 | | TX (yellow) | **GPIO35** | – | – |
| 4 | | RX (white/green) | **GPIO17** | – | – |
| 5 | **LCD 16x2 I2C** | VCC | – | – | **5V** |
| 6 | | GND | – | – | GND |
| 7 | | SDA | **GPIO21** | – | – |
| 8 | | SCL | **GPIO22** | – | – |
| 9 | **4x4 Keypad** | pin 1 (R1) | **GPIO32** | none | – |
| 10 | | pin 2 (R2) | **GPIO33** | none | – |
| 11 | | pin 3 (R3) | **GPIO4** | none | – |
| 12 | | pin 4 (R4) | **GPIO26** | none | – |
| 13 | | pin 5 (C1) | **GPIO27** | none | – |
| 14 | | pin 6 (C2) | **GPIO14** | none | – |
| 15 | | pin 7 (C3) | **GPIO12** | none | – |
| 16 | | pin 8 (C4) | **GPIO13** | none | – |
| 17 | **LED Green #1 "STEP"** (flashes for every passed step) | + (long leg) | **GPIO23** | none | – leg → GND |
| 21 | **LED Green #2 "GRANTED"** (all steps passed) | + (long leg) | **GPIO2** | none | – leg → GND |
| 22 | **LED Red "DENIED"** (a step failed) | + (long leg) | **GPIO15** | none | – leg → GND |
| 23 | **Buzzer** | + (long leg / red wire) | **GPIO5** | none | – → GND |
| 24 | **Servo SG90** | orange (signal) | **GPIO16** | – | – |
| 25 | | red (+) | – | 470 µF across 5V–GND | **5V** |
| 26 | | brown (–) | – | – | GND |
| 27 | **ESP32 itself** | VIN | – | – | **5V** |
| 28 | | GND | – | – | GND |

LEDs and buzzer: **no resistor, no transistor.** The firmware sets a low drive current on the LED pins
(`applyDrive()`), so the LED is safe. A 220 Ω resistor in series is optional (a bit dimmer).

**Free pins left:** GPIO 18, 19, 25, and 34, 36, 39 (input only).

---

## 2. Where each wire goes on the board (header view)

Board held with the **USB connector at the bottom** and the antenna at the top:

```
                LEFT SIDE                              RIGHT SIDE
             ┌──────────────┐                     ┌──────────────────────┐
         EN  │ (not used)   │              GPIO23 │ LED Green STEP       │
     GPIO36  │ free         │              GPIO22 │ LCD SCL              │
     GPIO39  │ free         │              TX0    │ (USB - don't use)    │
     GPIO34  │ free         │              RX0    │ (USB - don't use)    │
     GPIO35  │ R307S TX     │              GPIO21 │ LCD SDA              │
     GPIO32  │ KEYPAD pin 1 │ ┐            GPIO19 │ free                 │
     GPIO33  │ KEYPAD pin 2 │ │            GPIO18 │ free                 │
     GPIO4   │ KEYPAD pin 3 │ │            GPIO5  │ Buzzer +             │
     GPIO26  │ KEYPAD pin 4 │ │ 8 keypad   GPIO17 │ R307S RX             │
     GPIO27  │ KEYPAD pin 5 │ │ wires in   GPIO16 │ Servo signal         │
     GPIO14  │ KEYPAD pin 6 │ │ a row      GPIO25 │ free                 │
     GPIO12  │ KEYPAD pin 7 │ │            GPIO2  │ LED Green GRANTED    │
     GPIO13  │ KEYPAD pin 8 │ ┘            GPIO15 │ LED Red              │
     GND     │ GND rail     │              GND    │ GND rail             │
     VIN     │ 5V rail      │              3V3    │ (not used)           │
             └──────────────┘                     └──────────────────────┘
```
The keypad ribbon plugs into **8 neighbouring pins** on the left side (GPIO32 → GPIO13).

*This is the common 30-pin DOIT board layout. Check the pin labels printed on your board.*

---

## 3. Keypad (no resistors)

> **Test the keypad first:** upload `firmware/keypad_test/keypad_test.ino` (only the keypad is
> needed). Serial Monitor (115200) prints every key, and the web page it prints shows a 4x4 grid
> that turns green key by key. All 16 green and *Wiring problems: 0* = wiring correct.
>
> **Wrong keys (e.g. 2 gives C, 5 gives 9) or 1/4/7/0/#/D dead = the 8 wires are in the wrong
> order** (often the ribbon connected from the other end). Fix the order to match the table below.
> One press showing two keys = two wires touching.
>
> **One row dead (e.g. 7 8 9 C) and `keyraw` shows `Row levels ... 1101`?** That row's wire is
> touching GND or loose. The firmware skips a stuck row, so the other 12 keys keep working.
> Check the ESP32 pin alone: unplug the wire and type `pin 4` → `HIGH = pin OK` means the wire
> or keypad is the problem, not the board. Re-seat or replace that jumper wire.

> The UID is typed on this keypad (**ESP32 keypad** mode, the default). If you set the website's
> **UID entry** button to **Laptop**, the keypad isn't scanned at all.
> If you remove the keypad for good, you can also set `#define USE_KEYPAD 0` in the firmware.

Hold the keypad face up. Ribbon pins, left → right:

```
 Keypad pin :   1     2     3     4     5     6     7     8
 Signal     :  R1    R2    R3    R4    C1    C2    C3    C4
 ESP32 GPIO :  32    33     4    26    27    14    12    13
```

| Key | Use |
|---|---|
| 0–6 | type UID (UIDs use only 0-6) |
| `*` | backspace |
| `A` | clear |
| 7 8 9 C | not used (row 3 is switched off in the code) |
| `#` | submit UID |
| `D` | cancel current check |

If keys print wrong characters, your keypad's ribbon order is reversed (some are C4…C1 R4…R1). Turn the connector around.

---

## 4. Small circuits

**LED (×3: green STEP, green GRANTED, red)**
```
GPIO ──►|── GND        (long leg to the GPIO, short leg / flat side to GND, no resistor)
```

**Buzzer (active buzzer, direct)**
```
GPIO5 ── Buzzer (+)      Buzzer (–) ── GND       (no transistor, no resistor)
```
Use an **active** buzzer (sealed black bottom). A 3-pin buzzer module also works: VCC → 5V, GND → GND, I/O → GPIO5.

**Servo capacitor**
```
5V ──┬── Servo red
   [470 µF]   (long leg / + to 5V, stripe to GND)
GND ─┴── Servo brown
```

---

## 5. ESP32-CAM (QR scanner)

| ESP32-CAM pin | Connect to | Extra part |
|---|---|---|
| 5V | 5V supply (separate 5V 2A adapter recommended) | 100 µF across 5V–GND |
| GND | GND (**common with main board GND**) | – |

Nothing else is wired. The camera, its LED and Wi-Fi are on the board.

**Only for uploading code (FTDI):** FTDI 5V → 5V, GND → GND, FTDI TX → U0R, FTDI RX → U0T,
**GPIO0 → GND while uploading**, then remove it and press RST. With the ESP32-CAM-MB USB board, just plug it in.

---

## 6. Power

```
5V 2A adapter ──► MB102 (set to 5V) ──► 5V rail ──┬── ESP32 VIN
                                                  ├── R307S VCC
                                                  ├── LCD VCC
                                                  └── Servo red (+470 µF)

5V 2A adapter #2 ──► ESP32-CAM 5V (+100 µF)

ALL GND CONNECTED TOGETHER (ESP32, ESP32-CAM, R307S, LCD, servo, buzzer, MB102)
```
- Never power the servo or ESP32-CAM from the ESP32's **3V3** pin.
- While testing on USB, the servo must still be on the 5V rail, with grounds joined.

---

## 7. Parts needed for wiring

| Part | Qty | Used for |
|---|---|---|
| LED 5 mm green | 2 | STEP (GPIO23) and GRANTED (GPIO2) |
| LED 5 mm red | 1 | DENIED (GPIO15) |
| Active buzzer | 1 | GPIO5 |
| Capacitor 470 µF 16V | 1 | servo |
| Capacitor 100 µF 16V | 1 | ESP32-CAM |

**No resistors or transistor needed:** keypad, LEDs, buzzer, R307S, LCD, servo, ESP32-CAM.

---

## 8. Check the wiring after upload

Open Arduino **Serial Monitor at 115200** (line ending: *Newline*) and type:

| Command | Expected result | If not |
|---|---|---|
| *(boot log)* | `[FP] R307S detected` | swap R307S TX/RX, check 5V |
| `i2c` | `I2C device at 0x27` (or 0x3F) | check SDA/SCL; set `LCD_ADDR` |
| `test` | each LED lights in order, beep, servo moves | LED reversed (long leg to GPIO) or short leg not on GND |
| `leds` | all 3 LEDs on 10 s, then STEP, GRANTED, RED alone 3 s each | the dark one: turn it around / new LED |
| `keyraw` | `Row levels ... 1111`, then each press prints `R? + C?` | ribbon on wrong pins or shifted by one |
| `key` | every key prints the right character | ribbon reversed → turn it around |
| `pin 4` | `HIGH = pin OK` (with the wire unplugged) | `LOW` = something on the board pulls it to GND |
| `fp` | `Sensor OK, N templates stored` | sensor wiring |
| `status` | `WiFi OK ... server OK` | Wi-Fi name/password, START.bat running, laptop firewall |

LCD should show **`Border CheckPost / Enter UID + #`**. Type digits → **`UID: 12345_`**.
The website **Hardware** page should show **ESP32 Controller: ONLINE**.

---

## 9. Changed from the old wiring

If you wired the board earlier, move only these:

| Part | Old pin | **New pin** |
|---|---|---|
| Keypad ribbon pins 1–8 | 36, 39, 34, 35, 32, 33, 25, 26 | **32, 33, 4, 26, 27, 14, 12, 13** |
| R307S TX | GPIO16 | **GPIO35** |
| Buzzer | GPIO27 | **GPIO5** |
| Servo signal | GPIO13 | **GPIO16** |
| Red LED | GPIO14 | **GPIO15** |
| LEDs 1–4 (23, 19, 18, 4) + QR LED | 4 stage LEDs | **one green STEP LED on GPIO23** |
| LED / buzzer resistors, BC547 | 220 Ω, 1 kΩ + BC547 | **removed (direct wiring)** |

Unchanged: R307S RX (17), LCD (21, 22), green GRANTED LED (2), power.
