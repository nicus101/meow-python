"""Zero-dependency BLE phone proximity PC locker for CircuitPython.

Uses only core CircuitPython modules (_bleio + microcontroller.nvm):
  - Hold T8 (GPIO 8): Erase old bond and enter connectable BLE pairing mode.
  - Tap  T8 (GPIO 8): Toggle PC Lock Guard ON / OFF.
  - When armed and the bonded phone disconnects, starts a grace countdown and
    prints `@MEOW_LOCK LOCK` once over USB serial for pc/pc_locker.py.
"""

from buttons import ticks_diff

try:
    import _bleio
except ImportError:
    _bleio = None

try:
    import microcontroller
except ImportError:
    microcontroller = None


_NVM_MAGIC = b"ML"
_FLAG_ENABLED = 0x01
_FLAG_HAS_BOND = 0x02

# Standard HID Consumer Control report descriptor (Report ID 1, 16-bit usage).
# Using Consumer Control (instead of a keyboard) enables Android/iOS OS-level
# auto-reconnection on BLE without hiding the phone's on-screen keyboard.
_CONSUMER_REPORT_MAP = bytes(
    (
        0x05, 0x0C,  # Usage Page (Consumer)
        0x09, 0x01,  # Usage (Consumer Control)
        0xA1, 0x01,  # Collection (Application)
        0x85, 0x01,  #   Report ID (1)
        0x15, 0x00,  #   Logical Minimum (0)
        0x26, 0xFF, 0x03,  # Logical Maximum (1023)
        0x19, 0x00,  #   Usage Minimum (0)
        0x2A, 0xFF, 0x03,  # Usage Maximum (1023)
        0x75, 0x10,  #   Report Size (16)
        0x95, 0x01,  #   Report Count (1)
        0x81, 0x00,  #   Input (Data, Array)
        0xC0,        # End Collection
    )
)


def build_adv_packets(name="Meow-S3 Lock"):
    """Build standard connectable BLE HID advertising & scan-response payloads."""
    # Flags: LE General Discoverable (0x02) + BR/EDR Not Supported (0x04) = 0x06
    # Appearance: Generic Remote Control (0x0180)
    # Complete 16-bit UUIDs: HID (0x1812) + Battery Service (0x180F)
    adv = bytes(
        (
            0x02, 0x01, 0x06,
            0x03, 0x19, 0x80, 0x01,
            0x05, 0x03, 0x12, 0x18, 0x0F, 0x18,
        )
    )
    name_bytes = name.encode("utf-8")[:26]
    scan_resp = bytes((len(name_bytes) + 1, 0x09)) + name_bytes
    return adv, scan_resp


