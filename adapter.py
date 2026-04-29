"""Live PS5 → Switch adapter, with optional macro recording / replay.

Three modes:

* ``relay``  — forward every button/stick from a real PS5 pad to the
  Switch in real time.
* ``record`` — same as relay, plus dump the captured event stream to a
  JSON timeline. Stop with Ctrl+C.
* ``replay`` — drive the Switch from a previously recorded JSON.

Add ``--monitor`` for a live ``rich`` panel showing held buttons,
stick positions and trigger pressure (same panel as
``test_controller.py``). Off by default — the modes run silently
otherwise, just printing log lines and the final summary.

Examples::

    sudo ./venv/bin/python adapter.py relay
    sudo ./venv/bin/python adapter.py --monitor record -o hunt.json
    sudo ./venv/bin/python adapter.py replay -i hunt.json --speed 2
    sudo ./venv/bin/python adapter.py --forget-switch relay   # re-pair

Needs root + ``bluetoothd -P input`` + (first time only) the Switch
in *Change Grip/Order*. Use ``--backend mock`` to dry-run the whole
pipeline without Bluetooth or a real Switch.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import logging
import multiprocessing
import sys
from dataclasses import replace
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler

from pyprocontroller import PPCController
from pyprocontroller.adapter import (
    EvdevInputSource,
    Relay,
    ps5_by_function,
    ps5_by_position,
)
from pyprocontroller.adapter.monitor import LiveInputPanel
from pyprocontroller.macro import Player, Recorder


console = Console()


def build_mapping(args):
    base = ps5_by_position() if args.mapping == "position" else ps5_by_function()
    return replace(base, trigger_threshold=args.trigger_threshold)


def open_source(args):
    mapping = build_mapping(args)
    if args.device:
        return EvdevInputSource(mapping, args.device)
    console.print("[dim]no --device specified, autodetecting…[/dim]")
    src = EvdevInputSource.find_first(mapping)
    console.print(
        f"[dim]using {src.device.path} ([italic]{src.device.name}[/italic])[/dim]"
    )
    return src


@contextlib.contextmanager
def _maybe_panel(args, **kwargs):
    """Yield a ``LiveInputPanel`` when ``--monitor`` is set, ``None``
    otherwise. Lets callers stay branch-free."""
    if args.monitor:
        with LiveInputPanel(
            trigger_threshold=args.trigger_threshold,
            console=console,
            **kwargs,
        ) as panel:
            yield panel
    else:
        yield None


# ---- modes -------------------------------------------------------------------


def cmd_relay(args, ctrl: PPCController) -> None:
    title = "[bold]Relay[/bold]  [dim]PS5 → Switch[/dim]"
    with open_source(args) as src, _maybe_panel(args, title=title, show_count=False) as panel:
        on_state = (lambda ev, _state: panel.feed(ev)) if panel else None
        relay = Relay(src, ctrl, on_state=on_state)
        try:
            relay.run()
        except KeyboardInterrupt:
            relay.stop()


def cmd_record(args, ctrl: PPCController) -> None:
    rec = Recorder()
    title = f"[bold]Recording[/bold] → [yellow]{args.output}[/yellow]"
    with open_source(args) as src, _maybe_panel(args, title=title) as panel:
        if panel is not None:
            def on_state(event, _state):
                rec.append(event)
                panel.feed(event)
        else:
            def on_state(event, _state):
                rec.append(event)

        relay = Relay(src, ctrl, on_state=on_state)
        try:
            relay.run()
        except KeyboardInterrupt:
            relay.stop()

    rec.save(args.output)
    elapsed_s = panel.state["elapsed"] if panel is not None else 0.0
    elapsed_str = f" in [bold]{elapsed_s:.1f}s[/bold]" if elapsed_s else ""
    console.print(
        f"[green]✓[/green] saved [bold]{len(rec.events)}[/bold] events"
        f"{elapsed_str} → [yellow]{args.output}[/yellow]"
    )


def cmd_replay(args, ctrl: PPCController) -> None:
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    total = len(data.get("events", []))
    title = f"[bold]Replay[/bold] ← [yellow]{args.input}[/yellow]"
    if args.speed != 1.0:
        title += f"  [dim]({args.speed}×)[/dim]"
    with _maybe_panel(args, title=title, total=total) as panel:
        on_event = (lambda ev, _state: panel.feed(ev)) if panel else None
        player = Player(ctrl, speed=args.speed, on_event=on_event)
        try:
            player.play_dict(data)
        except KeyboardInterrupt:
            player.stop()


# ---- entry point -------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--backend",
        choices=("auto", "nxbt", "mock"),
        default="auto",
        help="PPCController backend (default: auto).",
    )
    parser.add_argument(
        "--monitor",
        action="store_true",
        help="Show the live rich panel with sticks, triggers and recent events.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="DEBUG-level logging (every backend call when --backend mock).",
    )
    parser.add_argument(
        "--forget-switch",
        action="store_true",
        help="Forget the saved Switch MAC and force re-pairing via Change Grip/Order.",
    )

    sub = parser.add_subparsers(dest="cmd", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--device",
        default=None,
        help="evdev device path. Default: autodetect a gamepad.",
    )
    common.add_argument(
        "--mapping",
        choices=("position", "function"),
        default="position",
        help="PS5 face-button mapping. position = Cross→B (south); "
        "function = Cross→A (confirm).",
    )
    common.add_argument(
        "--trigger-threshold",
        type=int,
        default=30,
        help="L2/R2 press threshold, percentage of full pull (default: 30).",
    )

    sub.add_parser("relay", parents=[common], help="Live PS5 → Switch.")

    p_record = sub.add_parser(
        "record", parents=[common], help="Live relay + record to JSON.",
    )
    p_record.add_argument("--output", "-o", required=True)

    p_replay = sub.add_parser("replay", help="Replay a recorded JSON.")
    p_replay.add_argument("--input", "-i", required=True)
    p_replay.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="Playback speed multiplier (default: 1.0).",
    )
    # Replay doesn't need a controller mapping (events come from JSON),
    # but the panel needs a trigger threshold for the bar marker.
    p_replay.add_argument(
        "--trigger-threshold",
        type=int,
        default=30,
        help="L2/R2 marker position on the panel, percentage (default: 30).",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(message)s",
        handlers=[RichHandler(console=console, show_path=False, markup=True)],
    )

    if args.forget_switch:
        from pyprocontroller.backends._switch_mac import forget_mac
        if forget_mac():
            console.print("[yellow]Forgot saved Switch MAC.[/yellow]")
        else:
            console.print("[dim]No saved Switch MAC to forget.[/dim]")

    with PPCController(backend=args.backend) as ctrl:
        match args.cmd:
            case "relay":
                cmd_relay(args, ctrl)
            case "record":
                cmd_record(args, ctrl)
            case "replay":
                cmd_replay(args, ctrl)
            case _:
                sys.exit(f"unknown command: {args.cmd}")


if __name__ == "__main__":
    multiprocessing.set_start_method("fork", force=True)
    main()
