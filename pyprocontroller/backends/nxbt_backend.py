"""Real Pro Controller backend, powered by nxbt + BlueZ on Linux.

Requires:

* Linux with BlueZ running ``bluetoothd -P input``.
* root (the calling process must own the HCI socket).
* ``multiprocessing.set_start_method('fork')`` set once in your
  ``__main__`` block before constructing the controller.

See the project README for the full host-side setup.
"""

from __future__ import annotations

import logging
from typing import Iterable

# Importing this module patches signal.signal, BlueZ.reset_address, and
# the connection_reset_watchdog. Has to come before our ``import nxbt``
# below so the subprocess nxbt forks inherits the patches.
from . import _nxbt_workarounds

import nxbt

from ..inputs import Button, Stick
from ._bluez_agent import AutoApproveAgentRunner
from ._switch_mac import (
    find_connected_switch_mac,
    load_mac,
    save_mac,
)
from .base import ControllerBackend

_log = logging.getLogger(__name__)


class NxbtBackend(ControllerBackend):
    def __init__(self) -> None:
        self._nx = nxbt.Nxbt()
        self._index: int | None = None
        self._agent = AutoApproveAgentRunner()

    def connect(self, timeout: float | None = None) -> None:
        saved_mac = load_mac()
        try:
            if saved_mac:
                _log.info(
                    "Reconnecting to last paired Switch (%s)…",
                    saved_mac,
                )
                self._index = self._nx.create_controller(
                    nxbt.PRO_CONTROLLER,
                    reconnect_address=saved_mac,
                )
            else:
                _log.info(
                    "First-time pairing. On the Switch, open System "
                    "Settings → Controllers → Change Grip/Order."
                )
                self._index = self._nx.create_controller(nxbt.PRO_CONTROLLER)
        except Exception:
            _log.exception("create_controller failed")
            raise

        # The auto-approve BlueZ agent only matters during the pairing
        # handshake, which happens inside wait_for_connection. Starting
        # it here keeps create_controller independent of any glib/dbus
        # interactions in the main thread.
        try:
            self._agent.start()
        except Exception:
            _log.exception(
                "Could not start auto-approve agent — pairing will work "
                "but the desktop authorisation dialog may appear."
            )

        try:
            self._nx.wait_for_connection(self._index)
        except Exception:
            _log.exception("wait_for_connection failed")
            raise

        # Save the connected Switch's MAC for next time. Skipped on
        # reconnects (we already had it).
        if saved_mac is None:
            mac = find_connected_switch_mac()
            if mac is not None:
                save_mac(mac)
                _log.info(
                    "Saved Switch MAC for one-shot reconnects: %s",
                    mac,
                )

    def disconnect(self) -> None:
        if self._index is not None:
            self._nx.remove_controller(self._index)
            self._index = None
        try:
            self._agent.stop()
        except Exception:
            _log.exception("agent.stop failed")

    def press(
        self,
        buttons: Iterable[Button],
        down: float = 0.1,
        up: float = 0.1,
    ) -> None:
        self._require_connected()
        self._nx.press_buttons(
            self._index,
            [b.value for b in buttons],
            down=down,
            up=up,
        )

    def tilt_stick(
        self,
        stick: Stick,
        x: int,
        y: int,
        tilted: float = 1.0,
        released: float = 0.0,
    ) -> None:
        self._require_connected()
        self._nx.tilt_stick(
            self._index,
            stick.value,
            x,
            y,
            tilted=tilted,
            released=released,
        )

    def macro(self, macro: str, block: bool = True) -> None:
        self._require_connected()
        self._nx.macro(self._index, macro, block=block)

    def set_state(
        self,
        buttons_held: Iterable[Button],
        left_stick: tuple[int, int] = (0, 0),
        right_stick: tuple[int, int] = (0, 0),
    ) -> None:
        self._require_connected()
        packet = self._nx.create_input_packet()
        for button in buttons_held:
            key = button.value
            # L/R stick presses live inside the stick sub-dict of the
            # packet, but the Button enum exposes them as flat keys
            # (so press()/macro() can use them as nxbt-style strings).
            if key == "L_STICK_PRESS":
                packet["L_STICK"]["PRESSED"] = True
            elif key == "R_STICK_PRESS":
                packet["R_STICK"]["PRESSED"] = True
            else:
                packet[key] = True
        packet["L_STICK"]["X_VALUE"] = int(left_stick[0])
        packet["L_STICK"]["Y_VALUE"] = int(left_stick[1])
        packet["R_STICK"]["X_VALUE"] = int(right_stick[0])
        packet["R_STICK"]["Y_VALUE"] = int(right_stick[1])
        self._nx.set_controller_input(self._index, packet)

    def _require_connected(self) -> None:
        if self._index is None:
            raise RuntimeError("Pro Controller not connected. Call connect() first.")
