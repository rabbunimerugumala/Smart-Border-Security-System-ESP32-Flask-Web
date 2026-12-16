# ESP32QRCodeReader (bundled copy)

Source: **RuiSantosdotme fork**, https://github.com/RuiSantosdotme/ESP32QRCodeReader
(master, commit `dcd2fb0`), itself a fork of https://github.com/alvarowolfx/ESP32QRCodeReader
by Alvaro Viebrantz. MIT License, see LICENSE.md.

Why this copy is shipped with the project:
- It's the version tested with this project (ESP32 core 4.0.0). The original v1.1.0 release does not
  compile here (headers in `include/`, `ps_malloc` in `quirc/decode.c`) and arduino-cli refuses to
  install it, so `install_arduino_libraries.bat` copies this folder instead of downloading.

Changes made for this project in `src/ESP32QRCodeReader.cpp` (marked `[patched]`):
- The decoded QR text is copied into a 1024-byte buffer, but a QR code can hold up to 8896 bytes.
  An oversized QR is now rejected instead of overflowing the buffer and crashing the ESP32-CAM.
- The error-message copy and the camera frame copy are also bounded to their buffer sizes.

Changes in `src/quirc/identify.c` (marked `[patched]`, same checks as current upstream quirc):
- `measure_timing_pattern()` rejects QR versions outside 1..40, so a crafted image can't produce a
  grid larger than `cell_bitmap[]`.
- `quirc_extract()` fixes an off-by-one index check (`>=` instead of `>`) and refuses grids that don't
  fit `cell_bitmap[]`.
Our passes are about 19 characters, so normal scanning is unchanged.
