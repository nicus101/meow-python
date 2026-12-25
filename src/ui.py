"""320x170 landscape UI renderer for Meow-Python (CircuitPython displayio)."""

import math
import config
from rgb_led import MOOD_COLORS
from st7789 import rgb_tuple_to_hex


# Fixed indexed palette slots (0..22) for displayio.Bitmap
IDX_BG = 0
IDX_CARD = 1
IDX_BORDER = 2
IDX_FUR = 3
IDX_FUR_DARK = 4
IDX_EAR_PINK = 5
IDX_EYE = 6
IDX_EYE_SHINE = 7
IDX_NOSE = 8
IDX_HEART = 9
IDX_BLUSH = 10
IDX_TEXT = 11
IDX_DIM = 12
IDX_ACCENT = 13
IDX_GOOD = 14
IDX_ENERGY = 15
IDX_WARN = 16
IDX_SLEEP = 17
IDX_RED = 18
IDX_GREEN = 19
IDX_BLUE = 20
IDX_HALO = 21    # Dynamically updated to match cat mood
IDX_SWATCH = 22  # Dynamically updated to match live RGB LED

_BASE_PALETTE = (
    (IDX_BG, 0x121422),
    (IDX_CARD, 0x1E2236),
    (IDX_BORDER, 0x40486E),
    (IDX_FUR, 0xF5E0C6),
    (IDX_FUR_DARK, 0xC6AA8A),
    (IDX_EAR_PINK, 0xFF94B0),
    (IDX_EYE, 0x181826),
    (IDX_EYE_SHINE, 0xFFFFFF),
    (IDX_NOSE, 0xFF7698),
    (IDX_HEART, 0xFF4E80),
    (IDX_BLUSH, 0xFF829B),
    (IDX_TEXT, 0xEBF0FF),
    (IDX_DIM, 0x919BB9),
    (IDX_ACCENT, 0x73D2FF),
    (IDX_GOOD, 0x55E696),
    (IDX_ENERGY, 0xFFCD50),
    (IDX_WARN, 0xFF784B),
    (IDX_SLEEP, 0x9187FF),
    (IDX_RED, 0xFF6E6E),
    (IDX_GREEN, 0x6EFF8C),
    (IDX_BLUE, 0x78AFFF),
    (IDX_HALO, 0x26263A),
    (IDX_SWATCH, 0x000000),
)


def _fill_circle(d, cx, cy, r, idx):
    if r <= 0:
        return
    r2 = r * r
    for dy in range(-r, r + 1):
        dx = int(math.sqrt(r2 - dy * dy))
        d.hline(cx - dx, cy + dy, dx * 2 + 1, idx)


def _fill_triangle(d, x0, y0, x1, y1, x2, y2, idx):
    pts = sorted(((x0, y0), (x1, y1), (x2, y2)), key=lambda p: p[1])
    (ax, ay), (bx, by), (cx, cy) = pts
    if ay == cy:
        lx = min(ax, bx, cx)
        rx = max(ax, bx, cx)
        d.hline(lx, ay, rx - lx + 1, idx)
        return

    for y in range(ay, cy + 1):
        if y < by:
            denom1 = (by - ay) or 1
            x_a = ax + (bx - ax) * (y - ay) // denom1
        else:
            denom1 = (cy - by) or 1
            x_a = bx + (cx - bx) * (y - by) // denom1
        x_b = ax + (cx - ax) * (y - ay) // (cy - ay)
        lx = x_a if x_a < x_b else x_b
        rx = x_b if x_a < x_b else x_a
        d.hline(lx, y, rx - lx + 1, idx)


def _draw_heart(d, cx, cy, scale, idx):
    rows = (
        ".XX.XX.",
        "XXXXXXX",
        "XXXXXXX",
        ".XXXXX.",
        "..XXX..",
        "...X...",
    )
    ox = cx - (len(rows[0]) * scale) // 2
    oy = cy - (len(rows) * scale) // 2
    for ry, row in enumerate(rows):
        for rx, ch in enumerate(row):
            if ch == "X":
                d.fill_rect(ox + rx * scale, oy + ry * scale, scale, scale, idx)


def _draw_bar(d, x, y, w, h, value, max_val, fill_idx):
    d.rect(x, y, w, h, IDX_BORDER)
    inner_w = max(0, w - 4)
    pct = max(0.0, min(1.0, value / float(max_val or 1)))
    bar_w = int(inner_w * pct)
    if bar_w > 0:
        d.fill_rect(x + 2, y + 2, bar_w, max(1, h - 4), fill_idx)


