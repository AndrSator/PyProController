# Usage

PyProController turns your Linux box into a virtual Nintendo Switch Pro Controller. You can drive it from Python scripts (see the [README](README.md) for the library API) or use the bundled CLI tools to forward a real USB/Bluetooth controller — DualSense, Xbox pad, anything the kernel exposes as a gamepad — to the Switch in real time, with optional macro recording and replay.

This guide assumes you've already installed the package per the [README](README.md). All snippets below use `.venv/bin/python` explicitly so they work the same whether or not you've activated the venv (`source .venv/bin/activate`); `sudo` doesn't preserve venv activation anyway.

## Permissions

Two separate things need elevated access:

- **`/dev/input/eventN`** (the gamepad). Either run with `sudo`, or add yourself to the `input` group once and forget about it:
  ```bash
  sudo usermod -aG input $USER
  # log out and back in for the group to apply
  ```
- **HCI socket** (Bluetooth). nxbt needs root, period — group membership doesn't help. Only the *real-Switch* commands need this; `test_controller.py` runs as your normal user with `input` group.

## Test your controller (no Switch needed)

`test_controller.py` opens your gamepad and shows a live rich panel: held buttons (with face-button glyphs and dpad arrows in their colors), stick positions on braille discs, L2/R2 trigger pressure bars with a threshold marker, and a feed of recent events. No nxbt, no Bluetooth, no root (with `input` group). Useful for:

- Verifying the gamepad is detected and the button mapping does what you expect.
- Tuning the L2/R2 threshold until "held to fire" feels right for your game.
- Confirming the touchpad click reaches us (it lives on a separate evdev sub-node, automatically opened alongside the main pad).

```bash
.venv/bin/python test_controller.py
.venv/bin/python test_controller.py --device /dev/input/event23
.venv/bin/python test_controller.py --threshold 50         # require 50% pull to trigger ZL/ZR
.venv/bin/python test_controller.py --mapping function     # Cross→A instead of Cross→B
```

Press buttons, move sticks, pull triggers. Ctrl+C to stop.

## The `adapter.py` tool

### Relay a real controller to the Switch

```bash
sudo .venv/bin/python adapter.py relay
```

Add `--monitor` to see the same live panel as `test_controller.py` during the session:

```bash
sudo .venv/bin/python adapter.py --monitor relay
```

**First pair only**: when adapter.py says *"First-time pairing"*, open *System Settings → Controllers → Change Grip/Order* on the Switch. nxbt advertises and the Switch picks it up. After connecting, the Switch's MAC is saved to `~/.config/pyprocontroller/switch.json`.

**Subsequent runs**: the Switch can be on its home screen, in a game, or even sleeping (with *Wake-up via Bluetooth* enabled). adapter.py reads the saved MAC and reconnects directly — no menu navigation, no dialogs.

If you ever need to forget the saved Switch and re-pair (different console, factory reset, etc.):

```bash
sudo .venv/bin/python adapter.py --forget-switch relay
```

### Record a macro

Live relay + dump the event stream to JSON. Ctrl+C to stop.

```bash
sudo .venv/bin/python adapter.py --monitor record --output recording.json
```

The JSON is plain text — open it and tweak it by hand if needed.

### Replay a macro

```bash
sudo .venv/bin/python adapter.py --monitor replay --input recording.json
sudo .venv/bin/python adapter.py replay --input recording.json --speed 2
```

Replay always finishes with a "neutral" packet (no buttons, sticks centred), so a stuck button never survives the end of playback.

## Flags reference

| Flag | Where | Effect |
| --- | --- | --- |
| `--monitor` | top-level | Show the live rich panel (sticks, triggers, held, recent feed). Off by default. |
| `--verbose` | top-level | DEBUG-level logging. |
| `--forget-switch` | top-level | Delete the saved Switch MAC and re-pair via Change Grip/Order. |
| `--device /dev/input/eventN` | `relay`, `record` | Skip autodetect and use a specific node. |
| `--mapping position` / `function` | `relay`, `record` | Face-button mapping preset. |
| `--trigger-threshold N` | `relay`, `record`, `replay` | L2/R2 press cutoff in percent (default 30). |
| `--speed N` | `replay` | Playback speed multiplier (1.0 = real-time, 2.0 = double-speed). |

## Troubleshooting

### Find your gamepad

```bash
.venv/bin/python -c "
from pyprocontroller.adapter import EvdevInputSource
print('All evdev nodes:')
for p, n in EvdevInputSource.list_devices():
    print(' ', p, n)
print()
print('Recognised as gamepads:')
for p, n in EvdevInputSource.list_gamepads():
    print(' ', p, n)
"
```

`list_gamepads()` filters by capabilities (face button + analog axis), so the DualSense's touchpad / motion-sensor / headset sub-nodes are excluded from the list. Prefix with `sudo` if you're not in the `input` group.

### Common issues

- **`PermissionError` opening `/dev/input/event*`** — you're not in the `input` group yet. Either re-login after `usermod -aG input $USER`, or run with `sudo`.
- **`list_gamepads()` returns nothing but the controller is plugged in.** Your kernel maps the controller's face button to a different code than `BTN_SOUTH`. Inspect raw capabilities:
  ```bash
  sudo .venv/bin/python -c "
  import evdev
  for p in evdev.list_devices():
      d = evdev.InputDevice(p); caps = d.capabilities(absinfo=False)
      keys = set(caps.get(evdev.ecodes.EV_KEY, []))
      axes = set(caps.get(evdev.ecodes.EV_ABS, []))
      print(p, d.name, 'BTN_SOUTH=', evdev.ecodes.BTN_SOUTH in keys, 'ABS_X=', evdev.ecodes.ABS_X in axes)
      d.close()
  "
  ```
- **Reconnect hangs forever** — the saved MAC doesn't match the Switch (you paired with a different console, factory-reset the Switch, etc.). Run once with `--forget-switch` to drop the saved MAC and re-pair.
- **Switch doesn't react after first-time pairing** — you're still on the *Change Grip/Order* screen. Press B to back out; the Switch ignores controller input on that screen by design.
- **Stick axis inverted (push up → goes down in-game)** — the Y-axis convention disagrees with what nxbt expects. Build a custom `Mapping` with `invert_y=False` and pass it to `EvdevInputSource`.
- **DBus errors from nxbt** — the venv was created without `--system-site-packages`. nxbt imports `dbus` from the apt-installed `python3-dbus` and can't find it from a fully isolated venv.
