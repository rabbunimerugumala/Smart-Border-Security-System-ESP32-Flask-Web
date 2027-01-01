# Hardware Connections: Complete Wiring Guide

Everything needed to wire the system on a breadboard / PCB: parts list, board pinouts,
per-component wiring, power design, assembly order, and how to test each part.

> **Golden rules**
> 1. **All grounds connected together** (ESP32, ESP32-CAM, R307S, LCD, servo, buzzer, power supply).
> 2. **5V devices on the 5V rail, never on the ESP32's 3V3 pin** (servo, ESP32-CAM, R307S, LCD).
> 3. **Never feed 5V into an ESP32 GPIO.** All signals in this design are 3.3V-level.
> 4. Wire with the power **off**. Check twice, power once.

---

## 1. Parts list (Bill of Materials)

| # | Part | Qty | Specification |
|---|---|---|---|
| 1 | ESP32 DevKit V1 | 1 | 30-pin, ESP-WROOM-32, CP2102/CH340 USB |
| 2 | ESP32-CAM AI-Thinker | 1 | OV2640, 4 MB PSRAM |
| 3 | ESP32-CAM-MB programmer or FTDI USB-TTL | 1 | for uploading to ESP32-CAM |
| 4 | R307S fingerprint module | 1 | UART, 57600 baud, 1000 templates |
| 5 | 4x4 membrane keypad | 1 | 8-pin ribbon |
| 6 | 16x2 LCD + PCF8574 I2C backpack | 1 | address 0x27 or 0x3F |
| 7 | 5 mm LED blue/yellow | 4 | stage indicators |
| 8 | 5 mm LED green | 1 | ACCESS GRANTED |
| 9 | 5 mm LED red | 1 | ACCESS DENIED |
| 10 | Resistor 220 Ω | 6 | LED current limiting |
| 11 | Resistor 1 kΩ | 1 | transistor base |
| 12 | NPN transistor BC547 / 2N2222 | 1 | buzzer driver |
| 13 | Active buzzer 5V | 1 | (or 3-pin buzzer module) |
| 14 | SG90 micro servo | 1 | gate barrier arm |
| 15 | Capacitor 470 µF 16V | 1 | servo supply |
| 16 | Capacitor 100 µF 16V | 1 | ESP32-CAM supply |
| 17 | MB102 breadboard power module | 1 | 5V rail from adapter |
| 18 | 5V 2A DC adapter | 1 (2 recommended) | one for main side, one for ESP32-CAM |
| 19 | Breadboards (830 pt), jumper wires | – | M-M, M-F |
| 20 | Laptop with webcam | 1 | runs the server + face check |

---

## 2. ESP32 DevKit V1 (30-pin) pinout with this project's use

```
                         ┌───────────────────────┐
                         │     ESP32 DevKit V1   │
                         │    (antenna on top)   │
                 EN [ 1] │                       │ [30] GPIO23 ── LED YELLOW step OK (220Ω)
      (free) GPIO36 [ 2] │                       │ [29] GPIO22 ── LCD SCL
      (free) GPIO39 [ 3] │                       │ [28] GPIO1  TX0 (USB, don't use)
      (free) GPIO34 [ 4] │                       │ [27] GPIO3  RX0 (USB, don't use)
 R307S TX ── GPIO35 [ 5] │                       │ [26] GPIO21 ── LCD SDA
 KEY pin1 R1 GPIO32 [ 6] │                       │ [25] GPIO19 ── free
 KEY pin2 R2 GPIO33 [ 7] │                       │ [24] GPIO18 ── free
 KEY pin3 R3 GPIO4  [20] │                       │ [23] GPIO5  ── BUZZER (via NPN)
 KEY pin4 R4 GPIO26 [ 9] │                       │ [22] GPIO17 ── R307S RX
 KEY pin5 C1 GPIO27 [10] │                       │ [21] GPIO16 ── SERVO signal
 KEY pin6 C2 GPIO14 [11] │                       │ [ 8] GPIO25 ── free
 KEY pin7 C3 GPIO12 [12] │                       │ [19] GPIO2  ── LED GREEN (220Ω)
 KEY pin8 C4 GPIO13 [13] │                       │ [18] GPIO15 ── LED RED (220Ω)
                GND [14] │                       │ [17] GND
     5V rail ── VIN [15] │        [ USB ]        │ [16] 3V3
                         └───────────────────────┘
```
*Pin order is for the common 30-pin DOIT board. Always confirm with the labels printed on your board.*

