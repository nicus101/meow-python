#!/usr/bin/env python3
"""Cross-platform PC locker daemon for Meow-Python BLE Phone Proximity Lock.

Listens for `@MEOW_LOCK LOCK` messages sent by the ESP32-S3 over USB serial
when your paired phone disconnects past the grace countdown.

Requires only `pyserial`:
    pip install pyserial

Examples:
    python pc/pc_locker.py --notify-only
    python pc/pc_locker.py --dry-run
    python pc/pc_locker.py
    python pc/pc_locker.py --port COM8 --action lock
    python pc/pc_locker.py --action logoff --lock-on-unplug
"""

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    serial = None


def parse_protocol_line(line):
    """Parse a `@MEOW_LOCK ...` serial line into (event, fields) or None."""
    text = line.strip()
    if not text.startswith("@MEOW_LOCK "):
        return None
    parts = text.split()
    if len(parts) < 2:
        return None
    cmd = parts[1].upper()
    if cmd == "LOCK":
        return ("LOCK", {})
    if cmd == "STATUS":
        fields = {}
        for token in parts[2:]:
            if "=" in token:
                k, v = token.split("=", 1)
                fields[k] = v
        return ("STATUS", fields)
    return None


def find_esp32_port():
    """Auto-detect the CircuitPython ESP32-S3 USB serial port."""
    if serial is None:
        return None
    ports = list(serial.tools.list_ports.comports())
    for p in ports:
        hwid = (p.hwid or "").upper()
        desc = (p.description or "").upper()
        if "303A:8166" in hwid or "303A:" in hwid:
            return p.device
        if "CIRCUITPY" in desc or "ESP32" in desc:
            return p.device
    return None


def show_signal_info(platform_name=None, popup=True):
    """Display signal info in console (and optional OS popup) without locking."""
    plat = (platform_name or sys.platform).lower()
    stamp = time.strftime("%H:%M:%S")
    msg = "Lock signal received from Meow-Python! (notify-only mode - screen NOT locked)"
    print(f"[{stamp}] [INFO] {msg}", flush=True)

    if not popup:
        return True

    if plat.startswith("win"):
        def _win_popup():
            try:
                ctypes.windll.user32.MessageBoxW(
                    0, msg, "Meow-Python PC Lock", 0x40 | 0x40000
                )
            except Exception as exc:
                print(f"WARN: Popup failed: {exc}", flush=True)

        threading.Thread(target=_win_popup, daemon=True).start()
        return True

    if plat.startswith("linux") and shutil.which("notify-send"):
        subprocess.run(["notify-send", "Meow-Python PC Lock", msg], check=False)
        return True

    return True


def perform_lock_action(action="lock", dry_run=False, platform_name=None, popup=True):
    """Notify, lock the screen (default), or log off on Windows / Linux."""
    plat = (platform_name or sys.platform).lower()
    if action == "notify":
        return show_signal_info(platform_name=plat, popup=popup and not dry_run)

    if dry_run:
        print(f"[DRY-RUN] Would trigger {action!r} on platform {plat!r}", flush=True)
        return True

    if plat.startswith("win"):
        if action == "logoff":
            return bool(ctypes.windll.user32.ExitWindowsEx(0, 0))
        return bool(ctypes.windll.user32.LockWorkStation())

    if plat.startswith("linux"):
        if action == "logoff":
            user = os.getenv("USER")
            if user and shutil.which("loginctl"):
                res = subprocess.run(["loginctl", "terminate-user", user], check=False)
                return res.returncode == 0
            if shutil.which("gnome-session-quit"):
                res = subprocess.run(
                    ["gnome-session-quit", "--logout", "--no-prompt"], check=False
                )
                return res.returncode == 0
            return False

        candidates = [
            ["loginctl", "lock-session"],
            ["xdg-screensaver", "lock"],
            ["gnome-screensaver-command", "-l"],
            [
                "qdbus",
                "org.freedesktop.ScreenSaver",
                "/ScreenSaver",
                "Lock",
            ],
        ]
        for cmd in candidates:
            if shutil.which(cmd[0]):
                res = subprocess.run(cmd, check=False)
                if res.returncode == 0:
                    return True
        return False

    print(f"WARN: Unsupported platform {plat!r} for action {action!r}")
    return False


