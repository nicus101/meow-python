"""Interactive cat companion state machine for Meow-Python (CircuitPython)."""

from buttons import ticks_diff


MOODS = ("happy", "purring", "playful", "curious", "grumpy", "sleeping")
AWAKE_MOODS = ("happy", "purring", "playful", "curious", "grumpy")


class MeowPet:
    """Tracks mood, energy, happiness, blinking, glances, and affection bursts."""

    def __init__(self, start_ms=0):
        self.happiness = 80
        self.energy = 85
        self.pet_count = 0
        self.mood = "happy"
        self.is_sleeping = False

        self.blink_active = False
        self.eye_offset_x = 0
        self.cuddle_burst = False
        self.heart_until_ms = start_ms - 1
        self.purr_until_ms = start_ms - 1
        self.manual_mood_until_ms = start_ms - 1
        self.radar_alert_until_ms = start_ms - 1
        self.radar_source = None
        self._last_radar_react_ms = start_ms - 60000

        self.start_ms = start_ms
        self.uptime_s = 0

        self._last_decay_ms = start_ms
        self._next_blink_ms = start_ms + 3200
        self._blink_end_ms = start_ms
        self._next_glance_ms = start_ms + 2100
        self._glance_idx = 0
        self._last_tick_ms = start_ms

    @property
    def hearts_active(self):
        return ticks_diff(self.heart_until_ms, self._last_tick_ms) > 0

    @property
    def radar_alert_active(self):
        return ticks_diff(self.radar_alert_until_ms, self._last_tick_ms) > 0

    def on_radar_motion(self, now_ms, source="wifi", cooldown_ms=6000):
        """Perk up curiously when Wi-Fi or BLE radar detects nearby movement."""
        self._last_tick_ms = now_ms
        if ticks_diff(now_ms, self._last_radar_react_ms) < cooldown_ms:
            return False
        self._last_radar_react_ms = now_ms
        self.is_sleeping = False
        self.blink_active = False
        self.mood = "curious"
        self.eye_offset_x = 1 if source == "ble" else -1
        self.manual_mood_until_ms = now_ms + 4500
        self.radar_alert_until_ms = now_ms + 2500
        self.radar_source = source
        return True

    def _wake_if_needed(self):
        if self.is_sleeping:
            self.is_sleeping = False
            self.mood = "curious"

    def pet(self, now_ms):
        """Short pet interaction: boost happiness, trigger hearts & brief purr."""
        self._last_tick_ms = now_ms
        self._wake_if_needed()
        self.pet_count += 1
        self.happiness = min(100, self.happiness + 8)
        self.energy = max(0, self.energy - 1)
        self.cuddle_burst = False
        self.heart_until_ms = now_ms + 1600
        self.purr_until_ms = now_ms + 2400
        self.manual_mood_until_ms = now_ms - 1
        self.mood = "purring"

    def cuddle(self, now_ms):
        """Long touch cuddle interaction: bigger heart burst & longer purr."""
        self._last_tick_ms = now_ms
        self._wake_if_needed()
        self.pet_count += 2
        self.happiness = min(100, self.happiness + 18)
        self.energy = min(100, self.energy + 4)
        self.cuddle_burst = True
        self.heart_until_ms = now_ms + 2800
        self.purr_until_ms = now_ms + 3800
        self.manual_mood_until_ms = now_ms - 1
        self.mood = "purring"

    def feed(self, now_ms):
        """Give a treat: restore energy and cheer the cat up."""
        self._last_tick_ms = now_ms
        self._wake_if_needed()
        self.energy = min(100, self.energy + 20)
        self.happiness = min(100, self.happiness + 10)
        self.heart_until_ms = now_ms + 1200
        self.mood = "playful" if self.energy >= 70 else "happy"

    def toggle_sleep(self, now_ms):
        """Toggle sleeping state."""
        self.set_sleeping(not self.is_sleeping, now_ms)

    def set_sleeping(self, sleeping, now_ms):
        """Explicitly put the cat to sleep (Zzz) or wake it up."""
        self._last_tick_ms = now_ms
        target = bool(sleeping)
        if target == self.is_sleeping:
            return
        self.is_sleeping = target
        if self.is_sleeping:
            self.mood = "sleeping"
            self.blink_active = True
            self.cuddle_burst = False
            self.heart_until_ms = now_ms - 1
        else:
            self.mood = "curious"
            self.blink_active = False
            self.energy = min(100, self.energy + 12)
            self._next_blink_ms = now_ms + 2500

    def next_mood(self, now_ms):
        """Manually cycle through awake moods (great for previewing faces/LEDs)."""
        self._last_tick_ms = now_ms
        self.is_sleeping = False
        if self.mood in AWAKE_MOODS:
            idx = (AWAKE_MOODS.index(self.mood) + 1) % len(AWAKE_MOODS)
        else:
            idx = 0
        self.mood = AWAKE_MOODS[idx]
        self.manual_mood_until_ms = now_ms + 15000
        self.blink_active = False
        if self.mood == "purring":
            self.heart_until_ms = now_ms + 1600
        else:
            self.heart_until_ms = now_ms - 1

    def _auto_mood(self):
        if self.is_sleeping:
            return "sleeping"
        if self.happiness < 35 or self.energy < 25:
            return "grumpy"
        if self.happiness >= 88 and self.energy >= 65:
            return "playful"
        if self.happiness >= 60:
            return "happy"
        return "curious"

    def update(self, now_ms):
        """Advance timers, gentle stat decay, blinking, and gaze animation."""
        self._last_tick_ms = now_ms
        elapsed_ms = ticks_diff(now_ms, self.start_ms)
        if elapsed_ms >= 0:
            self.uptime_s = elapsed_ms // 1000

        # Gentle stat drift every 30 seconds
        if ticks_diff(now_ms, self._last_decay_ms) >= 30000:
            self._last_decay_ms = now_ms
            if self.is_sleeping:
                self.energy = min(100, self.energy + 5)
                self.happiness = min(100, self.happiness + 1)
            else:
                self.happiness = max(0, self.happiness - 2)
                self.energy = max(0, self.energy - 1)

        if self.is_sleeping:
            self.mood = "sleeping"
            self.blink_active = True
            self.eye_offset_x = 0
            return

        # Natural blink cycle
        if self.blink_active:
            if ticks_diff(now_ms, self._blink_end_ms) >= 0:
                self.blink_active = False
                span = 2600 + ((now_ms // 17) % 2400)
                self._next_blink_ms = now_ms + span
        else:
            if ticks_diff(now_ms, self._next_blink_ms) >= 0:
                self.blink_active = True
                self._blink_end_ms = now_ms + 140

        # Subtle glance pattern
        if ticks_diff(now_ms, self._next_glance_ms) >= 0:
            pattern = (0, -1, 0, 1, 0)
            self._glance_idx = (self._glance_idx + 1) % len(pattern)
            self.eye_offset_x = pattern[self._glance_idx]
            self._next_glance_ms = now_ms + 2200 + ((now_ms // 13) % 1600)

        # Clear temporary cuddle burst once hearts expire
        if self.cuddle_burst and not self.hearts_active:
            self.cuddle_burst = False

        # Return to stat-driven mood after temporary purr or manual override
        purr_active = ticks_diff(self.purr_until_ms, now_ms) > 0
        manual_active = ticks_diff(self.manual_mood_until_ms, now_ms) > 0
        if not purr_active and not manual_active:
            self.mood = self._auto_mood()
