"""BlueZ Agent that auto-approves all authorisation requests.

Without this, every connection between the host and the Switch triggers
the desktop's Bluetooth dialog ("«Nintendo Switch» is requesting
access"). Even when the user clicks "Trust and authorize", the trust
flag does not always survive nxbt's connection churn (the Switch entry
gets re-bonded, etc.), so the prompt comes back next session.

We register our own ``NoInputNoOutput`` agent on the system bus right
before nxbt starts pairing. Three things change:

1. ``RequestAuthorization`` and ``AuthorizeService`` are answered
   silently by us — the desktop dialog never appears.
2. We set the device's ``Trusted`` D-Bus property to ``True`` on every
   ``AuthorizeService`` call. That writes the flag to
   ``/var/lib/bluetooth/<adapter>/<switch>/info`` so the trust
   persists on disk for future sessions, even when our agent isn't
   running.
3. On exit we ``UnregisterAgent`` so the desktop's normal agent can
   take over again.

The whole thing requires a glib main loop to receive method calls; we
run one in a daemon thread.
"""
from __future__ import annotations

import logging
import threading

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib


_log = logging.getLogger(__name__)

BLUEZ_BUS = "org.bluez"
BLUEZ_PATH = "/org/bluez"
AGENT_INTERFACE = "org.bluez.Agent1"
AGENT_MANAGER_INTERFACE = "org.bluez.AgentManager1"
DEVICE_INTERFACE = "org.bluez.Device1"
PROPS_INTERFACE = "org.freedesktop.DBus.Properties"
AGENT_PATH = "/io/github/AndrSator/pyprocontroller/agent"


class _AutoApproveAgent(dbus.service.Object):
    @dbus.service.method(AGENT_INTERFACE, in_signature="", out_signature="")
    def Release(self) -> None:
        pass

    @dbus.service.method(AGENT_INTERFACE, in_signature="os", out_signature="")
    def AuthorizeService(self, device_path: str, uuid: str) -> None:
        # Silently approve, and persist the trust on disk so next session
        # doesn't even need an agent.
        try:
            bus = dbus.SystemBus()
            obj = bus.get_object(BLUEZ_BUS, device_path)
            props = dbus.Interface(obj, PROPS_INTERFACE)
            props.Set(DEVICE_INTERFACE, "Trusted", True)
            _log.info(
                "Auto-approved %s for service %s; marked Trusted.",
                device_path, uuid,
            )
        except dbus.DBusException as exc:
            _log.warning("Could not set Trusted on %s: %s", device_path, exc)

    @dbus.service.method(AGENT_INTERFACE, in_signature="o", out_signature="s")
    def RequestPinCode(self, device_path: str) -> str:
        return "0000"

    @dbus.service.method(AGENT_INTERFACE, in_signature="o", out_signature="u")
    def RequestPasskey(self, device_path: str) -> "dbus.UInt32":
        return dbus.UInt32(0)

    @dbus.service.method(AGENT_INTERFACE, in_signature="ouq", out_signature="")
    def DisplayPasskey(
        self, device_path: str, passkey: int, entered: int,
    ) -> None:
        pass

    @dbus.service.method(AGENT_INTERFACE, in_signature="os", out_signature="")
    def DisplayPinCode(self, device_path: str, pincode: str) -> None:
        pass

    @dbus.service.method(AGENT_INTERFACE, in_signature="ou", out_signature="")
    def RequestConfirmation(self, device_path: str, passkey: int) -> None:
        pass

    @dbus.service.method(AGENT_INTERFACE, in_signature="o", out_signature="")
    def RequestAuthorization(self, device_path: str) -> None:
        # Auto-approve.
        pass

    @dbus.service.method(AGENT_INTERFACE, in_signature="", out_signature="")
    def Cancel(self) -> None:
        pass


class AutoApproveAgentRunner:
    """Lifecycle wrapper. Use as a context manager around the part of
    your program where you want auto-approval active, or call
    ``start()`` / ``stop()`` manually."""

    def __init__(self) -> None:
        self._loop: GLib.MainLoop | None = None
        self._thread: threading.Thread | None = None
        self._agent: _AutoApproveAgent | None = None
        self._registered = False

    def start(self) -> None:
        if self._registered:
            return
        try:
            dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
            bus = dbus.SystemBus()
            self._agent = _AutoApproveAgent(bus, AGENT_PATH)
            manager = dbus.Interface(
                bus.get_object(BLUEZ_BUS, BLUEZ_PATH),
                AGENT_MANAGER_INTERFACE,
            )
            manager.RegisterAgent(AGENT_PATH, "NoInputNoOutput")
            manager.RequestDefaultAgent(AGENT_PATH)
            self._registered = True
        except dbus.DBusException as exc:
            _log.warning(
                "Could not register auto-approve BlueZ agent: %s. "
                "The desktop's authorisation dialog may still appear.",
                exc,
            )
            return

        self._loop = GLib.MainLoop()
        self._thread = threading.Thread(
            target=self._loop.run,
            daemon=True,
            name="bluez-agent-loop",
        )
        self._thread.start()
        _log.info("Auto-approve BlueZ agent registered as default.")

    def stop(self) -> None:
        if self._registered:
            try:
                bus = dbus.SystemBus()
                manager = dbus.Interface(
                    bus.get_object(BLUEZ_BUS, BLUEZ_PATH),
                    AGENT_MANAGER_INTERFACE,
                )
                manager.UnregisterAgent(AGENT_PATH)
            except dbus.DBusException:
                pass
            self._registered = False
        if self._loop is not None:
            self._loop.quit()
            self._loop = None
