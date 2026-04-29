"""Abstract backend interface.

Anything that drives a Pro Controller — real or simulated — implements
``ControllerBackend``. Method signatures mirror the relevant subset of
nxbt's API so the Linux backend is a thin pass-through.

Two flavours of input:

* ``press`` / ``tilt_stick`` / ``macro`` — *timed* inputs. The backend
  presses for a fixed duration and releases. Best for scripted bots.
* ``set_state`` — *current state*. Tells the backend "this is what the
  controller looks like right now". Best for relays from a real
  controller and for replaying recorded timelines, where the caller
  owns the timing.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable

from ..inputs import Button, Stick


class ControllerBackend(ABC):
    @abstractmethod
    def connect(self, timeout: float | None = None) -> None: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def press(
        self,
        buttons: Iterable[Button],
        down: float = 0.1,
        up: float = 0.1,
    ) -> None: ...

    @abstractmethod
    def tilt_stick(
        self,
        stick: Stick,
        x: int,
        y: int,
        tilted: float = 1.0,
        released: float = 0.0,
    ) -> None: ...

    @abstractmethod
    def macro(self, macro: str, block: bool = True) -> None: ...

    @abstractmethod
    def set_state(
        self,
        buttons_held: Iterable[Button],
        left_stick: tuple[int, int] = (0, 0),
        right_stick: tuple[int, int] = (0, 0),
    ) -> None:
        """Set the controller's full state.

        ``buttons_held`` is the set of buttons currently pressed.
        ``left_stick`` / ``right_stick`` are ``(x, y)`` in ``[-100, 100]``
        (positive Y is up, positive X is right). The backend keeps this
        state until the next ``set_state`` call.
        """
