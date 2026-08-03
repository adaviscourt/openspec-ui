"""Small shared widgets: the status bar and the empty-state placeholder."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Digits, Input, Label, Static

__all__ = ["StatusBar", "EmptyState", "Stat", "FilterBar"]


class StatusBar(Horizontal):
    """Persistent strip carrying the resolved root and the live-refresh state.

    This owns the state display that screen titles used to carry. Because
    transient messages now go to toasts, nothing overwrites it, so the root and
    the live indicator stay visible at all times.

    The indicator tracks `App.live_refresh` (a reactive), so pressing the
    pause key updates every mounted status bar without each screen having to
    push the change itself.
    """

    def compose(self) -> ComposeResult:
        yield Static("", id="status-root")
        yield Static("", id="status-live")

    def on_mount(self) -> None:
        self._render_root()
        self._render_live(self.app.live_refresh)  # type: ignore[attr-defined]
        # Re-render whenever the app's live-refresh flag flips.
        self.watch(self.app, "live_refresh", self._render_live, init=False)

    def _render_root(self) -> None:
        root = getattr(self.app, "root", None)
        self.query_one("#status-root", Static).update(
            f"[$text-muted]{root}[/]" if root else ""
        )

    def _render_live(self, live: bool) -> None:
        self.query_one("#status-live", Static).update(
            "[$text-success]● live[/]" if live else "[$text-muted]○ paused[/]"
        )


class Stat(Vertical):
    """One headline figure with its label, e.g. the count of active changes."""

    def __init__(
        self, label: str, value: int = 0, *, id: str | None = None, classes: str = ""
    ) -> None:
        super().__init__(id=id, classes=f"stat {classes}".strip())
        self._label = label
        self._value = value

    def compose(self) -> ComposeResult:
        yield Digits(str(self._value))
        yield Static(self._label, classes="stat-label")

    def set_value(self, value: int) -> None:
        self.query_one(Digits).update(str(value))


class FilterBar(Horizontal):
    """A hidden-by-default filter input, revealed by `/`.

    The filter narrows data the screen has already loaded — it is never a
    re-query — so it costs nothing and cannot fall out of step with disk. The
    typed value lives here for the life of the screen and is never persisted.
    """

    INPUT_ID = "filter-input"

    def compose(self) -> ComposeResult:
        yield Label("/", classes="filter-prompt")
        yield Input(placeholder="filter by name", id=self.INPUT_ID)

    def on_mount(self) -> None:
        self.display = False

    @property
    def _input(self) -> Input:
        return self.query_one(f"#{self.INPUT_ID}", Input)

    @property
    def value(self) -> str:
        return self._input.value.strip()

    @property
    def active(self) -> bool:
        return self.display

    def reveal(self) -> None:
        self.display = True
        self._input.focus()

    def dismiss_filter(self) -> None:
        """Clear the filter and hide the bar."""
        self._input.value = ""
        self.display = False


class EmptyState(Static):
    """A centred placeholder for a view with nothing to show.

    Used instead of dim inline text so an empty list reads as a deliberate
    state rather than a failed render.
    """

    def __init__(self, message: str, *, id: str | None = None) -> None:
        super().__init__(message, id=id, classes="empty-state")

    def set_message(self, message: str) -> None:
        self.update(message)
