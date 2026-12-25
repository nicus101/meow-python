# Meow-Python 🐾

A beginner-friendly **CircuitPython** interactive cat companion for the **ESP32-S3 N16R8**!

Because it runs on **CircuitPython** with **zero external `.mpy` libraries**, the ESP32-S3 shows up as a **`CIRCUITPY` USB flash drive** — just drag the files from `src/` onto the drive, open `code.py` in any text editor, hit **Save**, and it reloads instantly.

### Features
- **1.9" ST7789 SPI TFT display** (170×320, landscape `320×170`) using built-in `displayio` / `BusDisplay` and a tiny built-in 5×7 font.
- **3 built-in capacitive touch pins** (`GPIO 1` = Pet/Cuddle, `GPIO 5` = Switch View/Cycle Mood, `GPIO 8` = PC Lock ON/OFF & BLE Pair) — touch the header pins directly with your finger!
- **Built-in `BOOT` button** (`GPIO 0`) supporting short, double, and long press gestures (plus optional external `AUX` button on `GPIO 6`).
- **Built-in WS2812 RGB LED** synced to the cat's mood, plus selectable ambient aura effects (`Mood Sync`, `Rainbow`, `Warm Candle`, `Ocean Breathe`, `LED Off`).
- **Wi-Fi RSSI + BLE Presence Radar** (`BOTH`, `WIFI`, or `BLE` mode!) with a live scrolling RSSI waveform, nearby BLE device proximity (`CLOSE` / `NEAR` / `FAR`), and automatic curious cat reactions when movement is detected.
- **BLE Phone Proximity PC Locker** (Windows & Linux): pair your phone using **`GPIO 8`**, and if your phone disconnects for **10 seconds**, the cat falls asleep showing **`Zzz`** and `pc/pc_locker.py` locks your PC screen (or logs off with `--action logoff`)!

> **Why isn't the `RST` button used?**
> On ESP32-S3 boards, `RST` (`EN`) is physically hardwired to `CHIP_PU` (hardware reset). Pressing it always reboots the chip immediately, so code cannot read it as a regular button.

---

## Hardware Wiring (ESP32-S3 N16R8)

> **Reserved N16R8 pins — DO NOT USE:**
> `GPIO 26–32` (Flash), `GPIO 33–37` (Octal PSRAM), `GPIO 19–20` (USB / `CIRCUITPY`), `GPIO 3 / 45 / 46` (Strapping), `GPIO 43–44` (UART0).

| Peripheral | Signal | ESP32-S3 GPIO | Notes |
| :--- | :--- | :--- | :--- |
| **1.9" ST7789 TFT** | `VCC` | `3V3` | 3.3 V power & logic |
| **1.9" ST7789 TFT** | `GND` | `GND` | Common ground |
| **1.9" ST7789 TFT** | `SCL` / `CLK` | `GPIO 12` | SPI clock |
| **1.9" ST7789 TFT** | `SDA` / `MOSI` | `GPIO 11` | SPI data |
| **1.9" ST7789 TFT** | `CS` | `GPIO 10` | Chip select (set `None` if module has no CS) |
| **1.9" ST7789 TFT** | `DC` / `RS` | `GPIO 13` | Data / Command |
| **1.9" ST7789 TFT** | `RES` / `RST` | `GPIO 14` | Display reset |
| **1.9" ST7789 TFT** | `BLK` / `BL` | `GPIO 9` | Backlight brightness (optional; or tie to `3V3`) |
| **Touch: Pet** | `TOUCH1` | `GPIO 1` | Touch pin directly (or short wire / foil pad) |
| **Touch: Nav** | `TOUCH5` | `GPIO 5` | Touch pin directly (or short wire / foil pad) |
| **Touch: PC Lock** | `TOUCH8` | `GPIO 8` | Short touch = ON/OFF, hold = BLE pair |
| **Built-in Button** | `BOOT` | `GPIO 0` | Onboard, active-LOW (internal pull-up) |
| **Optional 2nd Button** | `AUX` | `None` *(e.g. `GPIO 6`)* | Tactile switch between GPIO & `GND` |
| **Built-in RGB LED** | `WS2812` | `GPIO 48` *(or `38`)* | Built-in `neopixel_write` |