### 2.1 Pin allocation summary

| GPIO | Used for | | GPIO | Used for |
|---|---|---|---|---|
| 2 | LED green (granted) | | 18 | free |
| 4 | Keypad R3 (pin 3, not used) | | 19 | free |
| 5 | Buzzer | | 21 | LCD SDA |
| 12 | Keypad C3 (pin 7) | | 22 | LCD SCL |
| 13 | Keypad C4 (pin 8) | | 23 | LED yellow (step OK) |
| 14 | Keypad C2 (pin 6) | | 25 | free |
| 15 | LED red (denied) | | 26 | Keypad R4 (pin 4) |
| 16 | Servo signal | | 27 | Keypad C1 (pin 5) |
| 17 | R307S RX ← ESP TX | | 32 | Keypad R1 (pin 1) |
| 35 | R307S TX → ESP RX | | 33 | Keypad R2 (pin 2) |

**Free:** 34, 36, 39 (input-only). **Not used:** 0 (BOOT button), 1, 3 (USB serial), 6-11 (flash).
**Total used: 20 GPIOs, zero conflicts, no extra resistors.** Keypad rows use the ESP32's internal pull-ups.

**Boot pins used safely:** GPIO2, 15 (LEDs keep them LOW), GPIO5 (buzzer driver), GPIO12 (keypad
column, floats LOW at power-on as required). **Don't hold a keypad key while switching on.**

---

## 3. Component-by-component wiring

### 3.1 R307S fingerprint sensor

| R307S pin | Typical wire | Connect to |
|---|---|---|
| 1 VCC | red | **5V rail** (supply range 4.2-6 V) |
| 2 GND | black | GND |
| 3 TXD | yellow | **GPIO35** (ESP32 RX, input-only pin) |
| 4 RXD | white / green | **GPIO17** (ESP32 TX2) |
| 5 Touch (WAKEUP) | blue | not connected |
| 6 3.3VT (touch power) | | not connected |

- The UART lines are 3.3V-level, so connect them directly (no level shifter).
- **TX goes to RX** (crossed). If `Fingerprint NOT FOUND`, swap the two data wires first.
- Wire colours vary by batch. Trust the pin numbers/labels on the module or its datasheet.
- Baud rate: 57600 (factory default).
- Current: ~50 mA, up to ~150 mA while scanning (the LED inside lights up).

### 3.2 16x2 LCD with I2C backpack (PCF8574)

| Backpack pin | Connect to |
|---|---|
| GND | GND |
| VCC | **5V rail** (backlight needs 5V) |
| SDA | **GPIO21** |
| SCL | **GPIO22** |

- Blank screen or white boxes → turn the **blue contrast potentiometer** on the backpack.
- Address: `0x27` (PCF8574T) or `0x3F` (PCF8574AT). Run serial command `i2c` to find it.
- The backpack's own pull-ups go to 5V. ESP32 inputs tolerate this in practice. For a strictly
  3.3V bus, remove the two 4.7k pull-up resistors on the backpack or use a level shifter.

### 3.3 4x4 membrane keypad
Hold the keypad face up. The 8 ribbon pins, left to right, are usually **R1 R2 R3 R4 C1 C2 C3 C4**.
```
  Keypad pin:   1     2     3     4     5     6     7     8
  Signal:      R1    R2    R3    R4    C1    C2    C3    C4
  ESP32 GPIO:  32    33    25    26    27    14    12    13
```
- **Only the 8 wires. No resistors.** The firmware turns on the ESP32's internal pull-ups on the rows.
- These 8 GPIOs sit side by side on the left header (D32, D33, D25, D26, D27, D14, D12, D13),
  so the ribbon plugs straight in.
- **Don't press a key while powering on.** GPIO12 is a boot pin.
- Test with serial command `keyraw`: idle rows must read `1111`, and every key press prints its row
  and column. If keys come out wrong, your keypad's ribbon order differs (some are C4..C1 R4..R1).
  Flip the connector or edit `ROW_PINS` / `COL_PINS`.
- **Old wiring warning:** the earlier design used GPIO 36/39/34/35 for the rows. Those pins have no
  internal pull-ups, so the keypad does **not** work there without four 10 kΩ resistors. Use the new pins.

