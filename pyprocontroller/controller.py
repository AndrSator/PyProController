"""High-level facade.

``PPCController`` picks a backend automatically based on the host OS:

* Linux → tries the nxbt backend, falls back to mock if nxbt is not
  installed.
* Anything else → mock.

You can override that with ``backend="mock"`` / ``backend="nxbt"``, or
inject a ``ControllerBackend`` instance directly (handy for tests).
"""
from __future__ import annotations

import logging
import platform
from typing import Iterable, Literal

from .backends.base import ControllerBackend
from .backends.mock_backend import MockBackend
from .inputs import Button, Stick


BackendName = Literal["auto", "nxbt", "mock"]


_log = logging.getLogger(__name__)


class PPCController:
    def __init__(
        self, backend: BackendName | ControllerBackend = "auto"
    ) -> None:
        if isinstance(backend, ControllerBackend):
            self._backend = backend
        else:
            self._backend = _build_backend(backend)

    def connect(self, timeout: float | None = None) -> None:
        self._backend.connect(timeout=timeout)

    def disconnect(self) -> None:
        self._backend.disconnect()

    def press(
        self,
        buttons: Iterable[Button],
        down: float = 0.1,
        up: float = 0.1,
    ) -> None:
        self._backend.press(list(buttons), down=down, up=up)

    def tilt_stick(
        self,
        stick: Stick,
        x: int,
        y: int,
        tilted: float = 1.0,
        released: float = 0.0,
    ) -> None:
        self._backend.tilt_stick(stick, x, y, tilted=tilted, released=released)

    def macro(self, macro: str, block: bool = True) -> None:
        self._backend.macro(macro, block=block)

    def set_state(
        self,
        buttons_held: Iterable[Button],
        left_stick: tuple[int, int] = (0, 0),
        right_stick: tuple[int, int] = (0, 0),
    ) -> None:
        self._backend.set_state(buttons_held, left_stick, right_stick)

    def __enter__(self) -> "PPCController":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.disconnect()


def _build_backend(name: BackendName) -> ControllerBackend:
    if name == "mock":
        return MockBackend()
    if name == "nxbt":
        return _load_nxbt_backend()
    if name == "auto":
        if platform.system() == "Linux":
            try:
                return _load_nxbt_backend()
            except ImportError as exc:
                _log.warning(
                    "nxbt not available (%s) — falling back to the mock "
                    "backend. Install nxbt to drive a real Switch; see "
                    "README 'Real Switch backend'.",
                    exc,
                )
        return MockBackend()
    raise ValueError(f"Unknown backend: {name!r}")


def _load_nxbt_backend() -> ControllerBackend:
    # Imported lazily so `import pyprocontroller` works on Windows,
    # where nxbt's dbus stack is not installable.
    from .backends.nxbt_backend import NxbtBackend
    return NxbtBackend()
