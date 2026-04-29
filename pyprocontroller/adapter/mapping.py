"""Translation tables from raw USB controller codes to ``Button``.

A :class:`Mapping` is a pair of dicts:

* ``buttons`` — maps a backend-specific *key code* (e.g. ``evdev``
  ``BTN_SOUTH = 304``) to a :class:`~pyprocontroller.inputs.Button`.
* ``sticks`` — maps a backend-specific *axis code* (e.g. ``evdev``
  ``ABS_X = 0``) to a ``(stick, axis)`` tuple, where ``axis`` is
  ``"x"`` or ``"y"``.

A code that is not in the mapping is dropped (no Switch equivalent —
e.g. the PS5 touchpad).

PS5 → Switch presets come in two flavours, since the layouts disagree
about which face button means "confirm":

* :func:`ps5_by_position` — Cross→B, Circle→A, Triangle→X, Square→Y.
  Preserves the physical position of each face button. Most muscle
  memory transfers cleanly.
* :func:`ps5_by_function` — Cross→A, Circle→B, Triangle→X, Square→Y.
  The "confirm" button on each console maps to "confirm" on the
  Switch.

Pass either of those to :class:`~.relay.Relay`. To customise: build
your own :class:`Mapping` (or copy a preset and tweak), then hand it in.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..inputs import Button, Stick


@dataclass(frozen=True)
class Mapping:
    buttons: dict[int, Button]
    sticks: dict[int, tuple[Stick, str]]
    # Analog L2/R2 → Switch ZL/ZR. Each entry maps an evdev ABS code to
    # the Button it should fire when the trigger crosses ``trigger_threshold``.
    triggers: "dict[int, Button]" = None  # type: ignore[assignment]
    # Whether the source's Y axis is "down-positive" (true on every
    # gamepad evdev driver I've seen). The Relay flips it so the
    # outgoing convention matches the rest of pyprocontroller (+Y up).
    invert_y: bool = True
    # Per-axis deadzone in the scaled [0, 100] range. Any |value|
    # below this snaps to 0. DualSense drift sits around ±5-10 at
    # rest; 10 catches that cleanly without eating real input. Bump
    # if your pad has worse drift; lower if you want fine analog
    # control near zero.
    deadzone: int = 10
    # L2/R2 press threshold in [0, 100]. The kernel's BTN_TL2/BTN_TR2
    # default fires too early for some games; reading the analog axis
    # ourselves lets us pick a cut-off (default ~30%) that feels right.
    trigger_threshold: int = 30

    def __post_init__(self) -> None:
        # Frozen dataclasses can't assign normally; bypass via object's
        # __setattr__.
        if self.triggers is None:
            object.__setattr__(self, "triggers", {})


# evdev key codes (from <linux/input-event-codes.h>). Hard-coded so we
# don't need to import evdev here — keeps this module usable as
# documentation on non-Linux hosts.
_BTN_SOUTH = 304    # PS Cross,    Xbox A
_BTN_EAST = 305     # PS Circle,   Xbox B
_BTN_NORTH = 307    # PS Triangle, Xbox Y  (yes, NORTH=307 not 306)
_BTN_WEST = 308     # PS Square,   Xbox X  (and WEST=308)
_BTN_TL = 310       # L1
_BTN_TR = 311       # R1
# BTN_TL2 / BTN_TR2 are the digital trigger events; we now derive press
# from the analog axis (ABS_Z / ABS_RZ) using a configurable threshold
# instead, so they're not in the buttons dict.
_BTN_SELECT = 314   # PS Create / Share
_BTN_START = 315    # PS Options
_BTN_MODE = 316     # PS button (Switch HOME)
_BTN_THUMBL = 317   # L3
_BTN_THUMBR = 318   # R3

_ABS_X = 0
_ABS_Y = 1
_ABS_Z = 2          # PS5 L2 analog (0..255)
_ABS_RX = 3
_ABS_RY = 4
_ABS_RZ = 5         # PS5 R2 analog (0..255)
_ABS_HAT0X = 16     # D-pad X (-1 / 0 / +1)
_ABS_HAT0Y = 17     # D-pad Y


_PS5_COMMON_BUTTONS: dict[int, Button] = {
    _BTN_TL: Button.L,
    _BTN_TR: Button.R,
    _BTN_SELECT: Button.MINUS,
    _BTN_START: Button.PLUS,
    _BTN_MODE: Button.HOME,
    _BTN_THUMBL: Button.L_STICK_PRESS,
    _BTN_THUMBR: Button.R_STICK_PRESS,
}


_PS5_STICKS: dict[int, tuple[Stick, str]] = {
    _ABS_X: (Stick.LEFT, "x"),
    _ABS_Y: (Stick.LEFT, "y"),
    _ABS_RX: (Stick.RIGHT, "x"),
    _ABS_RY: (Stick.RIGHT, "y"),
}


_PS5_TRIGGERS: dict[int, Button] = {
    _ABS_Z: Button.ZL,
    _ABS_RZ: Button.ZR,
}


def ps5_by_position() -> Mapping:
    """Map face buttons by their physical position."""
    return Mapping(
        buttons={
            **_PS5_COMMON_BUTTONS,
            _BTN_SOUTH: Button.B,    # bottom
            _BTN_EAST: Button.A,     # right
            _BTN_NORTH: Button.X,    # top
            _BTN_WEST: Button.Y,     # left
        },
        sticks=_PS5_STICKS,
        triggers=_PS5_TRIGGERS,
    )


def ps5_by_function() -> Mapping:
    """Map face buttons by their semantic role (confirm/cancel)."""
    return Mapping(
        buttons={
            **_PS5_COMMON_BUTTONS,
            _BTN_SOUTH: Button.A,    # confirm
            _BTN_EAST: Button.B,     # cancel
            _BTN_NORTH: Button.X,
            _BTN_WEST: Button.Y,
        },
        sticks=_PS5_STICKS,
        triggers=_PS5_TRIGGERS,
    )


# D-pad codes are exposed for the evdev source to special-case (one
# axis event becomes two button events: the previous edge releases,
# the new edge presses).
DPAD_AXIS_X = _ABS_HAT0X
DPAD_AXIS_Y = _ABS_HAT0Y
DPAD_BUTTONS: dict[tuple[int, int], Button] = {
    (DPAD_AXIS_X, -1): Button.DPAD_LEFT,
    (DPAD_AXIS_X, +1): Button.DPAD_RIGHT,
    (DPAD_AXIS_Y, -1): Button.DPAD_UP,
    (DPAD_AXIS_Y, +1): Button.DPAD_DOWN,
}
