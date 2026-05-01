"""Visual mappings for ``Button`` values.

Two plain dicts plus a small rich helper. The dicts contain no markup
so any consumer — ``rich``, plain ANSI, a Tk label, an HTML page —
can build its own renderer on top.

Usage::

    from pyprocontroller.glyphs import (
        BUTTON_GLYPHS, BUTTON_COLORS, format_button_rich,
    )

    BUTTON_GLYPHS["A"]            # "🅐"
    BUTTON_COLORS["A"]            # "red"
    format_button_rich("A")       # "[red]🅐[/red]"
    format_button_rich("UNKNOWN") # "[bold]UNKNOWN[/bold]"  (graceful fallback)
"""
from __future__ import annotations


# Glyph for each button. Strings, no markup.
# Buttons not present here fall back to their plain name.
BUTTON_GLYPHS: dict[str, str] = {
    "A": "🅐",
    "B": "🅑",
    "X": "🅧",
    "Y": "🅥",
    "DPAD_UP": "▲",
    "DPAD_RIGHT": "►",
    "DPAD_DOWN": "▼",
    "DPAD_LEFT": "◄",
    "MINUS": "−",
    "PLUS": "+",
    "HOME": "⌂",
    "CAPTURE": "◉",
}


# Color name per button. Values are rich-compatible color names but
# they are intentionally plain strings so a non-rich consumer can map
# them to ANSI codes, hex colors, CSS classes, etc.
# Buttons not present here fall back to "bold".
BUTTON_COLORS: dict[str, str] = {
    "A": "red",
    "B": "yellow",
    "X": "blue",
    "Y": "green",
    "DPAD_UP": "bold",
    "DPAD_RIGHT": "bold",
    "DPAD_DOWN": "bold",
    "DPAD_LEFT": "bold",
}


_DEFAULT_COLOR = "bold"


def format_button_rich(name: str) -> str:
    """Return a ``rich``-markup string for ``name``.

    ``name`` is the value of a :class:`pyprocontroller.Button` (e.g.
    ``"A"``, ``"DPAD_DOWN"``). Unknown names fall back to their plain
    text wrapped in ``[bold]…[/bold]``.
    """
    glyph = BUTTON_GLYPHS.get(name, name)
    color = BUTTON_COLORS.get(name, _DEFAULT_COLOR)
    return f"[{color}]{glyph}[/{color}]"
