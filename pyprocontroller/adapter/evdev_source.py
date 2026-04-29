"""``InputSource`` that reads real controller events from evdev.

Linux exposes every USB / Bluetooth gamepad as a character device under
``/dev/input/eventN`` driven by the kernel's input subsystem. This
module reads those events and emits normalised
:class:`~.source.InputEvent` objects.

Usage::

    from pyprocontroller.adapter import EvdevInputSource, ps5_by_position

    src = EvdevInputSource.find_first()        # first gamepad
    mapping = ps5_by_position()
    for event in src.events():
        print(event)

The evdev import is lazy so importing :mod:`pyprocontroller.adapter`
does not break on hosts without ``python-evdev`` installed.
"""
from __future__ import annotations

import select
from typing import Iterator

from ..inputs import Button, Stick
from .mapping import (
    DPAD_AXIS_X,
    DPAD_AXIS_Y,
    DPAD_BUTTONS,
    Mapping,
)
from .source import ButtonEvent, InputEvent, InputSource, StickEvent, TriggerEvent


def _import_evdev():
    try:
        import evdev  # noqa: F401
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "python-evdev is required for EvdevInputSource. "
            "Install with: pip install evdev"
        ) from exc
    return evdev


class EvdevInputSource(InputSource):
    def __init__(self, mapping: Mapping, device_path: str) -> None:
        evdev = _import_evdev()
        self._evdev = evdev
        self.mapping = mapping
        self.device = evdev.InputDevice(device_path)
        # Some controllers (DualSense, DualShock) split functions across
        # several evdev nodes — main gamepad, touchpad, motion sensors,
        # etc. We open any sibling node whose name starts with the main
        # device's name so the touchpad click reaches us too.
        self._aux_devices: list = self._find_siblings()
        self._closed = False
        self._stick_centers: dict[int, tuple[int, int]] = {}
        self._trigger_bounds: dict[int, tuple[int, int]] = {}
        self._dpad_state: dict[int, int] = {DPAD_AXIS_X: 0, DPAD_AXIS_Y: 0}
        self._last_stick: dict[Stick, tuple[int, int]] = {
            Stick.LEFT: (0, 0),
            Stick.RIGHT: (0, 0),
        }
        self._last_trigger_value: dict[int, int] = {}
        self._trigger_pressed: dict[int, bool] = {}
        self._cache_axis_calibration()

    def _find_siblings(self) -> list:
        """Open evdev sub-nodes that belong to the same physical
        controller. Anything whose name is ``"<main name> ..."`` and
        that exposes at least one button we map gets included."""
        evdev = self._evdev
        primary = self.device.name
        out = []
        for path in evdev.list_devices():
            if path == self.device.path:
                continue
            try:
                d = evdev.InputDevice(path)
            except (OSError, PermissionError):
                continue
            if not (d.name.startswith(primary) and d.name != primary):
                d.close()
                continue
            try:
                caps = d.capabilities(absinfo=False)
            except Exception:
                d.close()
                continue
            keys = caps.get(evdev.ecodes.EV_KEY, [])
            if any(k in self.mapping.buttons for k in keys):
                out.append(d)
            else:
                d.close()
        return out

    # ---- device discovery -------------------------------------------

    @classmethod
    def list_devices(cls) -> list[tuple[str, str]]:
        """Return ``[(path, name), ...]`` for every readable evdev device."""
        evdev = _import_evdev()
        out: list[tuple[str, str]] = []
        for path in evdev.list_devices():
            try:
                dev = evdev.InputDevice(path)
            except (OSError, PermissionError):
                continue
            out.append((path, dev.name))
            dev.close()
        return out

    @classmethod
    def list_gamepads(cls) -> list[tuple[str, str]]:
        """Return ``[(path, name), ...]`` for every device whose
        capabilities look like a real gamepad: at least one face button
        AND at least one analog axis. Filters out the touchpad / motion
        sensor / headset sub-nodes that the kernel exposes for the same
        physical controller."""
        evdev = _import_evdev()
        out: list[tuple[str, str]] = []
        for path in evdev.list_devices():
            try:
                dev = evdev.InputDevice(path)
            except (OSError, PermissionError):
                continue
            try:
                if cls._looks_like_gamepad(evdev, dev):
                    out.append((path, dev.name))
            finally:
                dev.close()
        return out

    @classmethod
    def find_first(cls, mapping: Mapping) -> "EvdevInputSource":
        """Pick the first device whose capabilities match a gamepad."""
        gamepads = cls.list_gamepads()
        if not gamepads:
            raise RuntimeError(
                "No gamepad found under /dev/input. "
                f"Devices visible: {cls.list_devices()}"
            )
        path, _ = gamepads[0]
        return cls(mapping, path)

    @staticmethod
    def _looks_like_gamepad(evdev_mod, device) -> bool:
        # absinfo=False → flat list of ints per event type, easy to set-test.
        try:
            caps = device.capabilities(absinfo=False)
        except Exception:
            return False
        keys = set(caps.get(evdev_mod.ecodes.EV_KEY, []))
        axes = set(caps.get(evdev_mod.ecodes.EV_ABS, []))
        return (
            evdev_mod.ecodes.BTN_SOUTH in keys
            and evdev_mod.ecodes.ABS_X in axes
        )

    # ---- lifecycle --------------------------------------------------

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.device.close()
        except Exception:
            pass
        for d in self._aux_devices:
            try:
                d.close()
            except Exception:
                pass
        self._aux_devices.clear()

    # ---- iteration --------------------------------------------------

    def events(self) -> Iterator[InputEvent]:
        """Yield events from the kernel until ``close()`` is called."""
        ecodes = self._evdev.ecodes
        EV_KEY = ecodes.EV_KEY
        EV_ABS = ecodes.EV_ABS

        all_devices = [self.device, *self._aux_devices]
        fd_to_dev = {d.fd: d for d in all_devices}
        fds = list(fd_to_dev.keys())

        while not self._closed:
            # select() so close() from another thread can wake us up;
            # InputDevice.read_loop() blocks indefinitely otherwise.
            ready, _, _ = select.select(fds, [], [], 0.1)
            if not ready:
                continue
            for fd in ready:
                dev = fd_to_dev.get(fd)
                if dev is None:
                    continue
                try:
                    raw_events = list(dev.read())
                except BlockingIOError:
                    continue
                except OSError:
                    # Device went away (unplug). If it's the main one,
                    # bail out; aux nodes can disappear silently.
                    if dev is self.device:
                        return
                    continue
                for raw in raw_events:
                    ts = raw.sec + raw.usec / 1_000_000
                    if raw.type == EV_KEY:
                        parsed = self._parse_key(raw.code, raw.value, ts)
                    elif raw.type == EV_ABS:
                        parsed = self._parse_abs(raw.code, raw.value, ts)
                    else:
                        continue
                    yield from parsed

    # ---- internals --------------------------------------------------

    def _cache_axis_calibration(self) -> None:
        """Record (min, max) for each analog axis we care about.

        evdev exposes ``absinfo`` per code; we use it to scale into
        ``[-100, +100]`` for sticks (centred) or ``[0, 100]`` for
        triggers (one-sided), regardless of whether the kernel reports
        uint8, int16 or something else.
        """
        for code in self.mapping.sticks.keys():
            try:
                info = self.device.absinfo(code)
            except Exception:
                continue
            self._stick_centers[code] = (info.min, info.max)
        for code in self.mapping.triggers.keys():
            try:
                info = self.device.absinfo(code)
            except Exception:
                continue
            self._trigger_bounds[code] = (info.min, info.max)
            self._last_trigger_value[code] = 0
            self._trigger_pressed[code] = False

    def _scale_axis(self, code: int, raw: int) -> int:
        bounds = self._stick_centers.get(code)
        if bounds is None:
            return 0
        lo, hi = bounds
        if hi == lo:
            return 0
        # Map [lo, hi] linearly onto [-100, +100].
        ratio = (raw - lo) / (hi - lo) * 2 - 1
        return max(-100, min(100, int(round(ratio * 100))))

    def _parse_key(
        self, code: int, value: int, ts: float,
    ) -> list[InputEvent]:
        # evdev key value: 0=release, 1=press, 2=autorepeat (ignore).
        if value == 2:
            return []
        button = self.mapping.buttons.get(code)
        if button is None:
            return []
        return [ButtonEvent(timestamp=ts, button=button, pressed=value == 1)]

    def _parse_abs(
        self, code: int, value: int, ts: float,
    ) -> list[InputEvent]:
        # D-pad arrives on the hat axes as -1 / 0 / +1. We translate
        # axis movement into discrete button down/up events so the
        # Switch sees the dpad as four independent buttons.
        if code in (DPAD_AXIS_X, DPAD_AXIS_Y):
            previous = self._dpad_state[code]
            new = -1 if value < 0 else (1 if value > 0 else 0)
            if new == previous:
                return []
            self._dpad_state[code] = new
            out: list[InputEvent] = []
            if previous != 0:
                released = DPAD_BUTTONS[(code, previous)]
                out.append(ButtonEvent(timestamp=ts, button=released, pressed=False))
            if new != 0:
                pressed = DPAD_BUTTONS[(code, new)]
                out.append(ButtonEvent(timestamp=ts, button=pressed, pressed=True))
            return out

        # Analog triggers (L2 / R2). Always emit a TriggerEvent (panels
        # listen for it); also emit a ButtonEvent on threshold crossings
        # so the Switch sees a normal ZL/ZR press.
        trigger_btn = self.mapping.triggers.get(code)
        if trigger_btn is not None:
            return self._parse_trigger(code, value, ts, trigger_btn)

        target = self.mapping.sticks.get(code)
        if target is None:
            return []
        stick, axis = target
        scaled = self._scale_axis(code, value)
        if abs(scaled) < self.mapping.deadzone:
            scaled = 0
        if axis == "y" and self.mapping.invert_y:
            scaled = -scaled
        x, y = self._last_stick[stick]
        if axis == "x":
            x = scaled
        else:
            y = scaled
        new = (x, y)
        if new == self._last_stick[stick]:
            # No change after deadzone — drop. This is what filters
            # out the swarm of "the stick is at rest but evdev keeps
            # reporting tiny non-zero values" events.
            return []
        self._last_stick[stick] = new
        return [StickEvent(timestamp=ts, stick=stick, x=x, y=y)]

    def _parse_trigger(
        self, code: int, raw: int, ts: float, button: Button,
    ) -> list[InputEvent]:
        bounds = self._trigger_bounds.get(code)
        if bounds is None:
            return []
        lo, hi = bounds
        if hi == lo:
            return []
        # Linear scale to [0, 100].
        pct = max(0, min(100, round((raw - lo) / (hi - lo) * 100)))
        events: list[InputEvent] = []
        if pct != self._last_trigger_value.get(code):
            self._last_trigger_value[code] = pct
            events.append(TriggerEvent(timestamp=ts, button=button, value=pct))
        # Threshold crossing → digital ZL/ZR ButtonEvent. The trigger is
        # treated as held while value ≥ threshold, released below.
        threshold = self.mapping.trigger_threshold
        was_pressed = self._trigger_pressed.get(code, False)
        is_pressed = pct >= threshold
        if is_pressed != was_pressed:
            self._trigger_pressed[code] = is_pressed
            events.append(
                ButtonEvent(timestamp=ts, button=button, pressed=is_pressed)
            )
        return events
