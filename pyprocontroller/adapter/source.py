"""Input event types and the ``InputSource`` interface.

An ``InputSource`` is anything that produces a stream of normalised
controller events: a real USB pad, a recorded JSON timeline, a network
socket. It does not know about the Switch — translation to Switch
inputs is the :class:`~.relay.Relay`'s job.

Events are already normalised: button identifiers are
:class:`~pyprocontroller.inputs.Button`, sticks are
:class:`~pyprocontroller.inputs.Stick`, stick coordinates are in
``[-100, 100]`` with ``+Y`` meaning "up". Each source is responsible
for centering, scaling, and Y-axis flipping its raw values into that
shape so downstream code can stay platform-agnostic.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator

from ..inputs import Button, Stick


@dataclass(frozen=True)
class ButtonEvent:
    timestamp: float
    button: Button
    pressed: bool


@dataclass(frozen=True)
class StickEvent:
    timestamp: float
    stick: Stick
    x: int
    y: int


@dataclass(frozen=True)
class TriggerEvent:
    """Analog pressure on L2/R2.

    The Switch's Pro Controller has no analog triggers, so the Relay
    ignores this event — it's purely for local visualisation. The
    associated *digital* press/release (when the value crosses the
    mapping's threshold) arrives as a regular :class:`ButtonEvent`.
    """
    timestamp: float
    button: Button       # ZL or ZR
    value: int           # 0..100, the trigger pressure


InputEvent = ButtonEvent | StickEvent | TriggerEvent


class InputSource(ABC):
    @abstractmethod
    def events(self) -> Iterator[InputEvent]:
        """Yield events until the source is exhausted or closed."""

    @abstractmethod
    def close(self) -> None: ...

    def __enter__(self) -> "InputSource":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
