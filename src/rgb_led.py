"""Non-blocking WS2812 RGB LED controller using CircuitPython neopixel_write.

Uses only built-in core modules (no external neopixel.mpy required).
"""

import math
import digitalio
import neopixel_write
from config import gpio


MODE_IDS = ("mood_sync", "rainbow", "candle", "ocean", "off")
MODE_LABELS = {
    "mood_sync": "Mood Sync",
    "rainbow": "Rainbow",
    "candle": "Warm Candle",
    "ocean": "Ocean Breathe",
    "off": "LED Off",
}

MOOD_COLORS = {
    "happy": (0, 235, 95),     # vivid emerald mint
    "purring": (255, 0, 130),  # rich neon magenta-pink
    "playful": (0, 190, 255),  # electric cyan
    "curious": (0, 60, 255),   # deep sapphire blue
    "grumpy": (255, 0, 15),    # pure crimson red
    "sleeping": (100, 0, 255), # deep violet
}


def hsv_to_rgb(h, s, v):
    """Convert HSV (h in 0..360, s/v in 0..1) to 8-bit (r, g, b)."""
    h = h % 360.0
    c = v * s
    x = c * (1.0 - abs((h / 60.0) % 2.0 - 1.0))
    m = v - c
    if h < 60:
        rp, gp, bp = c, x, 0.0
    elif h < 120:
        rp, gp, bp = x, c, 0.0
    elif h < 180:
        rp, gp, bp = 0.0, c, x
    elif h < 240:
        rp, gp, bp = 0.0, x, c
    elif h < 300:
        rp, gp, bp = x, 0.0, c
    else:
        rp, gp, bp = c, 0.0, x
    return (
        int(max(0, min(255, round((rp + m) * 255.0)))),
        int(max(0, min(255, round((gp + m) * 255.0)))),
        int(max(0, min(255, round((bp + m) * 255.0)))),
    )


class RgbLedController:
    """Drives the onboard WS2812 LED with mood-synced & ambient aura effects."""

    def __init__(self, pin_or_num, order="GRB", brightness=0.25):
        self.pin_num = pin_or_num
        self.order = order.upper()
        self.brightness = max(0.0, min(1.0, float(brightness)))
        self._mode_idx = 0
        self._current_rgb = (0, 0, 0)
        self._last_written = None
        self._buf = bytearray(3)
        self._pin = None

        if pin_or_num is not None:
            resolved = gpio(pin_or_num) if isinstance(pin_or_num, int) else pin_or_num
            self._pin = digitalio.DigitalInOut(resolved)
            self._pin.direction = digitalio.Direction.OUTPUT
            self.off()

    @property
    def mode(self):
        return MODE_IDS[self._mode_idx]

    def mode_name(self):
        return MODE_LABELS[self.mode]

    def next_mode(self):
        self._mode_idx = (self._mode_idx + 1) % len(MODE_IDS)
        return self.mode

    def current_rgb(self):
        """Return unscaled display-friendly (r, g, b) matching the live LED hue."""
        return self._current_rgb

    def _pack_color(self, r, g, b):
        sr = int(r * self.brightness)
        sg = int(g * self.brightness)
        sb = int(b * self.brightness)
        if self.order == "RGB":
            return (sr, sg, sb)
        return (sg, sr, sb)

    def _write_raw(self, rgb):
        self._current_rgb = rgb
        if self._pin is None:
            return
        packed = self._pack_color(rgb[0], rgb[1], rgb[2])
        if packed != self._last_written:
            self._buf[0] = packed[0]
            self._buf[1] = packed[1]
            self._buf[2] = packed[2]
            neopixel_write.neopixel_write(self._pin, self._buf)
            self._last_written = packed

    def off(self):
        self._last_written = None
        self._write_raw((0, 0, 0))

    def update(self, now_ms, mood="happy", pulse_active=False):
        """Compute and output the LED color for the given timestamp and mood."""
        mode = self.mode
        if mode == "off":
            self._write_raw((0, 0, 0))
            return self._current_rgb

        t = (now_ms % 600000) / 1000.0

        if mode == "mood_sync":
            base = MOOD_COLORS.get(mood, MOOD_COLORS["happy"])
            if pulse_active:
                factor = 0.65 + 0.35 * math.sin(t * 10.0)
            elif mood == "sleeping":
                factor = 0.14 + 0.18 * (0.5 + 0.5 * math.sin(t * 1.1))
            elif mood == "purring":
                factor = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 5.2))
            elif mood == "playful":
                factor = 0.60 + 0.40 * (0.5 + 0.5 * math.sin(t * 3.8))
            elif mood == "grumpy":
                factor = 0.35 + 0.55 * (0.5 + 0.5 * math.sin(t * 1.8))
            else:
                factor = 0.50 + 0.35 * (0.5 + 0.5 * math.sin(t * 2.0))
            rgb = (
                int(min(255, base[0] * factor)),
                int(min(255, base[1] * factor)),
                int(min(255, base[2] * factor)),
            )
        elif mode == "rainbow":
            hue = (t * 45.0) % 360.0
            rgb = hsv_to_rgb(hue, 1.0, 1.0)
        elif mode == "candle":
            flicker = (
                0.78
                + 0.12 * math.sin(t * 7.3)
                + 0.06 * math.sin(t * 19.1)
                + 0.04 * math.cos(t * 31.7)
            )
            flicker = max(0.35, min(1.0, flicker))
            rgb = (
                int(255 * flicker),
                int(24 * flicker),
                0,
            )
        elif mode == "ocean":
            wave = 0.5 + 0.5 * math.sin(t * 1.6)
            hue = 180.0 + 50.0 * wave
            val = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(t * 1.1 + 0.7))
            rgb = hsv_to_rgb(hue, 1.0, val)
        else:
            rgb = (0, 0, 0)

        self._write_raw(rgb)
        return self._current_rgb

    def deinit(self):
        if self._pin is not None:
            self.off()
            self._pin.deinit()
            self._pin = None