class BlePhoneLock:
    """Monitors a bonded phone over BLE and emits USB-serial lock commands."""

    def __init__(
        self,
        device_name="Meow-S3 Lock",
        pair_timeout_s=60,
        grace_s=10,
        enabled_default=False,
        heartbeat_ms=5000,
    ):
        self.device_name = device_name
        self.pair_timeout_s = max(10, int(pair_timeout_s))
        self.grace_s = max(1, int(grace_s))
        self.heartbeat_ms = max(1000, int(heartbeat_ms))

        self.adv_data, self.scan_resp = build_adv_packets(device_name)

        self.enabled = bool(enabled_default)
        self.has_bond = False
        self._load_nvm()

        self.state = "UNAVAILABLE" if not self.available else "OFF"
        self.is_advertising = False
        self._pair_deadline_ms = -1
        self._lock_deadline_ms = -1
        self._last_heartbeat_ms = -10000
        self._last_now_ms = 0
        self._pair_attempted = False
        self._services = []

        if self.available:
            self._init_gatt_services()
            self._sync_idle_state()

    def _init_gatt_services(self):
        """Register minimal HID (0x1812) + Battery (0x180F) GATT services.

        Phones automatically reconnect to bonded HID peripherals whenever
        Bluetooth is turned back on or the phone comes back in range.
        """
        if not (hasattr(_bleio, "Service") and hasattr(_bleio, "UUID")):
            return
        try:
            Attr = _bleio.Attribute
            Char = _bleio.Characteristic
            Desc = _bleio.Descriptor

            hid_svc = _bleio.Service(_bleio.UUID(0x1812))
            # HID Information: v1.11, country 0, NormallyConnectable=1 (0x02)
            Char.add_to_service(
                hid_svc,
                _bleio.UUID(0x2A4A),
                properties=Char.READ,
                read_perm=Attr.OPEN,
                write_perm=Attr.NO_ACCESS,
                max_length=4,
                fixed_length=True,
                initial_value=b"\x11\x01\x00\x02",
            )
            # Protocol Mode (Report Protocol = 0x01)
            Char.add_to_service(
                hid_svc,
                _bleio.UUID(0x2A4E),
                properties=Char.READ | Char.WRITE_NO_RESPONSE,
                read_perm=Attr.OPEN,
                write_perm=Attr.OPEN,
                max_length=1,
                fixed_length=True,
                initial_value=b"\x01",
            )
            # HID Control Point
            Char.add_to_service(
                hid_svc,
                _bleio.UUID(0x2A4C),
                properties=Char.WRITE_NO_RESPONSE,
                read_perm=Attr.NO_ACCESS,
                write_perm=Attr.OPEN,
                max_length=1,
                fixed_length=True,
                initial_value=b"\x00",
            )
            # Report Map (Consumer Control)
            Char.add_to_service(
                hid_svc,
                _bleio.UUID(0x2A4B),
                properties=Char.READ,
                read_perm=Attr.ENCRYPT_NO_MITM,
                write_perm=Attr.NO_ACCESS,
                max_length=len(_CONSUMER_REPORT_MAP),
                fixed_length=True,
                initial_value=_CONSUMER_REPORT_MAP,
            )
            # Input Report + Report Reference descriptor (Report ID 1, Input 1)
            inp_char = Char.add_to_service(
                hid_svc,
                _bleio.UUID(0x2A4D),
                properties=Char.READ | Char.NOTIFY,
                read_perm=Attr.ENCRYPT_NO_MITM,
                write_perm=Attr.NO_ACCESS,
                max_length=2,
                fixed_length=True,
                initial_value=b"\x00\x00",
            )
            Desc.add_to_characteristic(
                inp_char,
                _bleio.UUID(0x2908),
                read_perm=Attr.OPEN,
                write_perm=Attr.NO_ACCESS,
                max_length=2,
                fixed_length=True,
                initial_value=b"\x01\x01",
            )

            bat_svc = _bleio.Service(_bleio.UUID(0x180F))
            Char.add_to_service(
                bat_svc,
                _bleio.UUID(0x2A19),
                properties=Char.READ,
                read_perm=Attr.OPEN,
                write_perm=Attr.NO_ACCESS,
                max_length=1,
                fixed_length=True,
                initial_value=b"\x64",
            )
            # Keep strong references alive so GC never tears down GATT services.
            self._services = [hid_svc, bat_svc]
        except Exception as exc:
            print("WARN: BLE HID service init failed:", exc)
            self._services = []

    def _is_advertising(self):
        if not self.available:
            return False
        live = getattr(_bleio.adapter, "advertising", None)
        if live is not None:
            self.is_advertising = bool(live)
        return self.is_advertising

    @property
    def available(self):
        return _bleio is not None and hasattr(_bleio, "adapter")

    @property
    def needs_radio(self):
        """True whenever BLE Lock owns the radio (radar BLE scan should pause)."""
        return self.available and (self.state == "PAIRING" or self.enabled)

    @property
    def phone_disconnected(self):
        """True while armed & paired and the phone is away (cat should show Zzz)."""
        return self.enabled and self.has_bond and self.state in ("COUNTDOWN", "LOCKED")

    @property
    def countdown_s(self):
        if self.state != "COUNTDOWN":
            return 0
        rem_ms = ticks_diff(self._lock_deadline_ms, self._last_now_ms)
        if rem_ms <= 0:
            return 0
        return (rem_ms + 999) // 1000

    @property
    def pair_remaining_s(self):
        if self.state != "PAIRING":
            return 0
        rem_ms = ticks_diff(self._pair_deadline_ms, self._last_now_ms)
        if rem_ms <= 0:
            return 0
        return (rem_ms + 999) // 1000

    def _load_nvm(self):
        if microcontroller is None or getattr(microcontroller, "nvm", None) is None:
            return
        try:
            nvm = microcontroller.nvm
            if len(nvm) >= 3 and bytes(nvm[0:2]) == _NVM_MAGIC:
                flags = nvm[2]
                self.enabled = bool(flags & _FLAG_ENABLED)
                self.has_bond = bool(flags & _FLAG_HAS_BOND)
        except Exception:
            pass

    def _save_nvm(self):
        if microcontroller is None or getattr(microcontroller, "nvm", None) is None:
            return
        try:
            flags = (_FLAG_ENABLED if self.enabled else 0) | (
                _FLAG_HAS_BOND if self.has_bond else 0
            )
            microcontroller.nvm[0:3] = _NVM_MAGIC + bytes((flags,))
        except Exception:
            pass

    def _sync_idle_state(self):
        if not self.available:
            self.state = "UNAVAILABLE"
        elif not self.enabled:
            self.state = "OFF"
        elif not self.has_bond:
            self.state = "UNPAIRED"
        else:
            self.state = "PRESENT"

    def _stop_adv(self):
        if not self.available:
            return
        try:
            _bleio.adapter.stop_advertising()
        except Exception:
            pass
        self.is_advertising = False

    def _start_adv(self):
        if not self.available or self._is_advertising():
            return
        try:
            try:
                _bleio.adapter.stop_scan()
            except Exception:
                pass
            try:
                _bleio.adapter.name = self.device_name
            except Exception:
                pass
            _bleio.adapter.start_advertising(
                self.adv_data,
                scan_response=self.scan_resp,
                connectable=True,
                interval=0.1,
            )
            self.is_advertising = True
        except Exception as exc:
            print("WARN: BLE lock advertise failed:", exc)
            self.is_advertising = False

    def _disconnect_all(self):
        if not self.available:
            return
        for conn in list(getattr(_bleio.adapter, "connections", ())):
            try:
                conn.disconnect()
            except Exception:
                pass

    def _emit_status(self, now_ms):
        self._last_heartbeat_ms = now_ms
        print(
            "@MEOW_LOCK STATUS state={} enabled={} paired={} countdown={}".format(
                self.state,
                1 if self.enabled else 0,
                1 if self.has_bond else 0,
                self.countdown_s,
            )
        )

    def _emit_lock(self):
        print("@MEOW_LOCK LOCK")

    def toggle(self, now_ms):
        """Toggle PC Lock Guard ON/OFF."""
        self._last_now_ms = now_ms
        if not self.available:
            self.state = "UNAVAILABLE"
            self._emit_status(now_ms)
            return False

        self.enabled = not self.enabled
        self._save_nvm()
        if not self.enabled:
            self._stop_adv()
            self.state = "OFF"
        elif not self.has_bond:
            self.state = "UNPAIRED"
        else:
            # Will transition to PRESENT or COUNTDOWN on next update()
            self.state = "PRESENT"
        self._emit_status(now_ms)
        return self.enabled

    def start_pairing(self, now_ms):
        """Clear previous BLE bond and enter connectable pairing mode."""
        self._last_now_ms = now_ms
        if not self.available:
            self.state = "UNAVAILABLE"
            self._emit_status(now_ms)
            return False

        self._stop_adv()
        self._disconnect_all()
        try:
            _bleio.adapter.stop_scan()
        except Exception:
            pass
        if hasattr(_bleio.adapter, "erase_bonding"):
            try:
                _bleio.adapter.erase_bonding()
            except Exception as exc:
                print("WARN: erase_bonding failed:", exc)

        self.has_bond = False
        self._pair_attempted = False
        self._save_nvm()
        self.state = "PAIRING"
        self._pair_deadline_ms = now_ms + self.pair_timeout_s * 1000
        self._start_adv()
        self._emit_status(now_ms)
        return True

    def _active_connections(self):
        if not self.available:
            return []
        return [c for c in getattr(_bleio.adapter, "connections", ()) if getattr(c, "connected", False)]

    def update(self, now_ms):
        """Advance BLE lock state machine; returns event string or None."""
        self._last_now_ms = now_ms
        event = None

        if not self.available:
            self.state = "UNAVAILABLE"
        elif self.state == "PAIRING":
            conns = self._active_connections()
            if conns:
                conn = conns[0]
                if getattr(conn, "paired", False):
                    self.has_bond = True
                    self.enabled = True
                    self._save_nvm()
                    self._stop_adv()
                    self.state = "PRESENT"
                    self._emit_status(now_ms)
                    return "paired"
                if not self._pair_attempted:
                    self._pair_attempted = True
                    try:
                        conn.pair(bond=True)
                    except Exception as exc:
                        print("WARN: BLE pair failed:", exc)
                    if getattr(conn, "paired", False):
                        self.has_bond = True
                        self.enabled = True
                        self._save_nvm()
                        self._stop_adv()
                        self.state = "PRESENT"
                        self._emit_status(now_ms)
                        return "paired"
            else:
                self._pair_attempted = False
                if not self._is_advertising():
                    self._start_adv()
                if ticks_diff(now_ms, self._pair_deadline_ms) >= 0:
                    self._stop_adv()
                    self._sync_idle_state()
                    self._emit_status(now_ms)
                    return "pair_timeout"
        elif not self.enabled:
            if self._is_advertising():
                self._stop_adv()
            self.state = "OFF"
        elif not self.has_bond:
            if self._is_advertising():
                self._stop_adv()
            self.state = "UNPAIRED"
        else:
            conns = self._active_connections()
            if conns:
                if self._is_advertising():
                    self._stop_adv()
                if self.state != "PRESENT":
                    self.state = "PRESENT"
                    self._emit_status(now_ms)
                    return "reconnected"
            else:
                if not self._is_advertising():
                    self._start_adv()
                if self.state == "PRESENT" or self.state in ("OFF", "UNPAIRED"):
                    self.state = "COUNTDOWN"
                    self._lock_deadline_ms = now_ms + self.grace_s * 1000
                    self._emit_status(now_ms)
                    return "disconnected"
                if self.state == "COUNTDOWN" and ticks_diff(now_ms, self._lock_deadline_ms) >= 0:
                    self.state = "LOCKED"
                    self._emit_lock()
                    self._emit_status(now_ms)
                    return "lock"

        if ticks_diff(now_ms, self._last_heartbeat_ms) >= self.heartbeat_ms:
            self._emit_status(now_ms)

        return event

    def deinit(self):
        self._stop_adv()
