"""Persist the last-paired Switch's MAC for one-shot reconnects.

After the first successful pair, we save the Switch's Bluetooth
address. On subsequent runs nxbt's ``reconnect_address`` parameter
makes the controller attempt to connect *to that Switch directly*
instead of advertising and waiting for any Switch to find us — so the
user no longer has to navigate to *Change Grip/Order* every time.

Storage: ``~/.config/pyprocontroller/switch.json`` (or under
``$XDG_CONFIG_HOME`` if that's set). Plain JSON so the user can
inspect / edit / delete by hand.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


_CONFIG_DIR = (
    Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    / "pyprocontroller"
)
_SWITCH_FILE = _CONFIG_DIR / "switch.json"


def load_mac() -> str | None:
    if not _SWITCH_FILE.exists():
        return None
    try:
        data = json.loads(_SWITCH_FILE.read_text(encoding="utf-8"))
        mac = data.get("mac")
        if isinstance(mac, str) and len(mac) == 17:
            return mac
    except (OSError, json.JSONDecodeError):
        pass
    return None


def save_mac(mac: str) -> None:
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _SWITCH_FILE.write_text(
        json.dumps({"mac": mac}, indent=2),
        encoding="utf-8",
    )


def forget_mac() -> bool:
    """Delete the saved MAC. Returns True if a file was removed."""
    if _SWITCH_FILE.exists():
        _SWITCH_FILE.unlink()
        return True
    return False


def find_connected_switch_mac() -> str | None:
    """Look up the BlueZ entry for any currently-connected device whose
    alias contains ``Nintendo Switch`` and return its MAC. Used right
    after pairing to harvest the address for the next session.
    """
    try:
        import dbus
    except ImportError:
        return None
    try:
        bus = dbus.SystemBus()
        manager = dbus.Interface(
            bus.get_object("org.bluez", "/"),
            "org.freedesktop.DBus.ObjectManager",
        )
        objects = manager.GetManagedObjects()
    except dbus.DBusException:
        return None
    for _path, interfaces in objects.items():
        device = interfaces.get("org.bluez.Device1")
        if device is None:
            continue
        if not bool(device.get("Connected", False)):
            continue
        alias = str(device.get("Alias", ""))
        if "Nintendo Switch" in alias:
            address = device.get("Address")
            if address:
                return str(address)
    return None