class MeowUI:
    """Renders the Splash, Face, Stats, and RGB Aura views onto ST7789."""

    def __init__(self, display):
        self.d = display
        self.w = display.width
        self.h = display.height
        for idx, color_hex in _BASE_PALETTE:
            display.set_color(idx, color_hex)

    def render_splash(self):
        d = self.d
        d.fill(IDX_BG)
        d.rect(8, 8, self.w - 16, self.h - 16, IDX_BORDER)
        d.text("MEOW-S3", 97, 46, IDX_ACCENT, scale=3)
        _draw_heart(d, 160, 94, 3, IDX_HEART)
        d.text("CIRCUITPYTHON + ST7789 + TOUCH", 70, 126, IDX_DIM, scale=1)
        d.show()

    def _draw_cat_ears(self, cx, cy):
        d = self.d
        _fill_triangle(d, cx - 72, cy - 26, cx - 54, cy - 72, cx - 18, cy - 44, IDX_FUR)
        _fill_triangle(d, cx - 63, cy - 32, cx - 52, cy - 61, cx - 28, cy - 43, IDX_EAR_PINK)
        _fill_triangle(d, cx + 18, cy - 44, cx + 54, cy - 72, cx + 72, cy - 26, IDX_FUR)
        _fill_triangle(d, cx + 28, cy - 43, cx + 52, cy - 61, cx + 63, cy - 32, IDX_EAR_PINK)

    def _draw_eyes(self, pet, cx, cy):
        d = self.d
        lx = cx - 32
        rx = cx + 32
        ey = cy - 8
        gx = pet.eye_offset_x * 4

        if pet.mood == "sleeping":
            for ex in (lx, rx):
                d.fill_rect(ex - 14, ey + 2, 28, 3, IDX_EYE)
                d.fill_rect(ex - 10, ey + 5, 20, 2, IDX_EYE)
            return

        if pet.mood == "purring":
            for ex in (lx, rx):
                d.line(ex - 12, ey + 4, ex, ey - 8, IDX_EYE)
                d.line(ex - 11, ey + 4, ex, ey - 7, IDX_EYE)
                d.line(ex, ey - 8, ex + 12, ey + 4, IDX_EYE)
                d.line(ex, ey - 7, ex + 11, ey + 4, IDX_EYE)
            return

        if pet.blink_active:
            for ex in (lx, rx):
                d.fill_rect(ex - 13, ey, 26, 4, IDX_EYE)
            return

        if pet.mood == "grumpy":
            for ex in (lx, rx):
                _fill_circle(d, ex + gx, ey + 2, 11, IDX_EYE)
                _fill_circle(d, ex + gx - 3, ey - 2, 3, IDX_EYE_SHINE)
            d.line(lx - 15, ey - 14, lx + 12, ey - 6, IDX_FUR_DARK)
            d.line(lx - 15, ey - 13, lx + 12, ey - 5, IDX_FUR_DARK)
            d.line(rx - 12, ey - 6, rx + 15, ey - 14, IDX_FUR_DARK)
            d.line(rx - 12, ey - 5, rx + 15, ey - 13, IDX_FUR_DARK)
            return

        radius = 14 if pet.mood == "playful" else 12
        for ex in (lx, rx):
            _fill_circle(d, ex + gx, ey, radius, IDX_EYE)
            _fill_circle(d, ex + gx - 4, ey - 5, 4, IDX_EYE_SHINE)
            if pet.mood == "playful":
                _fill_circle(d, ex + gx + 4, ey + 5, 2, IDX_EYE_SHINE)
            elif pet.mood == "curious":
                d.fill_rect(ex - 10, ey - radius - 8, 20, 3, IDX_FUR_DARK)

    def _draw_mouth_and_whiskers(self, pet, cx, cy):
        d = self.d
        _fill_triangle(d, cx - 7, cy + 8, cx + 7, cy + 8, cx, cy + 16, IDX_NOSE)

        for dy in (-2, 6, 14):
            d.line(cx - 50, cy + 10 + dy, cx - 86, cy + 6 + dy * 2, IDX_FUR_DARK)
            d.line(cx + 50, cy + 10 + dy, cx + 86, cy + 6 + dy * 2, IDX_FUR_DARK)

        my = cy + 18
        if pet.mood == "grumpy":
            d.line(cx - 12, my + 8, cx, my + 2, IDX_EYE)
            d.line(cx, my + 2, cx + 12, my + 8, IDX_EYE)
        elif pet.mood == "curious":
            _fill_circle(d, cx, my + 6, 5, IDX_EYE)
            _fill_circle(d, cx, my + 6, 2, IDX_EAR_PINK)
        elif pet.mood == "sleeping":
            d.hline(cx - 8, my + 4, 16, IDX_EYE)
        else:
            d.line(cx, my - 2, cx, my + 3, IDX_EYE)
            d.line(cx - 13, my + 5, cx - 6, my + 10, IDX_EYE)
            d.line(cx - 6, my + 10, cx, my + 3, IDX_EYE)
            d.line(cx, my + 3, cx + 6, my + 10, IDX_EYE)
            d.line(cx + 6, my + 10, cx + 13, my + 5, IDX_EYE)

    def render_face(self, pet, now_ms=0, ble_lock=None):
        d = self.d
        d.fill(IDX_BG)

        cx = self.w // 2
        bob = 0 if pet.is_sleeping else int(round(math.sin((now_ms % 60000) / 420.0) * 2))
        cy = 82 + bob

        # Update dynamic mood halo color in O(1)
        halo_rgb = MOOD_COLORS.get(pet.mood, MOOD_COLORS["happy"])
        d.set_color(
            IDX_HALO,
            rgb_tuple_to_hex((halo_rgb[0] // 5, halo_rgb[1] // 5, halo_rgb[2] // 5)),
        )
        _fill_circle(d, cx, cy - 2, 76, IDX_HALO)

        self._draw_cat_ears(cx, cy)
        _fill_circle(d, cx - 22, cy, 48, IDX_FUR)
        _fill_circle(d, cx + 22, cy, 48, IDX_FUR)
        d.fill_rect(cx - 24, cy - 48, 48, 96, IDX_FUR)

        # Forehead tabby stripes
        d.fill_rect(cx - 3, cy - 45, 6, 14, IDX_FUR_DARK)
        d.fill_rect(cx - 14, cy - 43, 5, 11, IDX_FUR_DARK)
        d.fill_rect(cx + 9, cy - 43, 5, 11, IDX_FUR_DARK)

        # Rosy blush cheeks
        if pet.mood in ("purring", "playful"):
            _fill_circle(d, cx - 50, cy + 12, 9, IDX_BLUSH)
            _fill_circle(d, cx + 50, cy + 12, 9, IDX_BLUSH)

        self._draw_eyes(pet, cx, cy)
        self._draw_mouth_and_whiskers(pet, cx, cy)

        if pet.hearts_active:
            lift = (now_ms // 60) % 14
            _draw_heart(d, cx - 76, 56 - lift, 3, IDX_HEART)
            _draw_heart(d, cx + 78, 66 - (lift // 2), 2, IDX_HEART)
            if pet.cuddle_burst:
                _draw_heart(d, cx + 92, 42 - lift, 3, IDX_HEART)
                _draw_heart(d, cx - 94, 80 - (lift // 2), 2, IDX_HEART)

        if pet.mood == "sleeping":
            drift = (now_ms // 220) % 10
            d.text("Z", cx + 68, 34 - drift, IDX_SLEEP, scale=2)
            d.text("Z", cx + 86, 52 - (drift // 2), IDX_SLEEP, scale=1)
            d.text("Z", cx + 96, 62 - (drift // 3), IDX_DIM, scale=1)

        d.text("MOOD: " + pet.mood, 10, 8, IDX_ACCENT, scale=1)
        if ble_lock is not None and ble_lock.state == "COUNTDOWN":
            d.text("LOCK {}S!".format(ble_lock.countdown_s), 130, 8, IDX_WARN, scale=1)
        elif ble_lock is not None and ble_lock.state == "LOCKED":
            d.text("PC LOCKED", 130, 8, IDX_WARN, scale=1)
        elif pet.radar_alert_active:
            src_lbl = (pet.radar_source or "RADAR").upper()
            d.text(src_lbl + "!", 142, 8, IDX_WARN, scale=1)
        elif ble_lock is not None and ble_lock.enabled and ble_lock.state == "PRESENT":
            d.text("LK:OK", 145, 8, IDX_GOOD, scale=1)
        d.text("PETS:" + str(pet.pet_count), self.w - 64, 8, IDX_DIM, scale=1)

        d.fill_rect(0, self.h - 18, self.w, 18, IDX_CARD)
        d.hline(0, self.h - 18, self.w, IDX_BORDER)
        pet_lbl = "T{}".format(config.TOUCH_PET_PIN) if config.TOUCH_PET_PIN is not None else "BOOT"
        nav_lbl = "T{}".format(config.TOUCH_NAV_PIN) if config.TOUCH_NAV_PIN is not None else "2X"
        hint = "{}/BOOT:PET  {}:VIEW  HOLD BOOT:ZZZ".format(pet_lbl, nav_lbl) if config.TOUCH_PET_PIN is not None else "BOOT:PET  {}:VIEW  HOLD BOOT:ZZZ".format(nav_lbl)
        d.text(hint, max(4, (self.w - len(hint) * 6) // 2), self.h - 12, IDX_DIM, scale=1)

        d.show()

    def render_stats(self, pet, input_mgr, mem_free=0):
        d = self.d
        d.fill(IDX_BG)

        d.fill_rect(0, 0, self.w, 26, IDX_CARD)
        d.hline(0, 26, self.w, IDX_BORDER)
        d.text("STATS", 12, 6, IDX_ACCENT, scale=2)
        d.text(input_mgr.mode_label(), self.w - 76, 10, IDX_DIM, scale=1)

        d.text("HAPPINESS {:>3}%".format(pet.happiness), 14, 36, IDX_TEXT, scale=1)
        _draw_bar(
            d,
            14,
            48,
            self.w - 28,
            14,
            pet.happiness,
            100,
            IDX_GOOD if pet.happiness >= 40 else IDX_WARN,
        )

        d.text("ENERGY    {:>3}%".format(pet.energy), 14, 70, IDX_TEXT, scale=1)
        _draw_bar(
            d,
            14,
            82,
            self.w - 28,
            14,
            pet.energy,
            100,
            IDX_ENERGY if pet.energy >= 30 else IDX_WARN,
        )

        mins = pet.uptime_s // 60
        secs = pet.uptime_s % 60
        d.text("MOOD: " + pet.mood, 14, 106, IDX_ACCENT, scale=1)
        d.text("PETS: " + str(pet.pet_count), 170, 106, IDX_TEXT, scale=1)
        d.text("UP: {:02d}:{:02d}".format(mins, secs), 14, 120, IDX_DIM, scale=1)
        d.text("RAM: {} KB".format(mem_free // 1024), 170, 120, IDX_DIM, scale=1)

        t_status = input_mgr.touch_status()
        if t_status:
            x = 10
            for key in ("pet", "nav", "lock"):
                info = t_status.get(key)
                if info is None:
                    continue
                d.text(
                    "T{}:{} {}".format(info["pin"], info["value"], "ON" if info["touched"] else "OK"),
                    x,
                    136,
                    IDX_GOOD if info["touched"] else IDX_DIM,
                    scale=1,
                )
                x += 104
        else:
            d.text("TOUCH PINS DISABLED", 14, 136, IDX_DIM, scale=1)

        d.fill_rect(0, self.h - 18, self.w, 18, IDX_CARD)
        d.hline(0, self.h - 18, self.w, IDX_BORDER)
        pet_lbl = "T{}".format(config.TOUCH_PET_PIN) if config.TOUCH_PET_PIN is not None else "BOOT"
        nav_lbl = "T{}".format(config.TOUCH_NAV_PIN) if config.TOUCH_NAV_PIN is not None else "2X"
        hint = "{}/BOOT:TREAT  {}:AURA  HOLD {}:MOOD".format(pet_lbl, nav_lbl, nav_lbl) if config.TOUCH_PET_PIN is not None else "BOOT:TREAT  {}:AURA".format(nav_lbl)
        d.text(hint, max(4, (self.w - len(hint) * 6) // 2), self.h - 12, IDX_DIM, scale=1)

        d.show()

    def render_aura(self, led, input_mgr):
        d = self.d
        d.fill(IDX_BG)

        d.fill_rect(0, 0, self.w, 26, IDX_CARD)
        d.hline(0, 26, self.w, IDX_BORDER)
        d.text("RGB AURA", 12, 6, IDX_ACCENT, scale=2)
        d.text(input_mgr.mode_label(), self.w - 76, 10, IDX_DIM, scale=1)

        r, g, b = led.current_rgb()
        d.set_color(IDX_SWATCH, rgb_tuple_to_hex((r, g, b)))

        d.rect(18, 42, 96, 92, IDX_TEXT)
        d.fill_rect(22, 46, 88, 84, IDX_SWATCH)

        d.text("ACTIVE EFFECT", 132, 46, IDX_DIM, scale=1)
        d.text(led.mode_name(), 132, 60, IDX_TEXT, scale=2)

        d.text("R: {:>3}".format(r), 132, 92, IDX_RED, scale=1)
        d.text("G: {:>3}".format(g), 132, 106, IDX_GREEN, scale=1)
        d.text("B: {:>3}".format(b), 132, 120, IDX_BLUE, scale=1)

        d.text("PIN: GPIO {}".format(led.pin_num), 206, 92, IDX_DIM, scale=1)
        d.text("CAP: {}%".format(int(led.brightness * 100)), 206, 106, IDX_DIM, scale=1)
        d.text("ORD: {}".format(led.order), 206, 120, IDX_DIM, scale=1)

        d.fill_rect(0, self.h - 18, self.w, 18, IDX_CARD)
        d.hline(0, self.h - 18, self.w, IDX_BORDER)
        pet_lbl = "T{}".format(config.TOUCH_PET_PIN) if config.TOUCH_PET_PIN is not None else "BOOT"
        nav_lbl = "T{}".format(config.TOUCH_NAV_PIN) if config.TOUCH_NAV_PIN is not None else "2X"
        hint = "{}/BOOT:NEXT FX  {}:RADAR".format(pet_lbl, nav_lbl) if config.TOUCH_PET_PIN is not None else "BOOT:NEXT FX  {}:RADAR".format(nav_lbl)
        d.text(hint, max(4, (self.w - len(hint) * 6) // 2), self.h - 12, IDX_DIM, scale=1)

        d.show()

    def render_radar(self, radar, input_mgr):
        d = self.d
        d.fill(IDX_BG)

        # Header bar
        d.fill_rect(0, 0, self.w, 26, IDX_CARD)
        d.hline(0, 26, self.w, IDX_BORDER)
        d.text("RADAR", 12, 6, IDX_ACCENT, scale=2)
        d.text(radar.mode.upper(), 106, 10, IDX_TEXT, scale=1)
        status_txt = "MOTION!" if radar.motion_active else "CALM"
        status_idx = IDX_WARN if radar.motion_active else IDX_GOOD
        d.text(status_txt, self.w - 10 - len(status_txt) * 6, 10, status_idx, scale=1)

        # Left panel: Wi-Fi RSSI scrolling waveform
        gx, gy, gw, gh = 10, 34, 188, 86
        d.fill_rect(gx, gy, gw, gh, IDX_CARD)
        d.rect(gx, gy, gw, gh, IDX_WARN if radar.wifi_motion else IDX_BORDER)

        if not radar.wifi_enabled:
            d.text("WIFI OFF", gx + 70, gy + 38, IDX_DIM, scale=1)
            wifi_line = "WIFI: OFF"
        elif radar.wifi_state == "no_creds":
            d.text("ADD SETTINGS.TOML", gx + 43, gy + 30, IDX_ACCENT, scale=1)
            d.text("FOR WIFI RADAR", gx + 52, gy + 44, IDX_DIM, scale=1)
            wifi_line = "WIFI: NO CREDS"
        elif radar.wifi_state == "error" and radar.wifi_rssi is None:
            d.text("WIFI CONNECT ERR", gx + 46, gy + 38, IDX_WARN, scale=1)
            wifi_line = "WIFI: ERROR"
        else:
            mid_y = gy + gh // 2
            # Dashed baseline guide
            for dx in range(4, gw - 4, 8):
                d.hline(gx + dx, mid_y, 4, IDX_BORDER)
            hist = radar.wifi_history
            base = radar.wifi_baseline if radar.wifi_baseline is not None else -60.0
            span = max(2, radar.wifi_history_len - 1)
            if len(hist) >= 2:
                trace_idx = IDX_WARN if radar.wifi_motion else IDX_ACCENT
                step_x = float(gw - 8) / float(span)
                offset = max(0, radar.wifi_history_len - len(hist))
                for i in range(1, len(hist)):
                    x0 = gx + 4 + int((offset + i - 1) * step_x)
                    x1 = gx + 4 + int((offset + i) * step_x)
                    y0 = mid_y - int((hist[i - 1] - base) * 2.8)
                    y1 = mid_y - int((hist[i] - base) * 2.8)
                    y0 = max(gy + 3, min(gy + gh - 4, y0))
                    y1 = max(gy + 3, min(gy + gh - 4, y1))
                    d.line(x0, y0, x1, y1, trace_idx)
            rssi_txt = "--" if radar.wifi_rssi is None else str(radar.wifi_rssi)
            wifi_line = "W:{}DB D:{:.1f}".format(rssi_txt, radar.wifi_delta)

        d.text(wifi_line, gx + 2, 128, IDX_TEXT if radar.wifi_enabled else IDX_DIM, scale=1)
        if radar.wifi_enabled and radar.wifi_baseline is not None:
            d.text("BASE:{:.0f}DB".format(radar.wifi_baseline), gx + 122, 128, IDX_DIM, scale=1)
        else:
            d.text("H:T1 RECAL", gx + 122, 128, IDX_DIM, scale=1)

        # Right panel: BLE proximity card
        bx, by, bw, bh = 206, 34, 104, 106
        d.fill_rect(bx, by, bw, bh, IDX_CARD)
        d.rect(bx, by, bw, bh, IDX_WARN if radar.ble_motion else IDX_BORDER)
        d.text("BLE", bx + 8, by + 6, IDX_ACCENT, scale=1)

        if not radar.ble_enabled:
            d.text("OFF", bx + 34, by + 40, IDX_DIM, scale=2)
        elif radar.ble_state == "paused":
            d.text("LOCK", bx + 28, by + 34, IDX_ACCENT, scale=2)
            d.text("ACTIVE", bx + 34, by + 56, IDX_DIM, scale=1)
        elif radar.ble_state == "unavailable":
            d.text("N/A", bx + 34, by + 40, IDX_WARN, scale=2)
        else:
            cnt_str = str(radar.ble_count)
            d.text(cnt_str, bx + 12, by + 24, IDX_TEXT, scale=2)
            d.text("DEV", bx + 12 + len(cnt_str) * 12 + 4, by + 30, IDX_DIM, scale=1)

            if radar.ble_strongest_rssi is not None:
                d.text("{}DB".format(radar.ble_strongest_rssi), bx + 12, by + 48, IDX_TEXT, scale=1)
                prox = max(0, min(100, (radar.ble_strongest_rssi + 95) * 2))
            else:
                d.text("-- DB", bx + 12, by + 48, IDX_DIM, scale=1)
                prox = 0

            zone_idx = IDX_WARN if radar.ble_zone == "CLOSE" else (IDX_GOOD if radar.ble_zone == "NEAR" else IDX_ACCENT)
            _draw_bar(d, bx + 10, by + 64, bw - 20, 12, prox, 100, zone_idx)
            d.text("ZONE:" + radar.ble_zone, bx + 10, by + 84, zone_idx if radar.ble_count else IDX_DIM, scale=1)

        # Footer
        d.fill_rect(0, self.h - 18, self.w, 18, IDX_CARD)
        d.hline(0, self.h - 18, self.w, IDX_BORDER)
        pet_lbl = "T{}".format(config.TOUCH_PET_PIN) if config.TOUCH_PET_PIN is not None else "BOOT"
        nav_lbl = "T{}".format(config.TOUCH_NAV_PIN) if config.TOUCH_NAV_PIN is not None else "2X"
        hint = "{}/BOOT:MODE  {}:LOCK".format(pet_lbl, nav_lbl) if config.TOUCH_PET_PIN is not None else "BOOT:MODE  {}:LOCK".format(nav_lbl)
        d.text(hint, max(4, (self.w - len(hint) * 6) // 2), self.h - 12, IDX_DIM, scale=1)

        d.show()

    def render_lock(self, ble_lock, input_mgr):
        d = self.d
        d.fill(IDX_BG)

        # Header
        d.fill_rect(0, 0, self.w, 26, IDX_CARD)
        d.hline(0, 26, self.w, IDX_BORDER)
        d.text("PC LOCK", 12, 6, IDX_ACCENT, scale=2)
        guard_txt = "ON" if ble_lock.enabled else "OFF"
        d.text(guard_txt, self.w - 30, 10, IDX_GOOD if ble_lock.enabled else IDX_DIM, scale=1)

        # Main status card
        cx, cy, cw, ch = 14, 38, self.w - 28, 100
        state = ble_lock.state
        if state in ("COUNTDOWN", "LOCKED"):
            border = IDX_WARN
        elif state == "PAIRING":
            border = IDX_ACCENT
        elif state == "PRESENT":
            border = IDX_GOOD
        else:
            border = IDX_BORDER

        d.fill_rect(cx, cy, cw, ch, IDX_CARD)
        d.rect(cx, cy, cw, ch, border)

        if state == "PAIRING":
            d.text("PAIRING...", cx + 14, cy + 12, IDX_ACCENT, scale=2)
            d.text("NAME: " + ble_lock.device_name, cx + 14, cy + 40, IDX_TEXT, scale=1)
            d.text("PAIR IN PHONE BT SETTINGS", cx + 14, cy + 54, IDX_DIM, scale=1)
            _draw_bar(d, cx + 14, cy + 72, cw - 28, 12, ble_lock.pair_remaining_s, ble_lock.pair_timeout_s, IDX_ACCENT)
        elif state == "COUNTDOWN":
            d.text("LOCK IN {}S".format(ble_lock.countdown_s), cx + 14, cy + 12, IDX_WARN, scale=2)
            d.text("PHONE DISCONNECTED (ZZZ)", cx + 14, cy + 42, IDX_TEXT, scale=1)
            _draw_bar(d, cx + 14, cy + 68, cw - 28, 14, ble_lock.countdown_s, ble_lock.grace_s, IDX_WARN)
        elif state == "LOCKED":
            d.text("PC LOCKED", cx + 14, cy + 12, IDX_WARN, scale=2)
            d.text("PHONE AWAY - CAT SLEEPING ZZZ", cx + 14, cy + 44, IDX_TEXT, scale=1)
            d.text("RECONNECT PHONE TO WAKE", cx + 14, cy + 64, IDX_DIM, scale=1)
        elif state == "PRESENT":
            d.text("PHONE OK", cx + 14, cy + 12, IDX_GOOD, scale=2)
            d.text("PAIRED: YES", cx + 14, cy + 44, IDX_TEXT, scale=1)
            d.text("GRACE: {}S BEFORE LOCK".format(ble_lock.grace_s), cx + 14, cy + 64, IDX_DIM, scale=1)
        elif state == "UNPAIRED":
            d.text("UNPAIRED", cx + 14, cy + 12, IDX_ENERGY, scale=2)
            d.text("HOLD T{} TO PAIR PHONE".format(config.TOUCH_LOCK_PIN), cx + 14, cy + 46, IDX_TEXT, scale=1)
            d.text("DEVICE: " + ble_lock.device_name, cx + 14, cy + 64, IDX_DIM, scale=1)
        elif state == "UNAVAILABLE":
            d.text("BLE N/A", cx + 14, cy + 12, IDX_WARN, scale=2)
            d.text("NO _BLEIO ADAPTER FOUND", cx + 14, cy + 48, IDX_DIM, scale=1)
        else:
            d.text("GUARD OFF", cx + 14, cy + 12, IDX_DIM, scale=2)
            d.text("PAIRED: " + ("YES" if ble_lock.has_bond else "NO"), cx + 14, cy + 44, IDX_TEXT, scale=1)
            d.text("TAP T{}:ON  HOLD T{}:PAIR".format(config.TOUCH_LOCK_PIN, config.TOUCH_LOCK_PIN), cx + 14, cy + 64, IDX_DIM, scale=1)

        # Footer
        d.fill_rect(0, self.h - 18, self.w, 18, IDX_CARD)
        d.hline(0, self.h - 18, self.w, IDX_BORDER)
        lock_lbl = "T{}".format(config.TOUCH_LOCK_PIN) if config.TOUCH_LOCK_PIN is not None else "LK"
        nav_lbl = "T{}".format(config.TOUCH_NAV_PIN) if config.TOUCH_NAV_PIN is not None else "2X"
        hint = "{}:ON/OFF  HOLD {}:PAIR  {}:FACE".format(lock_lbl, lock_lbl, nav_lbl)
        d.text(hint, max(4, (self.w - len(hint) * 6) // 2), self.h - 12, IDX_DIM, scale=1)

        d.show()