```
Key layout          Function in this project
 1  2  3  A          0-6  type UID      A  clear
 4  5  6  B          *    backspace     B  unused
 7  8  9  C          #    submit        D  cancel check
 *  0  #  D          row 7 8 9 C is switched off (UIDs use only 0-6)
```

### 3.4 LEDs (6×)
Each LED: `GPIO ──[220 Ω]──►|── GND` (long leg = anode toward the resistor/GPIO, short leg = cathode to GND).

| LED | Colour | GPIO | Lights when |
|---|---|---|---|
| L1 UID | blue/yellow | 23 | UID accepted |
| L2 Finger | blue/yellow | 19 | fingerprint matched |
| L3 Face | blue/yellow | 18 | face matched |
| L4 QR | blue/yellow | 25 | QR verified |
| Granted | green | 2 | ACCESS GRANTED (on-board blue LED also lights) |
| Denied | red | 15 | ACCESS DENIED; slow blink = server offline |

Current per LED at 3.3V with 220 Ω ≈ (3.3 − 2.0) / 220 ≈ **6 mA** (safe; ESP32 GPIO max ~20-40 mA).

### 3.5 Buzzer
**Option A: bare 5V active buzzer + transistor (recommended):**
```
GPIO5  ──[1 kΩ]── Base   (BC547: flat side facing you → C B E)
                  Collector ── Buzzer (−)
                  Emitter ──── GND
5V ──────────────────────────── Buzzer (+)
```
The transistor lets the 3.3V GPIO switch the 5V/30 mA buzzer at full volume.

**Option B: 3-pin buzzer module (VCC, I/O, GND):** VCC → 5V, GND → GND, I/O → GPIO5.
(For a module with a *low-level trigger*, invert `beep()` in the sketch.)

Use an **active** buzzer (it has an internal oscillator and beeps on DC). A passive buzzer will only click.

### 3.6 SG90 servo (gate barrier)

| Servo wire | Connect to |
|---|---|
| Brown | GND |
| Red | **5V rail** (NOT ESP32 3V3/VIN pin) |
| Orange | **GPIO16** |

- Put a **470 µF capacitor** across 5V-GND close to the servo (long leg to +5V).
  Servo start-up current (up to ~700 mA) otherwise causes ESP32 brown-out resets.
- Closed = 0°, open = 90°. Change `SERVO_CLOSED/SERVO_OPEN` in the sketch to suit your barrier arm.
- Attach a lightweight arm (ice-cream stick / cardboard) to the horn.

### 3.7 ESP32-CAM (QR scanner)

| ESP32-CAM pin | Connect to |
|---|---|
| 5V | 5V supply (separate adapter recommended) |
| GND | GND (common with everything) |
| all other pins | not used in normal operation |

- Add **100 µF** across 5V-GND near the module (Wi-Fi + camera current spikes up to ~310 mA).
- Do **not** power it from the 3.3V pin, and avoid long thin wires: most "camera init failed" and
  "brownout detector triggered" errors come from weak power.
- Mount it facing the person, **10-20 cm** from where the QR pass is held, in even light.

**Uploading with FTDI (USB-TTL, set to 5V):**
```
FTDI 5V  ── ESP32-CAM 5V
FTDI GND ── ESP32-CAM GND
FTDI TX  ── ESP32-CAM U0R (GPIO3)
FTDI RX  ── ESP32-CAM U0T (GPIO1)
ESP32-CAM GPIO0 ── GND        ← ONLY while uploading
```
Upload → remove the GPIO0-GND link → press RST → open Serial Monitor (115200).
With the **ESP32-CAM-MB** board, just plug it on and use USB.

---

## 4. Power design

### 4.1 Power tree
```
 230V AC
   │
 [5V 2A adapter #1] ──► MB102 (jumper on 5V) ──► 5V RAIL ──┬── ESP32 DevKit VIN
                                                           ├── R307S VCC
                                                           ├── LCD VCC
                                                           ├── Buzzer +
                                                           └── Servo red  (+470 µF)
                                        GND RAIL ──────────┴── all grounds ──┐
                                                                             │
 [5V 2A adapter #2] ──► ESP32-CAM 5V (+100 µF) ── GND ───────────────────────┘ (common ground)

```
During development the DevKit can be powered from the laptop USB, **but** the servo must still be
on the external 5V rail, with the grounds joined.

### 4.2 Current budget

