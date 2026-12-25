"""Host-side unit tests for Meow-Python (CircuitPython edition)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
PC = os.path.join(ROOT, "pc")
TESTS = os.path.join(ROOT, "tests")

for path in (TESTS, SRC, PC):
    if path not in sys.path:
        sys.path.insert(0, path)

import mocks

mocks.install_mocks()

import config
import pc_locker
from ble_lock import BlePhoneLock, build_adv_packets
from buttons import Button, ticks_diff
from inputs import InputManager
from pet import AWAKE_MOODS, MOODS, MeowPet
from radar import PresenceRadar
from rgb_led import MODE_IDS, RgbLedController, hsv_to_rgb
from st7789 import ST7789, build_init_sequence, rgb_tuple_to_hex
from touch import TouchSensor
from ui import IDX_BG, IDX_HALO, IDX_SWATCH, MeowUI


class TestST7789Driver(unittest.TestCase):
    def setUp(self):
        mocks.reset_mocks()
        self.spi = mocks.MockSPI(clock=config.gpio(12), MOSI=config.gpio(11))
        self.tft = ST7789(
            self.spi,
            width=config.TFT_WIDTH,
            height=config.TFT_HEIGHT,
            dc=config.gpio(config.TFT_DC_PIN),
            rst=config.gpio(config.TFT_RST_PIN),
            cs=config.gpio(config.TFT_CS_PIN),
            bl=config.gpio(config.TFT_BL_PIN),
            rotation=config.TFT_ROTATION,
            colstart=config.TFT_COLSTART,
            rowstart=config.TFT_ROWSTART,
            inversion=config.TFT_INVERSION,
            bgr=config.TFT_BGR,
            baudrate=config.TFT_BAUDRATE,
        )

    def test_init_sequence_and_bus_display_config(self):
        seq = build_init_sequence(inversion=True, bgr=False)
        self.assertIn(b"\x01\x80\x96", seq)      # SWRESET
        self.assertIn(b"\x11\x80\xff", seq)      # SLPOUT
        self.assertIn(b"\x3a\x81\x55\x0a", seq)  # COLMOD 16-bit
        self.assertIn(b"\x21\x00", seq)          # INVON
        self.assertIn(b"\x29\x80\xff", seq)      # DISPON

        seq_bgr_no_inv = build_init_sequence(inversion=False, bgr=True)
        self.assertIn(b"\x36\x01\x08", seq_bgr_no_inv)
        self.assertIn(b"\x20\x00", seq_bgr_no_inv)

        disp = self.tft.display
        self.assertEqual((disp.width, disp.height), (320, 170))
        self.assertEqual((disp.colstart, disp.rowstart), (35, 0))
        self.assertEqual(disp.rotation, 90)
        self.assertFalse(disp.auto_refresh)
        self.assertIsNotNone(disp.root_group)

    def test_drawing_and_clamping(self):
        self.tft.fill(IDX_BG)
        self.tft.fill_rect(-10, -5, 25, 20, 3)
        self.assertEqual(self.tft.bitmap[0, 0], 3)
        self.assertEqual(self.tft.bitmap[14, 14], 3)
        self.assertEqual(self.tft.bitmap[15, 14], IDX_BG)

        # Out-of-bounds line endpoints are clamped safely for bitmaptools
        self.tft.line(-20, 80, 400, 80, 5)
        self.assertEqual(self.tft.bitmap[0, 80], 5)
        self.assertEqual(self.tft.bitmap[319, 80], 5)

        self.tft.text("MEOW", 10, 10, 7, scale=2)
        self.assertTrue(any(px == 7 for px in self.tft.bitmap.data))

    def test_backlight_and_hex_helper(self):
        self.assertEqual(rgb_tuple_to_hex((255, 128, 0)), 0xFF8000)
        self.tft.set_backlight(0.12)
        self.assertAlmostEqual(self.tft.display.brightness, 0.12)
        self.tft.set_backlight(150)
        self.assertEqual(self.tft.display.brightness, 1.0)
        self.tft.set_backlight(-5)
        self.assertEqual(self.tft.display.brightness, 0.0)


class TestButton(unittest.TestCase):
    def setUp(self):
        mocks.reset_mocks()

    def test_29bit_ticks_diff_wrap(self):
        period = 1 << 29
        self.assertEqual(ticks_diff(5, period - 5), 10)
        self.assertEqual(ticks_diff(period - 5, 5), -10)

    def _press_release(self, btn, dio, t, hold_ms):
        events = []
        dio.value = False
        events.append(btn.poll(t))
        events.append(btn.poll(t + 35))
        events.append(btn.poll(t + 35 + hold_ms))
        dio.value = True
        events.append(btn.poll(t + 40 + hold_ms))
        events.append(btn.poll(t + 80 + hold_ms))
        return [e for e in events if e is not None]

    def test_short_double_long_and_no_double(self):
        btn = Button(config.gpio(0), debounce_ms=30, double_click_ms=280, long_press_ms=700)
        dio = mocks.MockDigitalInOut.instances[0]

        self.assertEqual(self._press_release(btn, dio, 0, 80), [])
        self.assertEqual(btn.poll(500), "short")

        self.assertEqual(self._press_release(btn, dio, 1000, 60), [])
        self.assertEqual(self._press_release(btn, dio, 1200, 60), ["double"])

        dio.value = False
        btn.poll(2000)
        self.assertIsNone(btn.poll(2040))
        self.assertEqual(btn.poll(2800), "long")
        self.assertIsNone(btn.poll(3200))
        dio.value = True
        btn.poll(3250)

        btn2 = Button(config.gpio(6), enable_double_click=False)
        dio2 = mocks.MockDigitalInOut.instances[6]
        self.assertEqual(self._press_release(btn2, dio2, 0, 80), ["short"])
        btn.deinit()
        btn2.deinit()
        self.assertTrue(dio.deinited)


class TestTouchSensor(unittest.TestCase):
    def setUp(self):
        mocks.reset_mocks()

    def test_esp32s3_rising_touch_and_hysteresis(self):
        mocks.MockTouchIn.values[1] = 20000
        ts = TouchSensor(
            config.gpio(1),
            pin_label=1,
            calibration_samples=8,
            press_ratio=1.20,
            release_ratio=1.08,
            min_delta=1000,
        )
        self.assertEqual(ts.baseline, 20000)
        self.assertEqual(ts.press_thresh, 24000)
        self.assertEqual(ts.release_thresh, 21600)

        # Falling value MUST NOT trigger touch on ESP32-S3
        mocks.MockTouchIn.values[1] = 10000
        self.assertIsNone(ts.poll(100))
        self.assertFalse(ts.is_touched)

        mocks.MockTouchIn.values[1] = 26000
        self.assertIsNone(ts.poll(200))
        self.assertTrue(ts.is_touched)

        mocks.MockTouchIn.values[1] = 22500
        self.assertIsNone(ts.poll(300))
        self.assertTrue(ts.is_touched)

        mocks.MockTouchIn.values[1] = 20200
        self.assertEqual(ts.poll(350), "short")
        self.assertFalse(ts.is_touched)

    def test_long_touch_and_baseline_drift(self):
        mocks.MockTouchIn.values[5] = 20000
        ts = TouchSensor(config.gpio(5), pin_label=5, calibration_samples=4, long_press_ms=700)

        mocks.MockTouchIn.values[5] = 20640
        ts.poll(600)
        self.assertGreater(ts.baseline, 20000)

        mocks.MockTouchIn.values[5] = 28000
        self.assertIsNone(ts.poll(1000))
        self.assertEqual(ts.poll(1750), "long")
        self.assertIsNone(ts.poll(2200))
        ts.deinit()


class TestInputManager(unittest.TestCase):
    def setUp(self):
        mocks.reset_mocks()

    def test_touch_and_boot_event_routing(self):
        mocks.MockTouchIn.values[1] = 20000
        mocks.MockTouchIn.values[5] = 22000
        mgr = InputManager(boot_pin=0, aux_pin=None, touch_pet_pin=1, touch_nav_pin=5)
        self.assertEqual(mgr.mode_label(), "TOUCH+BOOT")

        mocks.MockTouchIn.values[1] = 27000
        mgr.poll(100)
        mocks.MockTouchIn.values[1] = 20000
        self.assertEqual(mgr.poll(250), ["interact"])

        mocks.MockTouchIn.values[1] = 28000
        mgr.poll(400)
        self.assertEqual(mgr.poll(1200), ["cuddle"])
        mocks.MockTouchIn.values[1] = 20000
        mgr.poll(1300)

        mocks.MockTouchIn.values[5] = 30000
        mgr.poll(1500)
        mocks.MockTouchIn.values[5] = 22000
        self.assertEqual(mgr.poll(1650), ["cycle_view"])

        mocks.MockTouchIn.values[5] = 30000
        mgr.poll(1800)
        self.assertEqual(mgr.poll(2600), ["next_mood"])
        mocks.MockTouchIn.values[5] = 22000
        mgr.poll(2700)

        status = mgr.touch_status()
        self.assertEqual(status["pet"]["pin"], 1)
        self.assertEqual(status["nav"]["pin"], 5)
        mgr.deinit()

    def test_graceful_fallback_when_touch_unavailable(self):
        mocks.MockTouchIn.raise_on_init = True
        mgr = InputManager(boot_pin=0, aux_pin=6, touch_pet_pin=1, touch_nav_pin=5)
        self.assertEqual(mgr.mode_label(), "2-BTN")
        self.assertEqual(mgr.touch_status(), {})
        mgr.deinit()


class TestRgbLedController(unittest.TestCase):
    def setUp(self):
        mocks.reset_mocks()

    def test_hsv_and_grb_rgb_ordering(self):
        self.assertEqual(hsv_to_rgb(0, 1.0, 1.0), (255, 0, 0))
        self.assertEqual(hsv_to_rgb(120, 1.0, 1.0), (0, 255, 0))
        self.assertEqual(hsv_to_rgb(240, 1.0, 1.0), (0, 0, 255))

        led_grb = RgbLedController(48, order="GRB", brightness=0.5)
        led_grb.update(0, mood="grumpy")
        r, g, b = led_grb.current_rgb()
        pin_num, data = mocks.NEOPIXEL_WRITE.writes[-1]
        self.assertEqual(pin_num, 48)
        self.assertEqual(data, bytes((int(g * 0.5), int(r * 0.5), int(b * 0.5))))

        led_rgb = RgbLedController(38, order="RGB", brightness=0.5)
        led_rgb.update(0, mood="grumpy")
        r2, g2, b2 = led_rgb.current_rgb()
        pin_num2, data2 = mocks.NEOPIXEL_WRITE.writes[-1]
        self.assertEqual(pin_num2, 38)
        self.assertEqual(data2, bytes((int(r2 * 0.5), int(g2 * 0.5), int(b2 * 0.5))))

        led_grb.deinit()
        led_rgb.deinit()

    def test_all_modes_and_off(self):
        led = RgbLedController(48, order="GRB", brightness=0.25)
        seen = []
        for _ in MODE_IDS:
            seen.append(led.mode)
            rgb = led.update(1234, mood="happy", pulse_active=False)
            self.assertEqual(len(rgb), 3)
            led.next_mode()
        self.assertEqual(tuple(seen), MODE_IDS)
        led.off()
        self.assertEqual(led.current_rgb(), (0, 0, 0))
        led.deinit()


class TestPetAndUI(unittest.TestCase):
    def setUp(self):
        mocks.reset_mocks()
        self.spi = mocks.MockSPI(clock=config.gpio(12), MOSI=config.gpio(11))
        self.tft = ST7789(
            self.spi,
            width=config.TFT_WIDTH,
            height=config.TFT_HEIGHT,
            dc=config.gpio(config.TFT_DC_PIN),
            rst=config.gpio(config.TFT_RST_PIN),
            cs=config.gpio(config.TFT_CS_PIN),
            bl=config.gpio(config.TFT_BL_PIN),
            rotation=config.TFT_ROTATION,
            colstart=config.TFT_COLSTART,
            rowstart=config.TFT_ROWSTART,
        )
        self.ui = MeowUI(self.tft)
        self.pet = MeowPet(start_ms=0)
        mocks.MockTouchIn.values[1] = 20000
        mocks.MockTouchIn.values[5] = 21000
        self.input_mgr = InputManager(boot_pin=0, aux_pin=None, touch_pet_pin=1, touch_nav_pin=5)
        self.led = RgbLedController(48, order="GRB", brightness=0.25)

    def test_pet_actions_and_mood_cycling(self):
        self.pet.pet(100)
        self.assertEqual(self.pet.mood, "purring")
        self.assertTrue(self.pet.hearts_active)

        self.pet.cuddle(200)
        self.assertTrue(self.pet.cuddle_burst)
        self.assertEqual(self.pet.pet_count, 3)

        self.pet.toggle_sleep(300)
        self.assertTrue(self.pet.is_sleeping)
        self.pet.toggle_sleep(400)
        self.assertFalse(self.pet.is_sleeping)

        visited = set()
        for i in range(len(AWAKE_MOODS)):
            self.pet.next_mood(500 + i * 100)
            visited.add(self.pet.mood)
        self.assertEqual(visited, set(AWAKE_MOODS))

        self.pet.feed(1200)
        self.assertGreaterEqual(self.pet.energy, 90)
        self.pet.update(35000)
        self.assertGreaterEqual(self.pet.uptime_s, 35)

    def test_render_all_views_and_moods(self):
        self.ui.render_splash()
        self.assertEqual(self.tft.display.refresh_count, 1)

        for mood in MOODS:
            self.pet.mood = mood
            self.pet.is_sleeping = mood == "sleeping"
            self.pet.blink_active = mood in ("happy", "sleeping")
            self.pet.heart_until_ms = 5000 if mood == "purring" else 0
            self.pet.cuddle_burst = mood == "purring"
            self.ui.render_face(self.pet, now_ms=100)
            self.assertNotEqual(self.tft.palette[IDX_HALO], 0)

        self.ui.render_stats(self.pet, self.input_mgr, mem_free=8 * 1024 * 1024)
        for _ in MODE_IDS:
            rgb = self.led.update(1000, mood="happy")
            self.ui.render_aura(self.led, self.input_mgr)
            self.assertEqual(self.tft.palette[IDX_SWATCH], rgb_tuple_to_hex(rgb))
            self.led.next_mode()

        radar = PresenceRadar(mode="both", wifi_ssid="HomeNet", wifi_password="pw")
        mocks.BLE_ADAPTER.entries = [mocks.MockScanEntry(b"\x01\x02\x03\x04\x05\x06", -58)]
        radar.update(2000)
        radar.update(2200)
        self.ui.render_radar(radar, self.input_mgr)
        radar.cycle_mode(2400)
        self.ui.render_radar(radar, self.input_mgr)
        radar.cycle_mode(2600)
        self.ui.render_radar(radar, self.input_mgr)
        radar.deinit()

        lock = BlePhoneLock(device_name="Meow-S3 Lock", grace_s=10)
        self.ui.render_lock(lock, self.input_mgr)
        lock.start_pairing(3000)
        self.ui.render_lock(lock, self.input_mgr)
        self.ui.render_face(self.pet, now_ms=3100, ble_lock=lock)
        lock.deinit()

    def test_n16r8_pinout_avoids_reserved_gpios(self):
        reserved = set(range(26, 38)) | {3, 19, 20, 43, 44, 45, 46}
        used = {
            config.TFT_SCK_PIN,
            config.TFT_MOSI_PIN,
            config.TFT_CS_PIN,
            config.TFT_DC_PIN,
            config.TFT_RST_PIN,
            config.TFT_BL_PIN,
            config.BTN_BOOT_PIN,
            config.TOUCH_PET_PIN,
            config.TOUCH_NAV_PIN,
            config.TOUCH_LOCK_PIN,
            config.RGB_LED_PIN,
        }
        used.discard(None)
        self.assertEqual(config.TOUCH_PET_PIN, 1)
        self.assertEqual(config.TOUCH_NAV_PIN, 5)
        self.assertEqual(config.TOUCH_LOCK_PIN, 8)
        self.assertEqual(used & reserved, set())


class TestPresenceRadar(unittest.TestCase):
    def setUp(self):
        mocks.reset_mocks()
        os.environ.pop("CIRCUITPY_WIFI_SSID", None)
        os.environ.pop("CIRCUITPY_WIFI_PASSWORD", None)

    def test_wifi_only_no_creds_graceful(self):
        radar = PresenceRadar(mode="wifi")
        self.assertEqual(radar.wifi_state, "no_creds")
        self.assertEqual(radar.ble_state, "off")
        self.assertIsNone(radar.update(500))
        self.assertEqual(mocks.BLE_ADAPTER.scan_calls, 0)

    def test_wifi_rssi_motion_and_recalibrate(self):
        radar = PresenceRadar(mode="wifi", wifi_ssid="CatWiFi", wifi_password="meow")
        self.assertEqual(radar.wifi_state, "connected")

        # Initial baseline sample
        mocks.WIFI_RADIO.ap_info.rssi = -52
        self.assertIsNone(radar.update(1000))
        self.assertAlmostEqual(radar.wifi_baseline, -52.0)

        # Steady signal stays calm
        mocks.WIFI_RADIO.ap_info.rssi = -52
        self.assertIsNone(radar.update(1200))
        self.assertFalse(radar.wifi_motion)

        # Sudden dip triggers motion edge once
        mocks.WIFI_RADIO.ap_info.rssi = -58
        self.assertEqual(radar.update(1400), "wifi")
        self.assertTrue(radar.wifi_motion)
        # Held motion does not re-emit edge alert
        self.assertIsNone(radar.update(1600))

        radar.recalibrate()
        self.assertFalse(radar.wifi_motion)
        self.assertAlmostEqual(radar.wifi_baseline, -58.0)

    def test_ble_only_proximity_ttl_and_approach_edge(self):
        radar = PresenceRadar(mode="ble", ble_close_rssi=-62, ble_near_rssi=-78, ble_ttl_ms=6000)
        self.assertEqual(radar.wifi_state, "off")
        self.assertEqual(radar.ble_state, "ready")

        # Far device seen: no approach alert yet
        mocks.BLE_ADAPTER.entries = [mocks.MockScanEntry(b"\xaa\xbb\xcc\x00\x00\x01", -82)]
        self.assertIsNone(radar.update(2000))
        self.assertEqual(radar.ble_count, 1)
        self.assertEqual(radar.ble_zone, "FAR")
        self.assertGreaterEqual(mocks.BLE_ADAPTER.stop_calls, 1)

        # Same device moves much closer -> triggers approach edge
        mocks.BLE_ADAPTER.entries = [mocks.MockScanEntry(b"\xaa\xbb\xcc\x00\x00\x01", -58)]
        self.assertEqual(radar.update(4000), "ble")
        self.assertEqual(radar.ble_zone, "CLOSE")
        self.assertTrue(radar.ble_motion)

        # Stays stationary close -> no repeated alert
        self.assertIsNone(radar.update(6000))

        # Device disappears past TTL -> pruned
        mocks.BLE_ADAPTER.entries = []
        self.assertIsNone(radar.update(13000))
        self.assertEqual(radar.ble_count, 0)
        self.assertEqual(radar.ble_zone, "NONE")

    def test_mode_cycling_and_pet_reaction_cooldown(self):
        radar = PresenceRadar(mode="both", wifi_ssid="CatWiFi", wifi_password="meow")
        self.assertEqual(radar.mode, "both")
        self.assertEqual(radar.cycle_mode(100), "wifi")
        self.assertEqual(radar.cycle_mode(200), "ble")
        self.assertEqual(radar.cycle_mode(300), "both")

        pet = MeowPet(start_ms=0)
        pet.toggle_sleep(1000)
        self.assertTrue(pet.is_sleeping)
        self.assertTrue(pet.on_radar_motion(2000, source="ble", cooldown_ms=6000))
        self.assertFalse(pet.is_sleeping)
        self.assertEqual(pet.mood, "curious")
        self.assertTrue(pet.radar_alert_active)
        # Cooldown blocks rapid re-triggers
        self.assertFalse(pet.on_radar_motion(3000, source="wifi", cooldown_ms=6000))
        self.assertTrue(pet.on_radar_motion(9000, source="wifi", cooldown_ms=6000))


class TestBlePhoneLock(unittest.TestCase):
    def setUp(self):
        mocks.reset_mocks()

    def test_pairing_disconnect_countdown_lock_and_reconnect(self):
        adv, resp = build_adv_packets("Meow-S3 Lock")
        self.assertIn(b"\x02\x01\x06", adv)
        self.assertIn(b"\x03\x19\x80\x01", adv)
        self.assertIn(b"\x12\x18", adv)
        self.assertIn(b"Meow-S3 Lock", resp)

        lock = BlePhoneLock(device_name="Meow-S3 Lock", pair_timeout_s=60, grace_s=10)
        svc_uuids = {s.uuid.value for s in mocks.MockService.instances}
        self.assertIn(0x1812, svc_uuids)
        self.assertIn(0x180F, svc_uuids)
        self.assertEqual(lock.state, "OFF")
        self.assertFalse(lock.needs_radio)

        # Enter pairing mode (hold T8)
        self.assertTrue(lock.start_pairing(0))
        self.assertEqual(lock.state, "PAIRING")
        self.assertTrue(lock.needs_radio)
        self.assertTrue(mocks.BLE_ADAPTER.advertising)
        self.assertEqual(mocks.BLE_ADAPTER.erase_bonding_calls, 1)

        # Phone connects & bonds
        conn = mocks.MockConnection(connected=True, paired=False)
        mocks.BLE_ADAPTER.connections = [conn]
        self.assertEqual(lock.update(1000), "paired")
        self.assertEqual(conn.pair_calls, 1)
        self.assertTrue(lock.has_bond)
        self.assertTrue(lock.enabled)
        self.assertEqual(lock.state, "PRESENT")
        self.assertFalse(lock.phone_disconnected)

        # Phone disconnects -> starts 10s countdown & cat should sleep (Zzz)
        mocks.BLE_ADAPTER.connections = []
        self.assertEqual(lock.update(5000), "disconnected")
        self.assertEqual(lock.state, "COUNTDOWN")
        self.assertTrue(lock.phone_disconnected)
        self.assertEqual(lock.countdown_s, 10)

        # Reconnect before timeout cancels lock
        mocks.BLE_ADAPTER.connections = [mocks.MockConnection(connected=True, paired=True)]
        self.assertEqual(lock.update(8000), "reconnected")
        self.assertEqual(lock.state, "PRESENT")
        self.assertFalse(lock.phone_disconnected)

        # Disconnect again and let 10s expire -> single-shot LOCK
        mocks.BLE_ADAPTER.connections = []
        self.assertEqual(lock.update(10000), "disconnected")
        self.assertIsNone(lock.update(15000))
        self.assertEqual(lock.countdown_s, 5)
        self.assertEqual(lock.update(20000), "lock")
        self.assertEqual(lock.state, "LOCKED")
        self.assertTrue(lock.phone_disconnected)
        # Does not re-emit LOCK repeatedly
        self.assertIsNone(lock.update(25000))

        # State persists in NVM across restart
        lock2 = BlePhoneLock(device_name="Meow-S3 Lock", grace_s=10)
        self.assertTrue(lock2.enabled)
        self.assertTrue(lock2.has_bond)

    def test_radar_ble_pauses_while_lock_active(self):
        radar = PresenceRadar(mode="ble")
        radar.ble_paused = True
        self.assertIsNone(radar.update(5000))
        self.assertEqual(radar.ble_state, "paused")
        self.assertEqual(radar.ble_zone, "PAUSED")
        self.assertEqual(mocks.BLE_ADAPTER.scan_calls, 0)

    def test_touch_lock_input_events(self):
        mocks.MockTouchIn.values[8] = 15000
        mgr = InputManager(boot_pin=0, touch_pet_pin=1, touch_nav_pin=5, touch_lock_pin=8)
        mocks.MockTouchIn.values[8] = 22000
        mgr.poll(100)
        mocks.MockTouchIn.values[8] = 15000
        self.assertEqual(mgr.poll(250), ["toggle_lock"])
        mocks.MockTouchIn.values[8] = 22000
        mgr.poll(400)
        self.assertEqual(mgr.poll(1200), ["pair_lock"])
        self.assertIn("lock", mgr.touch_status())
        self.assertIn("press_thresh", mgr.touch_status()["lock"])
        mgr.deinit()


class TestPcLocker(unittest.TestCase):
    def test_protocol_parser_and_dry_run_action(self):
        self.assertEqual(pc_locker.parse_protocol_line("@MEOW_LOCK LOCK"), ("LOCK", {}))
        self.assertEqual(
            pc_locker.parse_protocol_line("@MEOW_LOCK STATUS state=COUNTDOWN enabled=1 paired=1 countdown=7"),
            ("STATUS", {"state": "COUNTDOWN", "enabled": "1", "paired": "1", "countdown": "7"}),
        )
        self.assertIsNone(pc_locker.parse_protocol_line("Meow-Python ready!"))
        self.assertTrue(pc_locker.perform_lock_action(action="lock", dry_run=True, platform_name="win32"))
        self.assertTrue(pc_locker.perform_lock_action(action="logoff", dry_run=True, platform_name="linux"))
        self.assertTrue(pc_locker.perform_lock_action(action="notify", dry_run=False, platform_name="win32", popup=False))
        self.assertTrue(pc_locker.perform_lock_action(action="notify", dry_run=False, platform_name="linux", popup=False))


if __name__ == "__main__":
    unittest.main()
