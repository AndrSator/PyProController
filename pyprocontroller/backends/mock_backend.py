"""Logging backend that simulates a controller for development.

Use this on platforms where nxbt is not available (Windows, macOS) or
when developing automation logic without touching real hardware.
Every call goes through the ``pyprocontroller`` logger; configure your
own handler to see the output.
"""
from __future__ import annotations

import logging
from typing import Iterable

from ..inputs import Button, Stick
from .base import ControllerBackend


_log = logging.getLogger(__name__)


class MockBackend(ControllerBackend):
    def __init__(self) -> None:
        self._connected = False

    def connect(self, timeout: float | None = None) -> None:
        _log.debug("[mock] connect(timeout=%s)", timeout)
        self._connected = True

    def disconnect(self) -> None:
        _log.debug("[mock] disconnect()")
        self._connected = False

    def press(
        self,
        buttons: Iterable[Button],
        down: float = 0.1,
        up: float = 0.1,
    ) -> None:
        names = [b.value for b in buttons]
        _log.debug(
            "[mock] press buttons=%s down=%.3fs up=%.3fs", names, down, up)

    def tilt_stick(
        self,
        stick: Stick,
        x: int,
        y: int,
        tilted: float = 1.0,
        released: float = 0.0,
    ) -> None:
        _log.debug(
            "[mock] tilt %s (%d,%d) tilted=%.3fs released=%.3fs",
            stick.value, x, y, tilted, released,
        )

    def macro(self, macro: str, block: bool = True) -> None:
        _log.debug("[mock] macro block=%s\n%s", block, macro)

    def set_state(
        self,
        buttons_held: Iterable[Button],
        left_stick: tuple[int, int] = (0, 0),
        right_stick: tuple[int, int] = (0, 0),
    ) -> None:
        names = sorted(b.value for b in buttons_held)
        _log.debug(
            "[mock] state buttons=%s L=%s R=%s",
            names, left_stick, right_stick,
        )
