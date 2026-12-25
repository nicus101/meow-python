"""Zero-dependency Wi-Fi RSSI + BLE proximity presence radar for CircuitPython.

Supports three active modes (plus "off"):
  - "both" : Wi-Fi RSSI motion sensing + passive BLE device proximity
  - "wifi" : Wi-Fi RSSI motion sensing only (reads settings.toml credentials)
  - "ble"  : Passive BLE proximity only (no Wi-Fi password required)

Note on ESP32-S3 physics:
  - Stock CircuitPython exposes scalar Wi-Fi RSSI (not raw OFDM CSI). Changes
    in RSSI reveal movement near the antenna or across the router path.
  - A single ESP32-S3 antenna estimates BLE proximity (CLOSE / NEAR / FAR),
    not 2D (X, Y) position.
"""

import os
from buttons import ticks_diff

try:
    import wifi
except ImportError:
    wifi = None

try:
    import _bleio
except ImportError:
    _bleio = None


RADAR_MODES = ("both", "wifi", "ble")


class PresenceRadar:
    """Combines non-blocking Wi-Fi RSSI motion detection and BLE scanning."""

    def __init__(
        self,
        mode="both",
        wifi_ssid=None,
        wifi_password=None,
        wifi_sample_ms=150,
        wifi_history_len=48,
        wifi_motion_db=2.5,
        wifi_activity_db=1.8,
        ble_scan_interval_ms=1800,
        ble_scan_timeout_s=0.18,
        ble_ttl_ms=6000,
        ble_close_rssi=-62,
        ble_near_rssi=-78,
        ble_approach_db=6,
        hold_ms=2500,
        wifi_retry_ms=15000,
    ):
        norm_mode = (mode or "off").lower()
        if norm_mode not in ("both", "wifi", "ble", "off"):
            norm_mode = "both"
        self.mode = norm_mode

        self._cfg_ssid = wifi_ssid
        self._cfg_password = wifi_password
        self.wifi_sample_ms = int(wifi_sample_ms)
        self.wifi_history_len = max(8, int(wifi_history_len))
        self.wifi_motion_db = float(wifi_motion_db)
        self.wifi_activity_db = float(wifi_activity_db)
        self.wifi_retry_ms = int(wifi_retry_ms)

        self.ble_scan_interval_ms = int(ble_scan_interval_ms)
        self.ble_scan_timeout_s = float(ble_scan_timeout_s)
        self.ble_ttl_ms = int(ble_ttl_ms)
        self.ble_close_rssi = int(ble_close_rssi)
        self.ble_near_rssi = int(ble_near_rssi)
        self.ble_approach_db = int(ble_approach_db)
        self.hold_ms = int(hold_ms)

        # Wi-Fi telemetry
        self.wifi_state = "off"
        self.wifi_ssid = None
        self.wifi_rssi = None
        self.wifi_baseline = None
        self.wifi_delta = 0.0
        self.wifi_activity = 0.0
        self.wifi_history = []
        self.wifi_motion = False
        self._wifi_motion_until_ms = -1
        self._last_wifi_sample_ms = -10000
        self._last_wifi_try_ms = -100000

        # BLE telemetry
        self.ble_state = "off"
        self.ble_paused = False
        self.ble_devices = {}  # addr_bytes -> (rssi, seen_ms)
        self.ble_count = 0
        self.ble_strongest_rssi = None
        self.ble_zone = "OFF"
        self.ble_motion = False
        self._ble_motion_until_ms = -1
        self._last_ble_scan_ms = -10000

        self._configure_states(0)

    @property
    def wifi_enabled(self):
        return self.mode in ("both", "wifi")

    @property
    def ble_enabled(self):
        return self.mode in ("both", "ble")

    @property
    def motion_active(self):
        return self.wifi_motion or self.ble_motion

    def _get_credentials(self):
        ssid = os.getenv("CIRCUITPY_WIFI_SSID") or self._cfg_ssid
        password = os.getenv("CIRCUITPY_WIFI_PASSWORD")
        if password is None:
            password = self._cfg_password
        return ssid, password

    def _configure_states(self, now_ms):
        if self.wifi_enabled:
            if wifi is None:
                self.wifi_state = "error"
            else:
                self._ensure_wifi(now_ms, force=True)
        else:
            self.wifi_state = "off"
            self.wifi_motion = False

        if self.ble_enabled:
            if _bleio is None or not hasattr(_bleio, "adapter"):
                self.ble_state = "unavailable"
                self.ble_zone = "OFF"
            else:
                self.ble_state = "ready"
                self._refresh_ble_metrics(now_ms)
        else:
            self._stop_ble_safe()
            self.ble_state = "off"
            self.ble_motion = False
            self.ble_zone = "OFF"

    def _ensure_wifi(self, now_ms, force=False):
        if wifi is None:
            self.wifi_state = "error"
            return False

        try:
            ap = wifi.radio.ap_info
            if ap is not None and getattr(wifi.radio, "connected", True):
                self.wifi_state = "connected"
                self.wifi_ssid = getattr(ap, "ssid", None) or self.wifi_ssid
                return True
        except Exception:
            pass

        ssid, password = self._get_credentials()
        if not ssid:
            self.wifi_state = "no_creds"
            return False

        if not force and ticks_diff(now_ms, self._last_wifi_try_ms) < self.wifi_retry_ms:
            return False

        self._last_wifi_try_ms = now_ms
        try:
            if password:
                wifi.radio.connect(ssid, password)
            else:
                wifi.radio.connect(ssid)
            self.wifi_ssid = ssid
            self.wifi_state = "connected"
            return True
        except Exception as exc:
            print("WARN: Wi-Fi radar connect failed:", exc)
            self.wifi_state = "error"
            return False

    def _update_wifi(self, now_ms):
        if not self.wifi_enabled:
            self.wifi_motion = False
            return False

        if self.wifi_motion and ticks_diff(self._wifi_motion_until_ms, now_ms) <= 0:
            self.wifi_motion = False

        if ticks_diff(now_ms, self._last_wifi_sample_ms) < self.wifi_sample_ms:
            return False
        self._last_wifi_sample_ms = now_ms

        if not self._ensure_wifi(now_ms, force=False):
            return False

        try:
            ap = wifi.radio.ap_info
            if ap is None:
                self.wifi_state = "error"
                return False
            rssi = int(ap.rssi)
        except Exception:
            self.wifi_state = "error"
            return False

        self.wifi_rssi = rssi
        self.wifi_history.append(rssi)
        if len(self.wifi_history) > self.wifi_history_len:
            self.wifi_history.pop(0)

        if self.wifi_baseline is None:
            self.wifi_baseline = float(rssi)
            self.wifi_delta = 0.0
            self.wifi_activity = 0.0
            return False

        delta = abs(float(rssi) - self.wifi_baseline)
        self.wifi_delta = delta

        window = self.wifi_history[-8:]
        activity = sum(abs(float(v) - self.wifi_baseline) for v in window) / float(len(window))
        self.wifi_activity = activity

        was_active = self.wifi_motion
        if delta >= self.wifi_motion_db or activity >= self.wifi_activity_db:
            self.wifi_motion = True
            self._wifi_motion_until_ms = now_ms + self.hold_ms
            return not was_active

        # Slowly adapt idle baseline only when calm
        if not self.wifi_motion:
            self.wifi_baseline = self.wifi_baseline * 0.94 + float(rssi) * 0.06
        return False

    @staticmethod
    def _stop_ble_safe():
        if _bleio is not None and hasattr(_bleio, "adapter"):
            try:
                _bleio.adapter.stop_scan()
            except Exception:
                pass

    def _classify_zone(self, rssi):
        if rssi is None:
            return "NONE"
        if rssi >= self.ble_close_rssi:
            return "CLOSE"
        if rssi >= self.ble_near_rssi:
            return "NEAR"
        return "FAR"

    def _refresh_ble_metrics(self, now_ms):
        expired = [
            addr
            for addr, (_rssi, seen_ms) in self.ble_devices.items()
            if ticks_diff(now_ms, seen_ms) > self.ble_ttl_ms
        ]
        for addr in expired:
            del self.ble_devices[addr]

        self.ble_count = len(self.ble_devices)
        if self.ble_count == 0:
            self.ble_strongest_rssi = None
            self.ble_zone = "NONE"
        else:
            strongest = max(item[0] for item in self.ble_devices.values())
            self.ble_strongest_rssi = strongest
            self.ble_zone = self._classify_zone(strongest)

    def _update_ble(self, now_ms):
        if not self.ble_enabled:
            self.ble_motion = False
            self.ble_zone = "OFF"
            return False

        if self.ble_paused:
            self.ble_motion = False
            self.ble_state = "paused"
            self.ble_zone = "PAUSED"
            return False

        if self.ble_motion and ticks_diff(self._ble_motion_until_ms, now_ms) <= 0:
            self.ble_motion = False

        if _bleio is None or not hasattr(_bleio, "adapter"):
            self.ble_state = "unavailable"
            self.ble_zone = "OFF"
            return False

        if ticks_diff(now_ms, self._last_ble_scan_ms) < self.ble_scan_interval_ms:
            return False
        self._last_ble_scan_ms = now_ms

        approach_detected = False
        try:
            entries = _bleio.adapter.start_scan(
                buffer_size=512,
                timeout=self.ble_scan_timeout_s,
                interval=0.1,
                window=0.06,
                minimum_rssi=-95,
                active=False,
            )
            for entry in entries:
                rssi = int(entry.rssi)
                addr_obj = entry.address
                addr = getattr(addr_obj, "address_bytes", None)
                if addr is None:
                    addr = bytes(addr_obj)
                prev = self.ble_devices.get(addr)
                if prev is None:
                    if rssi >= self.ble_close_rssi:
                        approach_detected = True
                else:
                    prev_rssi = prev[0]
                    if rssi >= self.ble_near_rssi and (rssi - prev_rssi) >= self.ble_approach_db:
                        approach_detected = True
                self.ble_devices[addr] = (rssi, now_ms)
            self.ble_state = "ready"
        except Exception as exc:
            print("WARN: BLE radar scan failed:", exc)
            self.ble_state = "error"
        finally:
            self._stop_ble_safe()

        self._refresh_ble_metrics(now_ms)

        if approach_detected:
            was_active = self.ble_motion
            self.ble_motion = True
            self._ble_motion_until_ms = now_ms + self.hold_ms
            return not was_active
        return False

    def update(self, now_ms):
        """Poll active radar sensors; return 'wifi', 'ble', or None on motion edge."""
        if self.mode == "off":
            return None
        wifi_edge = self._update_wifi(now_ms)
        ble_edge = self._update_ble(now_ms)
        if wifi_edge:
            return "wifi"
        if ble_edge:
            return "ble"
        return None

    def cycle_mode(self, now_ms):
        """Cycle between 'both' -> 'wifi' -> 'ble' -> 'both'."""
        if self.mode in RADAR_MODES:
            idx = (RADAR_MODES.index(self.mode) + 1) % len(RADAR_MODES)
            self.mode = RADAR_MODES[idx]
        else:
            self.mode = "both"
        self._last_wifi_sample_ms = now_ms - self.wifi_sample_ms
        self._last_ble_scan_ms = now_ms - self.ble_scan_interval_ms
        self._configure_states(now_ms)
        return self.mode

    def recalibrate(self):
        """Reset Wi-Fi baseline to current RSSI and clear motion hold."""
        if self.wifi_rssi is not None:
            self.wifi_baseline = float(self.wifi_rssi)
        self.wifi_delta = 0.0
        self.wifi_activity = 0.0
        self.wifi_motion = False
        self.ble_motion = False

    def deinit(self):
        self._stop_ble_safe()
