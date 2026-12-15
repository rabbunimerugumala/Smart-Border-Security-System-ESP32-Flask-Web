# Wi-Fi or Laptop Changed: What to Do

The ESP32 boards talk to the laptop using the **laptop's IP address**.
When the Wi-Fi or the laptop changes, you update **3 lines** in the ESP32 code and upload again.

---

## The 3 lines (top of both `.ino` files)

```cpp
const char* WIFI_SSID  = "test";                        // Wi-Fi name
const char* WIFI_PASS  = "your-password";               // Wi-Fi password
const char* SERVER_URL = "http://10.160.210.231:5000";  // laptop IP
```

The 2 files:
- `firmware/esp32_main_controller/esp32_main_controller.ino`
- `firmware/esp32_cam_qr/esp32_cam_qr.ino`

---

## How to get the laptop IP

First connect the laptop to the Wi-Fi the ESP32 will use. Then use any **one** way:

**Way 1: from the project (easiest)**
```bat
cd border_security_system
venv\Scripts\activate
python app.py
```
Copy this line:
```
  ESP32 SERVER_URL    : http://10.160.210.231:5000
```

**Way 2: from the website**
Open http://localhost:5000/hardware → copy **SERVER_URL**.

**Way 3: from Windows**
1. Press **Windows key**, type `cmd`, press Enter.
2. Type `ipconfig` and press Enter.
3. Find **Wireless LAN adapter Wi-Fi** → **IPv4 Address**, e.g. `10.160.210.231`.
4. Your `SERVER_URL` = `http://` + that IP + `:5000` → `http://10.160.210.231:5000`

> Use the **Wi-Fi** adapter's IPv4, not Ethernet or other adapters.

---

## Case 1: Only the Wi-Fi changed (same laptop)
1. Connect the **laptop** to the new Wi-Fi.
2. Get the laptop IP (see above).
3. In **both** `.ino` files change **all 3 lines**: `WIFI_SSID`, `WIFI_PASS`, `SERVER_URL`.
4. Upload both boards.

## Case 2: Only the laptop changed (same Wi-Fi)
1. On the new laptop: install Python 3.12, copy the `border_security_system` folder
   (with the `instance` folder to keep enrolled people), then:
   ```bat
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   python app.py
   ```
   Click **Allow** when Windows Firewall asks.
2. Get the new laptop's IP (see above).
3. In **both** `.ino` files change **only** `SERVER_URL`.
4. Upload both boards.

## Case 3: Wi-Fi and laptop both changed
Do **Case 2 step 1** (set up the laptop), then **Case 1** (all 3 lines + upload).

## Same Wi-Fi, same laptop, but it stopped working
The IP may have changed (phone hotspots do this). Get the IP again.
If it's different, change **only** `SERVER_URL` in both files and upload.

---

## Check it worked
- Serial Monitor (115200): `[WIFI] connected` and **no** `connection refused`.
- Website **Hardware** page: ESP32 Controller and ESP32-CAM show **ONLINE**.

## Remember
- ESP32 works only on **2.4 GHz** Wi-Fi. On a phone hotspot, turn on "Maximize compatibility" / 2.4 GHz.
- Keep `http://` at the start and `:5000` at the end of `SERVER_URL`.
- Upload problem? **Tools → Upload Speed → 115200**.
