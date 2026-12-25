"""Capacitive touch sensor wrapper tuned for ESP32-S3 in CircuitPython.

IMPORTANT ESP32-S3 behavior:
Unlike the original ESP32, ESP32-S3 touchio.TouchIn.raw_value INCREASES when
a finger touches the pin or attached wire/pad.
"""

import time
import touchio
from buttons import ticks_diff


class TouchSensor:
    """Auto-calibrating rising-value capacitive touch button with hysteresis."""

    def __init__(
        self,
        pin,
        pin_label=None,
        calibration_samples=12,
        press_ratio=1.20,
        release_ratio=1.08,
        min_delta=1000,
        long_press_ms=700,
        drift_interval_ms=500,
    ):
        self.pin_num = pin_label if pin_label is not None else pin
        self.pad = touchio.TouchIn(pin)
        self.calibration_samples = max(1, int(calibration_samples))
        self.press_ratio = float(press_ratio)
        self.release_ratio = float(release_ratio)
        self.min_delta = int(min_delta)
        self.long_press_ms = int(long_press_ms)
        self.drift_interval_ms = int(drift_interval_ms)

        self.baseline = 0
        self.press_thresh = 0
        self.release_thresh = 0
        self.last_value = 0
        self.is_touched = False

        self._press_ms = 0
        self._long_fired = False
        self._last_drift_ms = 0

        self.calibrate()

    def _update_thresholds(self):
        press_delta = max(
            int(round(self.baseline * (self.press_ratio - 1.0))), self.min_delta
        )
        release_delta = max(
            int(round(self.baseline * (self.release_ratio - 1.0))), self.min_delta // 2
        )
        self.press_thresh = self.baseline + press_delta
        self.release_thresh = self.baseline + release_delta

    def calibrate(self):
        """Measure idle baseline capacitance and compute hysteresis thresholds."""
        total = 0
        for i in range(self.calibration_samples):
            total += int(self.pad.raw_value)
            if i + 1 < self.calibration_samples:
                time.sleep(0.01)
        self.baseline = total // self.calibration_samples
        self.last_value = self.baseline
        self._update_thresholds()
        return self.baseline

    @property
    def delta(self):
        return self.last_value - self.baseline

    def poll(self, now_ms):
        """Read sensor and return 'short', 'long', or None."""
        val = int(self.pad.raw_value)
        self.last_value = val
        event = None

        if not self.is_touched:
            if val >= self.press_thresh:
                self.is_touched = True
                self._press_ms = now_ms
                self._long_fired = False
            elif val < int(self.baseline * 1.06):
                if ticks_diff(now_ms, self._last_drift_ms) >= self.drift_interval_ms:
                    self._last_drift_ms = now_ms
                    self.baseline = (self.baseline * 31 + val) // 32
                    self._update_thresholds()
        else:
            if val <= self.release_thresh:
                self.is_touched = False
                if not self._long_fired:
                    event = "short"
            elif not self._long_fired and ticks_diff(now_ms, self._press_ms) >= self.long_press_ms:
                self._long_fired = True
                event = "long"

        return event

    def deinit(self):
        self.pad.deinit()
