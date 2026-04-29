"""Relay loop: ``InputSource`` events → ``PPCController.set_state``.

A single ``Relay.run()`` call blocks until the source stops yielding,
applying every event to a private :class:`ControllerState` and
forwarding the state to the controller. nxbt keeps the last packet
forever between calls, so we only push when state actually changes —
no busy 120 Hz writer needed.

Typical use::

    with EvdevInputSource.find_first(ps5_by_position()) as src, \\
         PPCController() as ctrl:
        Relay(src, ctrl).run()
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..controller import PPCController
from ..inputs import Button, Stick
from .source import ButtonEvent, InputSource, StickEvent, TriggerEvent


@dataclass
class ControllerState:
    """Mutable accumulator: the controller's "current state"."""
    buttons: set[Button] = field(default_factory=set)
    left_stick: tuple[int, int] = (0, 0)
    right_stick: tuple[int, int] = (0, 0)


class Relay:
    def __init__(
        self,
        source: InputSource,
        controller: PPCController,
        *,
        on_state: "callable | None" = None,
    ) -> None:
        """``on_state`` is called *after* every state change, before the
        controller is updated. Useful for piggybacking a recorder on a
        live relay (see :class:`pyprocontroller.macro.Recorder`).
        """
        self.source = source
        self.controller = controller
        self.state = ControllerState()
        self._on_state = on_state
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def run(self) -> None:
        for event in self.source.events():
            if self._stopped:
                return
            # TriggerEvent (analog L2/R2 pressure) has no Switch
            # equivalent; we still forward it to the on_state callback
            # so the panel can render the bar, but we don't update the
            # ControllerState or push a packet.
            if isinstance(event, TriggerEvent):
                if self._on_state is not None:
                    self._on_state(event, self.state)
                continue
            changed = self._apply(event)
            if not changed:
                continue
            if self._on_state is not None:
                self._on_state(event, self.state)
            self.controller.set_state(
                self.state.buttons,
                self.state.left_stick,
                self.state.right_stick,
            )

    def _apply(self, event) -> bool:
        if isinstance(event, ButtonEvent):
            if event.pressed:
                if event.button in self.state.buttons:
                    return False
                self.state.buttons.add(event.button)
            else:
                if event.button not in self.state.buttons:
                    return False
                self.state.buttons.discard(event.button)
            return True
        if isinstance(event, StickEvent):
            new = (event.x, event.y)
            if event.stick is Stick.LEFT:
                if self.state.left_stick == new:
                    return False
                self.state.left_stick = new
            else:
                if self.state.right_stick == new:
                    return False
                self.state.right_stick = new
            return True
        return False