---

## Controls

| Action | Capacitive Touch | `BOOT` Button | Optional `AUX` (`GPIO 6`) |
| :--- | :--- | :--- | :--- |
| **Interact** (Pet / Treat / Next LED FX / Radar Mode) | `GPIO 1` short touch | Short press | — |
| **Cuddle** (extra hearts) / Recalibrate Radar | `GPIO 1` long touch | — | — |
| **Switch View** (`Face` → `Stats` → `RGB Aura` → `Radar` → `Lock`) | `GPIO 5` short touch | Double press* | Short press |
| **PC Lock Guard ON/OFF** | `GPIO 8` short touch | — | — |
| **BLE Phone Pairing Mode** (60 s) | `GPIO 8` long touch | — | — |
| **Cycle Mood Manually** | `GPIO 5` long touch | — | Long press |
| **Sleep / Wake** (dims backlight + nightlight LED) | — | Long press | — |

*\*When `BTN_AUX_PIN` is set in `src/config.py`, double-click detection on `BOOT` disables automatically so single presses feel instantaneous.*

---

## Installing CircuitPython & Running Meow-Python

### 1. Flash CircuitPython to your ESP32-S3 N16R8
1. Connect via the board's native **`USB`** port (not `UART`).
2. Download the latest stable **`.bin`** firmware for **`YD-ESP32-S3 N16R8`** (or **`ESP32-S3-DevKitC-1-N8R8`**) from:
   - <https://circuitpython.org/board/yd_esp32_s3_n16r8/>
3. Put the board in bootloader mode (**hold `BOOT`**, tap `RST`, **release `BOOT`**) and flash:
   ```powershell
   python -m esptool --chip esp32s3 --port COMx erase-flash
   python -m esptool --chip esp32s3 --port COMx --baud 460800 write-flash 0 adafruit-circuitpython-*.bin
   ```
4. Tap **`RST`** (or unplug & replug). A USB drive named **`CIRCUITPY`** will appear!

### 2. Copy the code onto `CIRCUITPY`
Drag-and-drop **all `.py` files inside `src/`** directly onto the root of the **`CIRCUITPY`** drive (no `lib/` folder needed!):
```text
CIRCUITPY/
├── code.py       # Entrypoint (auto-runs on boot & on Save!)
├── config.py     # Pinout, display offsets, RGB pin, touch tuning
├── st7789.py     # Zero-dependency displayio + BusDisplay ST7789 driver
├── buttons.py    # Wrap-safe debounced BOOT / AUX button gestures
├── touch.py      # Auto-calibrating ESP32-S3 rising-value TouchIn driver
├── inputs.py     # Unified InputManager (Touch + BOOT + optional AUX)
├── rgb_led.py    # Non-blocking WS2812 RGB LED effects (neopixel_write)
├── pet.py        # MeowPet state machine (moods, blinking, petting, sleep)
├── ui.py         # 320x170 renderer for Splash, Face, Stats, RGB Aura, and Radar
├── radar.py      # Non-blocking Wi-Fi RSSI motion + BLE proximity radar
├── ble_lock.py   # Bonded BLE phone proximity PC locker (uses _bleio + NVM)
└── settings.toml.example  # Rename to settings.toml for Wi-Fi radar credentials
```

