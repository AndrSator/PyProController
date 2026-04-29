"""Replay a recorded JSON timeline against a ``PPCController``.

Reads the schema written by :class:`Recorder`, sleeps to each event's
``t``, applies it to a private :class:`ControllerState`, and pushes the
state to the controller. After the last event the controller is reset
to neutral (no buttons held, sticks centred) so a stale state never
"leaks" past playback.

Speed control: pass ``speed=2.0`` to play twice as fast, ``0.5`` for
half speed. Useful for fast-forwarding through long boilerplate
sections of a recorded macro.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from ..adapter.relay import ControllerState
from ..adapter.source import ButtonEvent, InputEvent, StickEvent
from ..controller import PPCController
from ..inputs import Button, Stick


class Player:
    def __init__(
        self,
        controller: PPCController,
        *,
        speed: float = 1.0,
        on_event: Callable[[InputEvent, ControllerState], None] | None = None,
    ) -> None:
        """``on_event`` fires after each event is applied. The callback
        receives the typed event (``ButtonEvent`` or ``StickEvent``) and
        a snapshot of the current ``ControllerState``. Useful for
        feeding a live UI during replay.
        """
        if speed <= 0:
            raise ValueError("speed must be > 0")
        self.controller = controller
        self.speed = speed
        self._stopped = False
        self._on_event = on_event

    def stop(self) -> None:
        self._stopped = True

    def play(self, path: str | Path) -> None:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self._play_data(data)

    def play_dict(self, data: dict[str, Any]) -> None:
        self._play_data(data)

    def _play_data(self, data: dict[str, Any]) -> None:
        version = data.get("version")
        if version != 1:
            raise ValueError(
                f"unsupported macro schema version: {version!r}"
            )
        raw_events = data.get("events", [])
        state = ControllerState()
        wall_t0 = time.monotonic()
        for raw in raw_events:
            if self._stopped:
                break
            target = wall_t0 + float(raw["t"]) / self.speed
            now = time.monotonic()
            if target > now:
                time.sleep(target - now)
            event = self._reconstruct(raw, target)
            self._apply(event, state)
            self.controller.set_state(
                state.buttons, state.left_stick, state.right_stick,
            )
            if self._on_event is not None:
                self._on_event(event, state)
        # Always reset to neutral so a stuck button doesn't survive.
        self.controller.set_state(set(), (0, 0), (0, 0))

    @staticmethod
    def _reconstruct(raw: dict[str, Any], ts: float) -> InputEvent:
        kind = raw.get("type")
        if kind == "button":
            return ButtonEvent(
                timestamp=ts,
                button=Button(raw["button"]),
                pressed=bool(raw["pressed"]),
            )
        if kind == "stick":
            return StickEvent(
                timestamp=ts,
                stick=Stick(raw["stick"]),
                x=int(raw["x"]),
                y=int(raw["y"]),
            )
        raise ValueError(f"unknown event type: {kind!r}")

    @staticmethod
    def _apply(event: InputEvent, state: ControllerState) -> None:
        if isinstance(event, ButtonEvent):
            if event.pressed:
                state.buttons.add(event.button)
            else:
                state.buttons.discard(event.button)
        elif isinstance(event, StickEvent):
            xy = (event.x, event.y)
            if event.stick is Stick.LEFT:
                state.left_stick = xy
            else:
                state.right_stick = xy
