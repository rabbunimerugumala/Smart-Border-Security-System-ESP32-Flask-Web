# Wi-Fi or Laptop Changed: What to Do

**The laptop IP is no longer needed.** Both ESP32 boards find the laptop by themselves:
at start-up they ask on the Wi-Fi "where is the server?" and the laptop running `START.bat`
answers (signed with the device key, so a fake server is ignored). If the laptop's IP changes
later, the boards notice and search again. No re-upload is needed for an IP change.

---

## Only the laptop changed (same Wi-Fi)
1. On the new laptop: copy the project folder (with the `instance` folder to keep enrolled people)
   and double-click **`SETUP.bat`** once.
2. Double-click **`START.bat`**. Click **Allow** when Windows Firewall asks
   (tick **both** Private and Public).
3. Restart both ESP32 boards (press EN / RST). **Nothing to upload.**

## Only the IP changed (hotspot restarted, laptop reconnected)
Nothing to do. The boards find the laptop again within a few seconds.

## The Wi-Fi changed (new network name or password)
The Wi-Fi name and password are the only things to change. At the top of **both** files:
```cpp
const char* WIFI_SSID  = "new-wifi-name";
const char* WIFI_PASS  = "new-wifi-password";
const char* SERVER_URL = "";      // keep it empty = find the laptop automatically
```
- `firmware/esp32_main_controller/esp32_main_controller.ino`  (Board: ESP32 Dev Module)
- `firmware/esp32_cam_qr/esp32_cam_qr.ino`  (Board: AI Thinker ESP32-CAM)

Upload both boards. Connect the laptop to the same Wi-Fi and run `START.bat`.

---

## Check it worked
- Serial Monitor (115200): `[WIFI] connected`, then `[NET] laptop found: http://...:5000`
- LCD: `Enter UID + #` (not `Finding laptop`)
- Website **Hardware** page: ESP32 Controller and ESP32-CAM show **ONLINE**.

## If the board says "laptop not found"
| Check | Why |
|---|---|
| `START.bat` window is open | the laptop only answers while the website runs |
| Laptop and boards on the **same Wi-Fi** | the question is only sent inside one network |
| Firewall: Python allowed on **Public and Private** | Windows blocks the answer otherwise. Fix: Windows Security → Firewall → *Allow an app* → tick both boxes for Python |
| Wi-Fi is **2.4 GHz** | ESP32 cannot join 5 GHz. On a phone hotspot turn on "Maximize compatibility" |
| College / office Wi-Fi | some networks block devices from talking to each other. Use a phone hotspot |

**Last resort (fixed address):** find the laptop IP (`START.bat` shows *Laptop address*, or run
`ipconfig` → Wi-Fi → IPv4) and put it in both files:
`const char* SERVER_URL = "http://192.168.1.20:5000";` Then upload. This turns automatic search off.
