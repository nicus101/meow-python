"""Unified input manager combining BOOT, optional AUX button, and touch pins."""

from buttons import Button
from config import gpio
from touch import TouchSensor


def _resolve(pin_or_num):
    if isinstance(pin_or_num, int):
        return gpio(pin_or_num)
    return pin_or_num


class InputManager:
    """Routes physical buttons and ESP32-S3 touch pins to semantic app events.

    Events emitted by poll(now_ms):
      - "interact"     : Pet cat (Face view) or cycle LED effect / radar mode
      - "cuddle"       : Big heart burst & extra purring (long touch on pet pin)
      - "cycle_view"   : Face -> Stats -> RGB Aura -> Radar -> Lock
      - "next_mood"    : Manually preview next cat mood
      - "toggle_sleep" : Sleep / wake toggle (long press BOOT)
      - "toggle_lock"  : Arm / disarm BLE PC Lock Guard (short touch T8)
      - "pair_lock"    : Enter BLE phone pairing mode (long touch T8)
    """

    def __init__(
        self,
        boot_pin=0,
        aux_pin=None,
        touch_pet_pin=None,
        touch_nav_pin=None,
        touch_lock_pin=None,
        debounce_ms=30,
        double_click_ms=280,
        long_press_ms=700,
        touch_calibration_samples=12,
        touch_press_ratio=1.20,
        touch_release_ratio=1.08,
        touch_min_delta=1000,
    ):
        self.aux_btn = None
        if aux_pin is not None:
            self.aux_btn = Button(
                _resolve(aux_pin),
                debounce_ms=debounce_ms,
                double_click_ms=double_click_ms,
                long_press_ms=long_press_ms,
                enable_double_click=False,
            )

        self.touch_pet = self._init_touch(
            "TOUCH_PET",
            touch_pet_pin,
            touch_calibration_samples,
            touch_press_ratio,
            touch_release_ratio,
            touch_min_delta,
            long_press_ms,
        )
        self.touch_nav = self._init_touch(
            "TOUCH_NAV",
            touch_nav_pin,
            touch_calibration_samples,
            touch_press_ratio,
            touch_release_ratio,
            touch_min_delta,
            long_press_ms,
        )
        self.touch_lock = self._init_touch(
            "TOUCH_LOCK",
            touch_lock_pin,
            touch_calibration_samples,
            touch_press_ratio,
            touch_release_ratio,
            touch_min_delta,
            long_press_ms,
        )

        # Keep double-click available on BOOT unless a dedicated AUX button is wired
        # so single presses respond instantly when two physical buttons are used.
        self.boot_btn = Button(
            _resolve(boot_pin),
            debounce_ms=debounce_ms,
            double_click_ms=double_click_ms,
            long_press_ms=long_press_ms,
            enable_double_click=(self.aux_btn is None),
        )

    @staticmethod
    def _init_touch(
        name,
        pin_or_num,
        calibration_samples,
        press_ratio,
        release_ratio,
        min_delta,
        long_press_ms,
    ):
        if pin_or_num is None:
            return None
        try:
            label = pin_or_num if isinstance(pin_or_num, int) else None
            return TouchSensor(
                _resolve(pin_or_num),
                pin_label=label,
                calibration_samples=calibration_samples,
                press_ratio=press_ratio,
                release_ratio=release_ratio,
                min_delta=min_delta,
                long_press_ms=long_press_ms,
            )
        except Exception as exc:
            print("WARN: {} on GPIO {} disabled ({})".format(name, pin_or_num, exc))
            return None

    def mode_label(self):
        has_touch = (
            self.touch_pet is not None
            or self.touch_nav is not None
            or self.touch_lock is not None
        )
        if has_touch and self.aux_btn is not None:
            return "TOUCH+2BTN"
        if has_touch:
            return "TOUCH+BOOT"
        if self.aux_btn is not None:
            return "2-BTN"
        return "1-BTN"

    def touch_status(self):
        """Return telemetry dict for Stats view."""
        items = {}
        for key, sensor in (
            ("pet", self.touch_pet),
            ("nav", self.touch_nav),
            ("lock", self.touch_lock),
        ):
            if sensor is not None:
                items[key] = {
                    "pin": sensor.pin_num,
                    "value": sensor.last_value,
                    "baseline": sensor.baseline,
                    "press_thresh": sensor.press_thresh,
                    "delta": sensor.delta,
                    "touched": sensor.is_touched,
                }
        return items

    def poll(self, now_ms):
        """Poll all configured inputs and return a list of semantic events."""
        events = []

        if self.touch_pet is not None:
            ev = self.touch_pet.poll(now_ms)
            if ev == "short":
                events.append("interact")
            elif ev == "long":
                events.append("cuddle")

        if self.touch_nav is not None:
            ev = self.touch_nav.poll(now_ms)
            if ev == "short":
                events.append("cycle_view")
            elif ev == "long":
                events.append("next_mood")

        if self.touch_lock is not None:
            ev = self.touch_lock.poll(now_ms)
            if ev == "short":
                events.append("toggle_lock")
            elif ev == "long":
                events.append("pair_lock")

        boot_ev = self.boot_btn.poll(now_ms)
        if boot_ev == "short":
            events.append("interact")
        elif boot_ev == "double":
            events.append("cycle_view")
        elif boot_ev == "long":
            events.append("toggle_sleep")

        if self.aux_btn is not None:
            aux_ev = self.aux_btn.poll(now_ms)
            if aux_ev == "short":
                events.append("cycle_view")
            elif aux_ev == "long":
                events.append("next_mood")

        return events

    def deinit(self):
        self.boot_btn.deinit()
        if self.aux_btn is not None:
            self.aux_btn.deinit()
        if self.touch_pet is not None:
            self.touch_pet.deinit()
        if self.touch_nav is not None:
            self.touch_nav.deinit()
        if self.touch_lock is not None:
            self.touch_lock.deinit()
