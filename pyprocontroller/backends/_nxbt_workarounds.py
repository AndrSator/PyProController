"""Module-level workarounds for nxbt bugs and quirks.

Importing this module is the side-effect: it patches three things in
order. Order matters — the signal-handler patch must run *before*
``import nxbt`` (because importing nxbt forks the subprocess that
registers the broken handler), so we do all the patching here in a
single, deliberately-ordered file. ``nxbt_backend`` just imports this
module first and never has to reason about timing again.

Patches:

1. ``signal.signal`` — wraps any 1-arg handler so it tolerates the
   ``(signum, frame)`` pair Python actually passes. nxbt registers
   ``signal.signal(SIGTERM, lambda sigterm_handler: sys.exit(0))`` in
   its subprocess; that lambda crashes with ``TypeError`` when the
   signal fires.
2. ``BlueZ.reset_address`` — alias for ``reset_adapter``. nxbt's
   atexit hook calls a method that was renamed upstream and never
   updated in the call site, so every clean shutdown otherwise prints
   a noisy ``AttributeError`` traceback.
3. ``ControllerServer.connection_reset_watchdog`` — replaced with a
   non-destructive version. The original calls
   ``bt.remove_device(switch_path)`` whenever it sees a
   disconnect/reconnect cycle, which wipes BlueZ's bonded entry for
   the Switch (and with it the ``Trusted=true`` flag the user set).
   We keep the polling but skip the removal so trust persists across
   runs.
"""
from __future__ import annotations

import inspect
import signal as _signal
import time as _time


# ---- Patch 1: signal.signal --------------------------------------------------

_original_signal_signal = _signal.signal


def _signal_signal_robust(sig, handler):
    if callable(handler) and handler not in (_signal.SIG_DFL, _signal.SIG_IGN):
        try:
            params = list(inspect.signature(handler).parameters.values())
            if (
                len(params) == 1
                and params[0].kind in (
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                    inspect.Parameter.POSITIONAL_ONLY,
                )
                and params[0].default is inspect.Parameter.empty
            ):
                _orig = handler
                handler = lambda signum, _frame, _h=_orig: _h(signum)
        except (TypeError, ValueError):
            pass
    return _original_signal_signal(sig, handler)


_signal.signal = _signal_signal_robust


# ---- Now safe to import nxbt -------------------------------------------------

import nxbt  # noqa: E402, F401
import nxbt.bluez  # noqa: E402
import nxbt.controller.server  # noqa: E402


# ---- Patch 2: reset_address alias --------------------------------------------

if not hasattr(nxbt.bluez.BlueZ, "reset_address"):
    nxbt.bluez.BlueZ.reset_address = nxbt.bluez.BlueZ.reset_adapter


# ---- Patch 3: connection_reset_watchdog --------------------------------------

def _connection_reset_watchdog_no_remove(self) -> None:
    """Replicates the original loop verbatim minus the destructive
    ``remove_device`` call. The polling itself is harmless; the
    removal is what wipes BlueZ trust state."""
    connected_devices: list = []
    connected_devices_count: dict = {}
    while self._crw_running:
        paths = self.bt.find_connected_devices(alias_filter="Nintendo Switch")
        if len(paths) > 0:
            connected_devices = list(set(connected_devices + paths))
        disconnected = list(set(connected_devices) - set(paths))
        if len(disconnected) > 0:
            for path in disconnected:
                connected_devices_count[path] = (
                    connected_devices_count.get(path, 0) + 1
                )
            connected_devices = list(set(connected_devices) - set(disconnected))
        _time.sleep(0.1)


nxbt.controller.server.ControllerServer.connection_reset_watchdog = (
    _connection_reset_watchdog_no_remove
)
