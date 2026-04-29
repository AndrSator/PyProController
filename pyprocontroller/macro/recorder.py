"""Capture an :class:`InputEvent` stream into a JSON timeline.

JSON schema (version 1)::

    {
      "version": 1,
      "events": [
        {"t": 0.000, "type": "button", "button": "A", "pressed": true},
        {"t": 0.120, "type": "button", "button": "A", "pressed": false},
        {"t": 0.500, "type": "stick", "stick": "L_STICK", "x": 80, "y": 0},
        ...
      ]
    }

* ``t`` is seconds since the first recorded event.
* Stick events carry the absolute new ``(x, y)``; the previous value
  is implicit. ``Player`` reproduces this exactly.

Two ways to use:

1. Standalone — pull events from an ``InputSource``::

       rec = Recorder()
       with EvdevInputSource.find_first(ps5_by_position()) as src:
           rec.record(src, duration=10.0)
       rec.save("hunt.json")

2. Piggyback on a live :class:`~pyprocontroller.adapter.Relay` — pass
   ``on_state=rec.on_relay_event`` to the relay so the recording
   captures exactly the events that reach the Switch.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from ..adapter.source import ButtonEvent, InputEvent, InputSource, StickEvent


SCHEMA_VERSION = 1


class Recorder:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self._t0: float | None = None

    # ---- ingestion --------------------------------------------------

    def append(self, event: InputEvent) -> None:
        if self._t0 is None:
            self._t0 = event.timestamp
        rel = event.timestamp - self._t0
        if isinstance(event, ButtonEvent):
            self.events.append({
                "t": round(rel, 6),
                "type": "button",
                "button": event.button.value,
                "pressed": event.pressed,
            })
        elif isinstance(event, StickEvent):
            self.events.append({
                "t": round(rel, 6),
                "type": "stick",
                "stick": event.stick.value,
                "x": int(event.x),
                "y": int(event.y),
            })

    def on_relay_event(self, event: InputEvent, _state) -> None:
        """Adapter for :class:`pyprocontroller.adapter.Relay`'s
        ``on_state`` callback — discards the second positional arg."""
        self.append(event)

    # ---- standalone recording ---------------------------------------

    def record(
        self,
        source: InputSource,
        duration: float | None = None,
    ) -> None:
        """Pull events from ``source`` until ``duration`` seconds have
        elapsed (or forever, if ``None``).
        """
        deadline = (
            time.monotonic() + duration if duration is not None else None
        )
        for event in source.events():
            self.append(event)
            if deadline is not None and time.monotonic() >= deadline:
                return

    # ---- persistence ------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": SCHEMA_VERSION,
            "events": list(self.events),
        }

    def save(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps(self.to_dict(), indent=2),
            encoding="utf-8",
        )

    def clear(self) -> None:
        self.events.clear()
        self._t0 = None
