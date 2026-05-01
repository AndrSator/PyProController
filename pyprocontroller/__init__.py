"""pyprocontroller — virtual Nintendo Switch Pro Controller.

Pluggable backends:

* ``nxbt`` (Linux, real hardware) — pairs with the Switch over
  Bluetooth via BlueZ + nxbt. Requires root and a system bluetoothd
  running with ``-P input``.
* ``mock`` (any platform) — logs every call. Use it on Windows/macOS
  or in tests.

Quick start::

    from pyprocontroller import PPCController, Button

    with PPCController() as ctrl:        # auto-selects backend
        ctrl.press([Button.A])

The library never configures the ``logging`` module. Consumers wire up
their own handlers; we attach a ``NullHandler`` so the standard
"no handlers could be found" warning never fires.
"""
import logging

from .controller import PPCController
from .glyphs import BUTTON_COLORS, BUTTON_GLYPHS, format_button_rich
from .inputs import Button, Stick

logging.getLogger(__name__).addHandler(logging.NullHandler())

__version__ = "0.1.0"

__all__ = [
    "PPCController",
    "Button",
    "Stick",
    "BUTTON_GLYPHS",
    "BUTTON_COLORS",
    "format_button_rich",
    "__version__",
]