| Load | Typical | Peak |
|---|---|---|
| ESP32 DevKit (Wi-Fi active) | 120 mA | 240 mA |
| R307S | 50 mA | 150 mA |
| LCD + backlight | 30 mA | 60 mA |
| 3 LEDs (yellow, green, red) | 12 mA | 18 mA |
| Buzzer | 30 mA | 30 mA |
| SG90 servo | 10 mA | 700 mA |
| **Main 5V rail total** | **~0.3 A** | **~1.2 A** |
| ESP32-CAM (own supply) | 180 mA | 310 mA |

A 5V **2A** adapter gives a safe margin. The MB102 regulator path is rated ~700 mA, so if the servo
causes resets, feed the servo directly from the adapter's 5V (bypassing the MB102 regulator) with the 470 µF capacitor.

### 4.3 Decoupling

| Where | Capacitor |
|---|---|
| Servo 5V-GND | 470 µF electrolytic |
| ESP32-CAM 5V-GND | 100 µF electrolytic (+ 0.1 µF ceramic optional) |
| Breadboard 5V rail | 100 µF (optional) |

---

## 5. Complete connection table (one place)

| From | To | Wire |
|---|---|---|
| Adapter #1 | MB102 barrel jack | DC |
| MB102 5V | Breadboard + rail | red |
| MB102 GND | Breadboard − rail | black |
| + rail | ESP32 VIN | red |
| − rail | ESP32 GND | black |
| + rail / − rail | R307S VCC / GND | red / black |
| R307S TX | ESP32 GPIO35 | yellow |
| R307S RX | ESP32 GPIO17 | white |
| + rail / − rail | LCD VCC / GND | red / black |
| LCD SDA / SCL | GPIO21 / GPIO22 | blue / green |
| Keypad 1-4 (R1-R4) | GPIO32, 33, 4, 26 | ribbon |
| Keypad 5-8 (C1-C4) | GPIO27, 14, 12, 13 | ribbon |
| GPIO23 | 220 Ω → yellow anode | |
| GPIO2 / GPIO15 | 220 Ω → green / red anode | |
| all LED cathodes | − rail | black |
| GPIO5 | 1 kΩ → BC547 base | |
| BC547 collector / emitter | buzzer − / − rail | |
| + rail | buzzer + | red |
| + rail / − rail | servo red / brown (+470 µF) | |
| GPIO16 | servo orange | orange |
| Adapter #2 5V / GND | ESP32-CAM 5V / GND (+100 µF) | |
| ESP32-CAM GND | − rail | black (**common ground**) |

---

## 6. Assembly order (test as you go)

| Step | Connect | Test (Serial Monitor 115200) | Expected |
|---|---|---|---|
| 1 | ESP32 only, USB | upload sketch | boot log, `[WIFI] connected` |
| 2 | LCD | `i2c` | `I2C device at 0x27`, LCD shows text |
| 3 | 3 LEDs + resistors | `leds` | all 3 on, then yellow, green, red alone |
| 4 | Buzzer + transistor | `test` | beep |
| 5 | Servo + 5V rail + 470 µF | `test` | arm swings open/closed, no reset |
| 6 | Keypad (8 wires, no resistors) | `keyraw` | rows `1111`, each key prints its row/column |
| 7 | R307S | `fp` | `Sensor OK, N templates stored` |
| 8 | ESP32-CAM | own Serial Monitor | `Ready...`, website Hardware page: ONLINE |
| 9 | Full system | website enroll + checkpoint | ACCESS GRANTED |

## 7. Common wiring mistakes

| Symptom | Likely mistake |
|---|---|
| ESP32 resets when servo moves / "Brownout detector" | servo on ESP32 power, no capacitor, no common ground |
| Board won't boot / won't upload | something holding GPIO0/2/12/15 at wrong level (not used here, so re-check wiring) |
| Keypad dead / random keys | ribbon on old pins (36/39/34/35) or shifted by one pin; run `keyraw` |
| One LED never lights | LED reversed (long leg must face the GPIO side) |
| LCD backlight on but no text | contrast pot / wrong I2C address |
| Fingerprint not found | TX/RX not crossed; sensor on 3.3V instead of 5V |
| ESP32-CAM "camera init failed" | weak 5V, ribbon not latched, wrong board selected |
| Everything works on USB but not on adapter | grounds not joined between supplies |