### BLE Phone Proximity PC Locker (`GPIO 8` + `pc/pc_locker.py`)
1. **Pair your phone:** Hold **`GPIO 8` (`T8`)** — the screen opens `PC LOCK` and pulses blue as **`Meow-S3 Lock`**. Open Bluetooth settings on your phone and pair with `Meow-S3 Lock`.
2. **Toggle ON/OFF:** Tap **`GPIO 8` (`T8`)** anytime to arm or disarm the guard. While armed, BLE Radar scanning pauses cleanly so the lock link has full priority (Wi-Fi Radar continues normally).
3. **Run the PC script (Windows or Linux):**
   ```powershell
   pip install pyserial
   python pc/pc_locker.py --notify-only  # Show info/popup only (never locks!)
   python pc/pc_locker.py --dry-run      # Log triggers in console only
   python pc/pc_locker.py                # Locks screen when phone leaves
   ```
   Optional flags:
   - `--notify-only` (or `--action notify`) — show a timestamped console message + OS notification popup without locking the screen.
   - `--no-popup` — in notify mode, print to console only (great for SSH/headless terminals).
   - `--action logoff` — sign out completely instead of locking the screen.
   - `--lock-on-unplug` — also trigger the action if the ESP32-S3 is unplugged while armed.
   - `--port COM8` (or `/dev/ttyACM0` on Linux) — override auto-detection.
4. **Disconnect behavior:** When your paired phone disconnects, the cat immediately falls asleep showing **`Zzz`** with a **10-second `LOCK 10S!` countdown** (cancels automatically if you reconnect in time), then locks the PC and dims the backlight!

### Optional: Enable Wi-Fi RSSI Radar (`settings.toml`)
BLE proximity radar works **out of the box with no setup**. To also enable the live Wi-Fi RSSI waveform, rename `settings.toml.example` to `settings.toml` on your **`CIRCUITPY`** drive and fill in your Wi-Fi name and password:
```toml
CIRCUITPY_WIFI_SSID = "YourWiFiName"
CIRCUITPY_WIFI_PASSWORD = "YourWiFiPassword"
```
You can switch between **`BOTH`**, **`WIFI`**, and **`BLE`** modes live on the **Radar** screen by touching **`T1`** or pressing **`BOOT`**!

> **Educational note — Wi-Fi RSSI vs CSI & BLE Position:**
> - Stock CircuitPython exposes scalar **Wi-Fi RSSI** (signal strength in dBm), not raw low-level **CSI** (64-subcarrier amplitude/phase, which requires custom C/ESP-IDF firmware). RSSI clearly reveals moving near the antenna or crossing the router path on the live graph.
> - A single ESP32-S3 antenna estimates **BLE proximity** (`CLOSE` / `NEAR` / `FAR`), not 2D `(X, Y)` room position. For true `(X, Y)` tracking in CircuitPython, pair it with an inexpensive UART **LD2450 24 GHz mmWave** sensor.

Edit any file directly on `CIRCUITPY` and save — CircuitPython automatically restarts `code.py`! To see `print()` diagnostics and errors, open the serial console in **Thonny**, **Mu Editor**, or **VS Code** at `115200` baud.

---

## Running Host-Side Unit Tests

You can test the driver setup, button gestures, ESP32-S3 capacitive touch calibration, RGB LED output, and all UI screens on your PC:

```powershell
python -m unittest discover -s tests -v
```

---

## Troubleshooting

- **Onboard RGB LED doesn't light up:**
  Some ESP32-S3-DevKitC-1 v1.1+ boards and clones wire the WS2812 LED to **`GPIO 38`** instead of **`GPIO 48`** (some also have an `RGB` solder jumper pad next to the LED). Change `RGB_LED_PIN = 38` in `config.py`. If red and green appear swapped, change `RGB_ORDER = "RGB"`.
- **Colors look inverted (negative):**
  Set `TFT_INVERSION = False` in `config.py`. If red and blue are swapped, set `TFT_BGR = True`.
- **Thin garbled strip along an edge of the display:**
  Your panel may be `172×320` instead of `170×320`. Try `TFT_COLSTART = 34` in `config.py`.
- **Blank screen on a module without a `CS` pin:**
  Set `TFT_CS_PIN = None` in `config.py`.
- **Touch pins trigger too easily or not at all:**
  Open the **`Stats`** view (or serial console on boot) to see the live `T1` / `T5` / `T8` raw values, baselines, and trigger thresholds. On ESP32-S3, `raw_value` **increases** when touched. Tune `TOUCH_PRESS_RATIO`, `TOUCH_RELEASE_RATIO`, or `TOUCH_MIN_DELTA` in `config.py`.
