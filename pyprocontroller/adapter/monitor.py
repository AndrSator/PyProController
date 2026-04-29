"""Live ``rich`` panel showing controller state.

Used by both ``adapter.py`` (with ``--monitor``) and
``test_controller.py`` (always). Shows time, event count (optional),
held buttons, two stick discs side-by-side and the L2/R2 trigger bars
underneath, plus a rolling feed of the last events.

The renderer is purely state-driven: feed it ``InputEvent`` objects
through :meth:`LiveInputPanel.feed` and it figures out what to display.
"""

from __future__ import annotations

import math
import time
from collections import deque

from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table

from ..inputs import Stick
from .source import ButtonEvent, InputEvent, StickEvent, TriggerEvent

# ---- stick disc rendering ----------------------------------------------------

# Each braille glyph (U+2800..U+28FF) is a 2-wide × 4-tall pixel grid.
# In screen space those pixels are roughly square, so we get smooth
# curves at this small size. 16 cells × 8 cells = 32 × 32 pixels =
# square on screen.
_DISC_COLS = 16
_DISC_ROWS = 8

_BRAILLE_BITS = (
    (0x01, 0x02, 0x04, 0x40),
    (0x08, 0x10, 0x20, 0x80),
)


def _set_braille_pixel(grid, px, py):
    if 0 <= px < _DISC_COLS * 2 and 0 <= py < _DISC_ROWS * 4:
        grid[py // 4][px // 2] |= _BRAILLE_BITS[px % 2][py % 4]


def render_stick(x: int, y: int, label: str) -> str:
    """Braille disc with a position dot at ``(x, y) ∈ [-100, 100]²``."""
    cw = _DISC_COLS * 2
    ch = _DISC_ROWS * 4
    perim = [[0] * _DISC_COLS for _ in range(_DISC_ROWS)]
    arrow = [[0] * _DISC_COLS for _ in range(_DISC_ROWS)]

    cx = cw / 2 - 0.5
    cy = ch / 2 - 0.5
    radius = min(cw, ch) / 2 - 1

    for k in range(180):
        theta = math.pi * k / 90
        _set_braille_pixel(
            perim,
            round(cx + math.cos(theta) * radius),
            round(cy - math.sin(theta) * radius),
        )

    icx, icy = round(cx), round(cy)
    for d in (-2, -1, 0, 1, 2):
        _set_braille_pixel(perim, icx + d, icy)
        _set_braille_pixel(perim, icx, icy + d)

    dot_x = cx + (x / 100) * (radius - 1)
    dot_y = cy - (y / 100) * (radius - 1)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx * dx + dy * dy <= 2:
                _set_braille_pixel(arrow, round(dot_x) + dx, round(dot_y) + dy)

    lines = []
    for r in range(_DISC_ROWS):
        out = []
        for c in range(_DISC_COLS):
            if arrow[r][c]:
                out.append(f"[bold cyan]{chr(0x2800 + arrow[r][c])}[/bold cyan]")
            elif perim[r][c]:
                out.append(f"[dim]{chr(0x2800 + perim[r][c])}[/dim]")
            else:
                out.append(" ")
        lines.append("".join(out))

    body = "\n".join(lines)
    coords = f"[dim]({x:>4},{y:>4})[/dim]"
    return f"[bold]{label}[/bold]\n{body}\n{coords}"


# ---- trigger bar rendering ---------------------------------------------------


def render_trigger(value: int, threshold: int, label: str) -> str:
    """Vertical pressure bar, ``_DISC_ROWS`` rows tall.

    Fills from the bottom up. Sub-cell precision via the ▁▂▃▄▅▆▇█
    glyphs, so each row contributes 8 levels and the whole bar has
    ``8 × _DISC_ROWS`` discrete steps. Cyan once value ≥ threshold,
    dim white below; the threshold position is marked with ``──`` on
    the row that crosses it (only visible while the bar hasn't
    reached that row yet).

    Returned text is exactly ``label / 8 rows / pct`` = 10 lines, so
    it lines up with ``render_stick`` (``label / 8 rows / coords``).
    """
    height = _DISC_ROWS
    eighths_total = height * 8
    eighths_filled = round(value / 100 * eighths_total)
    threshold_eighths = round(threshold / 100 * eighths_total)
    above = value >= threshold
    color = "bold cyan" if above else "dim white"

    rows = []
    for row_from_bottom in range(height):
        row_low = row_from_bottom * 8
        row_high = row_low + 8
        filled = max(0, min(8, eighths_filled - row_low))

        if filled == 0:
            if row_low <= threshold_eighths < row_high:
                cell = "[yellow]──[/yellow]"
            else:
                cell = "[dim]··[/dim]"
        elif filled == 8:
            cell = f"[{color}]██[/{color}]"
        else:
            glyph = "▁▂▃▄▅▆▇"[filled - 1]
            cell = f"[{color}]{glyph}{glyph}[/{color}]"
        rows.append(cell)

    bar = "\n".join(reversed(rows))
    pct_color = "bold cyan" if above else "dim"
    return (
        f"[bold]{label}[/bold]\n"
        f"{bar}\n"
        f"[{pct_color}]{value:>3}%[/{pct_color}]"
    )


# ---- button glyphs for the "held" line ---------------------------------------

_BUTTON_GLYPHS: dict[str, str] = {
    "A": "[red]🅐[/red]",
    "B": "[yellow]🅑[/yellow]",
    "X": "[blue]🅧[/blue]",
    "Y": "[green]🅥[/green]",
    "DPAD_UP": "[bold]▲[/bold]",
    "DPAD_RIGHT": "[bold]►[/bold]",
    "DPAD_DOWN": "[bold]▼[/bold]",
    "DPAD_LEFT": "[bold]◄[/bold]",
}


def _format_held_button(button) -> str:
    glyph = _BUTTON_GLYPHS.get(button.value)
    if glyph is not None:
        return glyph
    return f"[bold]{button.value}[/bold]"


# ---- the panel ---------------------------------------------------------------


class LiveInputPanel:
    """``rich.live.Live`` wrapper that consumes ``InputEvent``s and
    keeps a tidy controller-state visualisation on screen.

    Use as a context manager::

        with LiveInputPanel("test", trigger_threshold=30) as panel:
            for event in source.events():
                panel.feed(event)
    """

    def __init__(
        self,
        title: str,
        *,
        show_count: bool = True,
        total: int | None = None,
        subtitle: str = "Ctrl+C to stop",
        trigger_threshold: int = 30,
        console: Console | None = None,
    ) -> None:
        self.title = title
        self.subtitle = subtitle
        self.show_count = show_count
        self.total = total
        self.trigger_threshold = trigger_threshold
        self.console = console or Console()
        self.state: dict = {
            "buttons": set(),
            "L": (0, 0),
            "R": (0, 0),
            "L2": 0,
            "R2": 0,
            "count": 0,
            "elapsed": 0.0,
        }
        self.recent: deque = deque(maxlen=8)
        self._t0: float | None = None
        self.live = Live(
            self._render(),
            console=self.console,
            refresh_per_second=20,
            transient=True,
        )

    def __enter__(self) -> "LiveInputPanel":
        self.live.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.live.__exit__(exc_type, exc, tb)

    # ---- ingest ----

    def feed(self, event: InputEvent) -> None:
        self.state["count"] += 1
        now = time.monotonic()
        if self._t0 is None:
            self._t0 = now
        self.state["elapsed"] = now - self._t0
        if isinstance(event, ButtonEvent):
            kind = "press" if event.pressed else "release"
            payload = event.button.value
            if event.pressed:
                self.state["buttons"].add(event.button)
            else:
                self.state["buttons"].discard(event.button)
            self.recent.append((self.state["elapsed"], kind, payload))
        elif isinstance(event, StickEvent):
            key = "L" if event.stick is Stick.LEFT else "R"
            self.state[key] = (event.x, event.y)
            self.recent.append(
                (
                    self.state["elapsed"],
                    "stick",
                    f"{key} ({event.x:>4},{event.y:>4})",
                )
            )
        elif isinstance(event, TriggerEvent):
            key = "L2" if event.button.value == "ZL" else "R2"
            self.state[key] = event.value
            # Trigger pressure changes are noisy — only log to the
            # recent feed when the digital threshold flips, which the
            # source already signals via a paired ButtonEvent. Skip
            # adding here.
        self.live.update(self._render())

    # ---- render ----

    def _render(self) -> Panel:
        info = Table.grid(padding=(0, 2))
        info.add_column(style="bold cyan", justify="right")
        info.add_column()
        mm, ss = divmod(self.state["elapsed"], 60)
        info.add_row("time", f"{int(mm):02d}:{ss:05.2f}")
        if self.show_count:
            count = f"[bold]{self.state['count']}[/bold]"
            if self.total is not None:
                count += f" / {self.total}"
            info.add_row("events", count)
        held_parts = [
            _format_held_button(b)
            for b in sorted(self.state["buttons"], key=lambda x: x.value)
        ]
        info.add_row(
            "held",
            " ".join(held_parts) if held_parts else "[dim]—[/dim]",
        )

        # Order: L2 bar │ L disc │ R disc │ R2 bar. The vertical bars
        # are exactly the same height as the disc body, so all four
        # columns line up on label / body / footer rows.
        l2_bar = render_trigger(self.state["L2"], self.trigger_threshold, "L2")
        l_disc = render_stick(*self.state["L"], "L stick")
        r_disc = render_stick(*self.state["R"], "R stick")
        r2_bar = render_trigger(self.state["R2"], self.trigger_threshold, "R2")
        sticks_row = Table.grid(padding=(0, 1))
        sticks_row.add_column()
        sticks_row.add_column()
        sticks_row.add_column()
        sticks_row.add_column()
        sticks_row.add_row(l2_bar, l_disc, r_disc, r2_bar)

        if self.recent:
            feed_lines = "\n".join(
                f"  [dim]{t:7.3f}[/dim]  [magenta]{kind:<7}[/magenta] {payload}"
                for t, kind, payload in self.recent
            )
        else:
            feed_lines = "[dim]waiting for input…[/dim]"
        recent_block = f"[bold]recent[/bold]\n{feed_lines}"

        bottom = Table.grid(padding=(0, 4))
        bottom.add_column(width=38, no_wrap=True)
        bottom.add_column()
        bottom.add_row(recent_block, sticks_row)

        return Panel(
            Group(info, "", bottom),
            title=self.title,
            subtitle=f"[dim]{self.subtitle}[/dim]",
            border_style="cyan",
        )
