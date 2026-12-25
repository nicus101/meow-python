"""Hardware configuration and UX tuning for Meow-Python (CircuitPython).

Target board: ESP32-S3 N16R8 (16 MB Flash, 8 MB Octal PSRAM).
Uses ONLY built-in CircuitPython modules (no external .mpy libraries needed),
so learners can copy these .py files straight onto the CIRCUITPY USB drive.

IMPORTANT N16R8 pin restrictions:
- GPIO 26..32: SPI flash (reserved)
- GPIO 33..37: Octal PSRAM (reserved on R8 variants)
- GPIO 19..20: Native USB D-/D+ (CIRCUITPY drive & REPL)
- GPIO 3, 45, 46: Strapping pins
- GPIO 43..44: UART0 TX/RX
"""

import board
import microcontroller


def gpio(num):
    """Resolve an integer GPIO number to a CircuitPython Pin object."""
    if num is None:
        return None
    for prefix in ("IO", "GPIO", "D"):
        pin_obj = getattr(board, "{}{}".format(prefix, num), None)
        if pin_obj is not None:
            return pin_obj
    return getattr(microcontroller.pin, "GPIO{}".format(num))


# ---------------------------------------------------------------------------
# 1.9" ST7789 SPI TFT display (170x320 native, landscape 320x170 by default)
# ---------------------------------------------------------------------------
TFT_BAUDRATE = 40_000_000
TFT_SPI_POLARITY = 0    # Use polarity=1, phase=1 (SPI Mode 3) for CS-less modules
TFT_SPI_PHASE = 0

TFT_SCK_PIN = 12        # SCL / CLK
TFT_MOSI_PIN = 11       # SDA / DIN
TFT_CS_PIN = 10         # Set to None if your module has no CS pin
TFT_DC_PIN = 13         # DC / RS
TFT_RST_PIN = 14        # RES / RST (set to None if tied to EN/3V3)
TFT_BL_PIN = 9          # BLK / LED PWM backlight (set to None if tied to 3V3)

TFT_WIDTH = 320
TFT_HEIGHT = 170
TFT_ROTATION = 90       # 0/180 = portrait, 90/270 = landscape (320x170)
TFT_COLSTART = 35       # 1.9" 170px side centered in ST7789 240px RAM: (240-170)//2
TFT_ROWSTART = 0        # For 172x320 panels, try TFT_COLSTART = 34
TFT_INVERSION = True    # Most IPS ST7789 panels require INVON (True)
TFT_BGR = False         # Set True if red and blue channels are swapped

BL_ACTIVE = 1.0         # Active backlight brightness (0.0..1.0)
BL_SLEEP = 0.12         # Dimmed backlight brightness while sleeping (0.0..1.0)

# ---------------------------------------------------------------------------
# Built-in BOOT button + optional external AUX button
# ---------------------------------------------------------------------------
BTN_BOOT_PIN = 0        # Onboard BOOT button (active LOW, internal pull-up)
BTN_AUX_PIN = None      # Optional 2nd tactile button between GPIO & GND (e.g. 6)

# ---------------------------------------------------------------------------
# Capacitive touch pins (ESP32-S3 TOUCH1..TOUCH14 are GPIO 1..14)
# NOTE: On ESP32-S3, TouchIn.raw_value INCREASES when touched!
# ---------------------------------------------------------------------------
TOUCH_PET_PIN = 1       # TOUCH1: short touch = pet/interact, long = cuddle
TOUCH_NAV_PIN = 5       # TOUCH5: short touch = switch view, long = cycle mood
TOUCH_LOCK_PIN = 8      # TOUCH8: short touch = lock guard ON/OFF, long = BLE pair
TOUCH_CALIBRATION_SAMPLES = 12
TOUCH_PRESS_RATIO = 1.20
TOUCH_RELEASE_RATIO = 1.08
TOUCH_MIN_DELTA = 1000

# ---------------------------------------------------------------------------
# Built-in WS2812 RGB LED (NeoPixel)
# ---------------------------------------------------------------------------
RGB_LED_PIN = 48        # DevKitC-1 v1.0 & most N16R8 boards; try 38 on v1.1+/clones
RGB_ORDER = "GRB"       # Most WS2812B LEDs use "GRB"; switch to "RGB" if swapped
RGB_BRIGHTNESS = 0.15   # Global brightness cap (0.0..1.0; 60% of previous 0.25)

# ---------------------------------------------------------------------------
# Wi-Fi RSSI + BLE Proximity Presence Radar
# ---------------------------------------------------------------------------
# RADAR_MODE can be "both", "wifi", "ble", or "off".
# On the Radar screen, press T1/BOOT to cycle modes live!
RADAR_MODE = "both"
WIFI_SSID = None        # Optional fallback; preferred: settings.toml on CIRCUITPY
WIFI_PASSWORD = None
WIFI_SAMPLE_MS = 150    # RSSI polling interval (~6.7 Hz)
WIFI_HISTORY_LEN = 48   # Points displayed in the live waveform graph
WIFI_MOTION_DB = 2.5    # Instant dB deviation from baseline to trigger motion
WIFI_ACTIVITY_DB = 1.8  # Short-window mean dB deviation to trigger motion
BLE_SCAN_INTERVAL_MS = 1800
BLE_SCAN_TIMEOUT_S = 0.18
BLE_TTL_MS = 6000       # Forget BLE devices not seen within this window
BLE_CLOSE_RSSI = -62    # dBm threshold for CLOSE zone
BLE_NEAR_RSSI = -78     # dBm threshold for NEAR vs FAR zone
BLE_APPROACH_DB = 6     # dB jump indicating an approaching device
RADAR_HOLD_MS = 2500
RADAR_REACT_COOLDOWN_MS = 6000

# ---------------------------------------------------------------------------
# BLE Phone Proximity PC Locker (paired with pc/pc_locker.py on Windows/Linux)
# ---------------------------------------------------------------------------
LOCK_DEVICE_NAME = "Meow-S3 Lock"
LOCK_PAIR_TIMEOUT_S = 60    # Pairing window duration when holding T8
LOCK_GRACE_S = 10           # Countdown before sending @MEOW_LOCK LOCK
LOCK_ENABLED_DEFAULT = False
LOCK_HEARTBEAT_MS = 5000

# ---------------------------------------------------------------------------
# Interaction & loop timing
# ---------------------------------------------------------------------------
DEBOUNCE_MS = 30
DOUBLE_CLICK_MS = 280
LONG_PRESS_MS = 700
TARGET_FPS = 20
SPLASH_MS = 1200
