"""Standalone gamepad visualiser.

Reads from a USB/Bluetooth gamepad (default: autodetect) and shows the
same rich panel as ``adapter.py --monitor``. Doesn't open Bluetooth, so
no nxbt and no root needed beyond ``/dev/input/eventN`` access (run as
root or be a member of the ``input`` group).

Useful for:

* Verifying the gamepad is detected and the button mapping does what
  you expect, before bothering with the Switch.
* Tuning the L2/R2 trigger threshold (``--threshold``) until "held to
  fire" feels right for your game.
* Confirming the touchpad click reaches us (it lives on a separate
  evdev sub-node — :class:`EvdevInputSource` opens both).
"""
from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace

from rich.console import Console
from rich.logging import RichHandler

from pyprocontroller.adapter import (
    EvdevInputSource,
    ps5_by_function,
    ps5_by_position,
)
from pyprocontroller.adapter.monitor import LiveInputPanel


console = Console()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--device",
        default=None,
        help="evdev device path (e.g. /dev/input/event23). "
        "Default: autodetect a gamepad.",
    )
    parser.add_argument(
        "--mapping",
        choices=("position", "function"),
        default="position",
        help="PS5 face-button mapping. position = Cross→B (south); "
        "function = Cross→A (confirm).",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=30,
        help="L2/R2 press threshold, percentage of full pull "
        "(default: 30).",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        handlers=[RichHandler(console=console, show_path=False, markup=True)],
    )

    mapping = (
        ps5_by_position() if args.mapping == "position" else ps5_by_function()
    )
    mapping = replace(mapping, trigger_threshold=args.threshold)

    if args.device:
        src = EvdevInputSource(mapping, args.device)
    else:
        console.print("[dim]no --device specified, autodetecting…[/dim]")
        src = EvdevInputSource.find_first(mapping)
        console.print(
            f"[dim]using {src.device.path} "
            f"([italic]{src.device.name}[/italic])[/dim]"
        )

    title = "[bold]Controller test[/bold]"
    with src, LiveInputPanel(
        title,
        show_count=False,
        trigger_threshold=args.threshold,
        console=console,
    ) as panel:
        try:
            for event in src.events():
                panel.feed(event)
        except KeyboardInterrupt:
            pass

    console.print("[dim]bye[/dim]")


if __name__ == "__main__":
    sys.exit(main())