def run_daemon(
    port=None,
    baud=115200,
    action="lock",
    dry_run=False,
    lock_on_unplug=False,
    popup=True,
    verbose=False,
    max_seconds=None,
):
    """Continuously monitor the ESP32-S3 serial stream and execute lock commands."""
    if serial is None:
        raise SystemExit("pyserial is required: pip install pyserial")

    print(
        f"Meow-Python PC Locker started (action={action}, dry_run={dry_run}, "
        f"lock_on_unplug={lock_on_unplug}, popup={popup})",
        flush=True,
    )
    deadline = (time.monotonic() + max_seconds) if max_seconds is not None else None
    last_enabled = False
    was_connected = False

    try:
        while deadline is None or time.monotonic() < deadline:
            target_port = port or find_esp32_port()
            if not target_port:
                if was_connected and lock_on_unplug and last_enabled:
                    print("ESP32-S3 unplugged while armed — triggering action!", flush=True)
                    perform_lock_action(action=action, dry_run=dry_run, popup=popup)
                was_connected = False
                time.sleep(1.0)
                continue

            try:
                ser = serial.Serial()
                ser.port = target_port
                ser.baudrate = baud
                ser.timeout = 0.5
                ser.dsrdtr = False
                ser.rtscts = False
                # TinyUSB CDC (CircuitPython) only sends print() output when DTR=True.
                # Keep RTS=False so ESP32-S3 stays running without resetting.
                ser.dtr = True
                ser.rts = False
                ser.open()
            except Exception as exc:
                print(f"Waiting for {target_port}: {exc}", flush=True)
                time.sleep(1.5)
                continue

            print(f"Connected to {target_port}", flush=True)
            was_connected = True
            try:
                while deadline is None or time.monotonic() < deadline:
                    raw = ser.readline()
                    if not raw:
                        continue
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    parsed = parse_protocol_line(line)
                    if parsed is None:
                        if verbose:
                            print(f"[RAW] {line}", flush=True)
                        continue
                    kind, fields = parsed
                    if kind == "STATUS":
                        last_enabled = fields.get("enabled") == "1"
                        print(
                            f"[STATUS] state={fields.get('state')} "
                            f"enabled={fields.get('enabled')} "
                            f"paired={fields.get('paired')} "
                            f"countdown={fields.get('countdown')}",
                            flush=True,
                        )
                    elif kind == "LOCK":
                        print(f"[LOCK] Received signal (action={action})", flush=True)
                        ok = perform_lock_action(
                            action=action, dry_run=dry_run, popup=popup
                        )
                        print(f"[LOCK] Result: {'OK' if ok else 'FAILED'}", flush=True)
            except Exception as exc:
                print(f"Serial link lost ({target_port}): {exc}", flush=True)
                if lock_on_unplug and last_enabled:
                    print("ESP32-S3 disconnected while armed — triggering action!", flush=True)
                    perform_lock_action(action=action, dry_run=dry_run, popup=popup)
            finally:
                try:
                    ser.close()
                except Exception:
                    pass
    except KeyboardInterrupt:
        print("\nStopped by user.", flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Lock or log off Windows/Linux when Meow-Python loses your paired phone."
    )
    parser.add_argument("--port", default=None, help="Serial port (default: auto-detect)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    parser.add_argument(
        "--action",
        choices=("lock", "logoff", "notify"),
        default="lock",
        help="Action when phone leaves: lock (default), logoff, or notify only",
    )
    parser.add_argument(
        "--notify-only",
        action="store_true",
        help="Shorthand for --action notify (show info only, never lock screen)",
    )
    parser.add_argument(
        "--no-popup",
        action="store_true",
        help="In notify mode, print to console only without OS popup notification",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Log triggers without actually locking or logging off",
    )
    parser.add_argument(
        "--lock-on-unplug",
        action="store_true",
        help="Also trigger action if the ESP32-S3 is unplugged while Guard is ON",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Also print raw non-protocol serial lines from the ESP32-S3",
    )
    parser.add_argument(
        "--max-seconds",
        type=float,
        default=None,
        help="Optional runtime cap (useful for testing)",
    )
    args = parser.parse_args()
    action = "notify" if args.notify_only else args.action
    run_daemon(
        port=args.port,
        baud=args.baud,
        action=action,
        dry_run=args.dry_run,
        lock_on_unplug=args.lock_on_unplug,
        popup=not args.no_popup,
        verbose=args.verbose,
        max_seconds=args.max_seconds,
    )


if __name__ == "__main__":
    main()
