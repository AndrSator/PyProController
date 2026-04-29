"""Live controller adapter — reads a real USB/Bluetooth gamepad and
forwards its state to a :class:`~pyprocontroller.PPCController`.

The package is split so non-Linux hosts can import the type
definitions (``Mapping``, ``InputSource``, ``Relay``) without pulling
``evdev``. The :class:`EvdevInputSource` is only imported when
explicitly requested.
"""
from .mapping import Mapping, ps5_by_function, ps5_by_position
from .relay import ControllerState, Relay
from .source import ButtonEvent, InputEvent, InputSource, StickEvent, TriggerEvent


def __getattr__(name: str):
    if name == "EvdevInputSource":
        from .evdev_source import EvdevInputSource
        return EvdevInputSource
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "ButtonEvent",
    "ControllerState",
    "EvdevInputSource",
    "InputEvent",
    "InputSource",
    "Mapping",
    "Relay",
    "StickEvent",
    "TriggerEvent",
    "ps5_by_function",
    "ps5_by_position",
]
