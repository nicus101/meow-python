"""Meow-Python entrypoint for ESP32-S3 N16R8 (CircuitPython).

Edit any file on the CIRCUITPY USB drive and press Save — CircuitPython
reloads automatically!
"""

import gc
import time
import busio

import config
from ble_lock import BlePhoneLock
from buttons import ticks_diff, ticks_ms
from inputs import InputManager
from pet import MeowPet
from radar import PresenceRadar
from rgb_led import RgbLedController
from st7789 import ST7789
from ui import MeowUI


VIEWS = ("face", "stats", "aura", "radar", "lock")


def init_display():
    spi = busio.SPI(
        clock=config.gpio(config.TFT_SCK_PIN),
        MOSI=config.gpio(config.TFT_MOSI_PIN),
    )
    return ST7789(
        spi,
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


def main():
    display = init_display()
    display.set_backlight(config.BL_ACTIVE)

    ui = MeowUI(display)
    ui.render_splash()

    led = RgbLedController(
        config.RGB_LED_PIN,
        order=config.RGB_ORDER,
        brightness=config.RGB_BRIGHTNESS,
    )
    input_mgr = InputManager(
        boot_pin=config.BTN_BOOT_PIN,
        aux_pin=config.BTN_AUX_PIN,
        touch_pet_pin=config.TOUCH_PET_PIN,
        touch_nav_pin=config.TOUCH_NAV_PIN,
        touch_lock_pin=config.TOUCH_LOCK_PIN,
        debounce_ms=config.DEBOUNCE_MS,
        double_click_ms=config.DOUBLE_CLICK_MS,
        long_press_ms=config.LONG_PRESS_MS,
        touch_calibration_samples=config.TOUCH_CALIBRATION_SAMPLES,
        touch_press_ratio=config.TOUCH_PRESS_RATIO,
        touch_release_ratio=config.TOUCH_RELEASE_RATIO,
        touch_min_delta=config.TOUCH_MIN_DELTA,
    )

    ble_lock = BlePhoneLock(
        device_name=config.LOCK_DEVICE_NAME,
        pair_timeout_s=config.LOCK_PAIR_TIMEOUT_S,
        grace_s=config.LOCK_GRACE_S,
        enabled_default=config.LOCK_ENABLED_DEFAULT,
        heartbeat_ms=config.LOCK_HEARTBEAT_MS,
    )

    radar = PresenceRadar(
        mode=config.RADAR_MODE,
        wifi_ssid=config.WIFI_SSID,
        wifi_password=config.WIFI_PASSWORD,
        wifi_sample_ms=config.WIFI_SAMPLE_MS,
        wifi_history_len=config.WIFI_HISTORY_LEN,
        wifi_motion_db=config.WIFI_MOTION_DB,
        wifi_activity_db=config.WIFI_ACTIVITY_DB,
        ble_scan_interval_ms=config.BLE_SCAN_INTERVAL_MS,
        ble_scan_timeout_s=config.BLE_SCAN_TIMEOUT_S,
        ble_ttl_ms=config.BLE_TTL_MS,
        ble_close_rssi=config.BLE_CLOSE_RSSI,
        ble_near_rssi=config.BLE_NEAR_RSSI,
        ble_approach_db=config.BLE_APPROACH_DB,
        hold_ms=config.RADAR_HOLD_MS,
    )

    now = ticks_ms()
    pet = MeowPet(start_ms=now)
    view_idx = 0
    frame_ms = max(25, 1000 // config.TARGET_FPS)

    gc.collect()
    print("Meow-Python (CircuitPython) ready!")
    print("  Input mode : {}".format(input_mgr.mode_label()))
    for name, info in input_mgr.touch_status().items():
        print(
            "  Touch {:<4} : GPIO {} baseline={} press>={}".format(
                name, info["pin"], info["baseline"], info["press_thresh"]
            )
        )
    print("  RGB LED    : GPIO {} ({})".format(config.RGB_LED_PIN, config.RGB_ORDER))
    print(
        "  Radar      : mode={} wifi={} ble={}".format(
            radar.mode, radar.wifi_state, radar.ble_state
        )
    )
    print(
        "  PC Lock    : state={} enabled={} paired={} name={}".format(
            ble_lock.state, ble_lock.enabled, ble_lock.has_bond, ble_lock.device_name
        )
    )
    print("  Free RAM   : {} bytes".format(gc.mem_free()))

    locked_sleep_active = False

    splash_end = now + config.SPLASH_MS
    while ticks_diff(splash_end, ticks_ms()) > 0:
        led.update(ticks_ms(), mood="happy", pulse_active=True)
        time.sleep(0.03)

    try:
        while True:
            frame_start = ticks_ms()

            for event in input_mgr.poll(frame_start):
                view = VIEWS[view_idx]
                if event == "cycle_view":
                    view_idx = (view_idx + 1) % len(VIEWS)
                elif event == "toggle_sleep":
                    pet.toggle_sleep(frame_start)
                    display.set_backlight(
                        config.BL_SLEEP if pet.is_sleeping else config.BL_ACTIVE
                    )
                elif event == "next_mood":
                    pet.next_mood(frame_start)
                    display.set_backlight(config.BL_ACTIVE)
                elif event == "toggle_lock":
                    armed = ble_lock.toggle(frame_start)
                    if not armed and locked_sleep_active:
                        locked_sleep_active = False
                        pet.set_sleeping(False, frame_start)
                        display.set_backlight(config.BL_ACTIVE)
                elif event == "pair_lock":
                    ble_lock.start_pairing(frame_start)
                    locked_sleep_active = False
                    pet.set_sleeping(False, frame_start)
                    display.set_backlight(config.BL_ACTIVE)
                    view_idx = VIEWS.index("lock")
                elif event == "cuddle":
                    if view == "radar":
                        radar.recalibrate()
                    else:
                        pet.cuddle(frame_start)
                        display.set_backlight(config.BL_ACTIVE)
                elif event == "interact":
                    if view == "face":
                        pet.pet(frame_start)
                        display.set_backlight(config.BL_ACTIVE)
                    elif view == "stats":
                        pet.feed(frame_start)
                        display.set_backlight(config.BL_ACTIVE)
                    elif view == "aura":
                        led.next_mode()
                    elif view == "radar":
                        radar.cycle_mode(frame_start)
                    elif view == "lock":
                        armed = ble_lock.toggle(frame_start)
                        if not armed and locked_sleep_active:
                            locked_sleep_active = False
                            pet.set_sleeping(False, frame_start)
                            display.set_backlight(config.BL_ACTIVE)

            radar.ble_paused = ble_lock.needs_radio
            lock_ev = ble_lock.update(frame_start)
            if lock_ev == "disconnected":
                locked_sleep_active = True
                pet.set_sleeping(True, frame_start)
                display.set_backlight(config.BL_ACTIVE)
                view_idx = VIEWS.index("face")
            elif lock_ev == "lock":
                locked_sleep_active = True
                pet.set_sleeping(True, frame_start)
                display.set_backlight(config.BL_SLEEP)
            elif lock_ev in ("reconnected", "paired"):
                locked_sleep_active = False
                pet.set_sleeping(False, frame_start)
                display.set_backlight(config.BL_ACTIVE)
                view_idx = VIEWS.index("face")

            alert = radar.update(frame_start)
            if alert is not None and not ble_lock.phone_disconnected:
                if pet.on_radar_motion(
                    frame_start,
                    source=alert,
                    cooldown_ms=config.RADAR_REACT_COOLDOWN_MS,
                ):
                    display.set_backlight(config.BL_ACTIVE)

            pet.update(frame_start)
            if ble_lock.state == "PAIRING":
                led.update(frame_start, mood="curious", pulse_active=True)
            elif ble_lock.state == "COUNTDOWN":
                led.update(frame_start, mood="grumpy", pulse_active=True)
            else:
                led.update(
                    frame_start,
                    mood=pet.mood,
                    pulse_active=(pet.hearts_active or pet.radar_alert_active),
                )

            view = VIEWS[view_idx]
            if view == "face":
                ui.render_face(pet, frame_start, ble_lock=ble_lock)
            elif view == "stats":
                ui.render_stats(pet, input_mgr, gc.mem_free())
            elif view == "aura":
                ui.render_aura(led, input_mgr)
            elif view == "radar":
                ui.render_radar(radar, input_mgr)
            else:
                ui.render_lock(ble_lock, input_mgr)

            spent = ticks_diff(ticks_ms(), frame_start)
            if spent < frame_ms:
                time.sleep((frame_ms - spent) / 1000.0)
    except KeyboardInterrupt:
        print("Stopped by user.")
    finally:
        ble_lock.deinit()
        radar.deinit()
        led.deinit()
        input_mgr.deinit()
        display.deinit()


if __name__ == "__main__":
    main()
