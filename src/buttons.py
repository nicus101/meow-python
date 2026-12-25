"""Wrap-safe debounced push-button gesture detection for CircuitPython."""

import time
import digitalio

try:
    import supervisor
except ImportError:
    supervisor = None

_TICKS_PERIOD = 1 << 29
_TICKS_MAX = _TICKS_PERIOD - 1
_TICKS_HALF = _TICKS_PERIOD // 2


def ticks_ms():
    """Return monotonic millisecond counter (29-bit wrap on CircuitPython)."""
    if supervisor is not None and hasattr(supervisor, "ticks_ms"):
        return supervisor.ticks_ms()
    return (time.monotonic_ns() // 1_000_000) & _TICKS_MAX


def ticks_diff(new_ms, old_ms):
    """Compute signed difference (new_ms - old_ms) handling 29-bit wrap."""
    diff = (new_ms - old_ms) & _TICKS_MAX
    if diff >= _TICKS_HALF:
        diff -= _TICKS_PERIOD
    return diff


class Button:
    """Active-LOW tactile button supporting short, double, and long presses."""

    def __init__(
        self,
        pin,
        debounce_ms=30,
        double_click_ms=280,
        long_press_ms=700,
        enable_double_click=True,
    ):
        self.pin_obj = pin
        self.dio = digitalio.DigitalInOut(pin)
        self.dio.direction = digitalio.Direction.INPUT
        self.dio.pull = digitalio.Pull.UP

        self.debounce_ms = debounce_ms
        self.double_click_ms = double_click_ms
        self.long_press_ms = long_press_ms
        self.enable_double_click = bool(enable_double_click)

        self._raw_state = 0
        self._raw_changed_ms = 0
        self._stable_state = 0
        self._press_ms = 0
        self._long_fired = False
        self._pending_click_ms = None

    def _read_pressed(self):
        return 1 if not self.dio.value else 0

    @property
    def is_pressed(self):
        return self._stable_state == 1

    def poll(self, now_ms):
        """Poll button state and return 'short', 'double', 'long', or None."""
        raw = self._read_pressed()
        if raw != self._raw_state:
            self._raw_state = raw
            self._raw_changed_ms = now_ms

        event = None
        if raw != self._stable_state and ticks_diff(now_ms, self._raw_changed_ms) >= self.debounce_ms:
            self._stable_state = raw
            if raw == 1:
                self._press_ms = now_ms
                self._long_fired = False
            else:
                if not self._long_fired:
                    if self.enable_double_click:
                        if self._pending_click_ms is not None and (
                            ticks_diff(now_ms, self._pending_click_ms) <= self.double_click_ms
                        ):
                            self._pending_click_ms = None
                            event = "double"
                        else:
                            self._pending_click_ms = now_ms
                    else:
                        event = "short"

        if self._stable_state == 1 and not self._long_fired:
            if ticks_diff(now_ms, self._press_ms) >= self.long_press_ms:
                self._long_fired = True
                self._pending_click_ms = None
                event = "long"

        if (
            event is None
            and self.enable_double_click
            and self._pending_click_ms is not None
            and self._stable_state == 0
            and ticks_diff(now_ms, self._pending_click_ms) > self.double_click_ms
        ):
            self._pending_click_ms = None
            event = "short"

        return event

    def deinit(self):
        self.dio.deinit()
