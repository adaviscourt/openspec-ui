"""The Textual App and shared app-level behavior."""

from __future__ import annotations

from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding

from openspec_ui.client import OpenSpecClient
from openspec_ui.screens.dashboard import DashboardScreen
from openspec_ui.screens.kanban import KanbanScreen
from openspec_ui.screens.detail import DetailScreen
from openspec_ui.screens.palette import CommandPaletteScreen
from openspec_ui.screens.new_change import NewChangeScreen


class OpenSpecUIApp(App):
    """Interactive dashboard for an OpenSpec root (thin client; owns no state)."""

    CSS = """
    Screen {
        background: $surface;
    }
    #board {
        height: 1fr;
    }
    .column {
        width: 1fr;
        border: round $primary-background 50%;
        padding: 0 1;
        margin: 0 1;
    }
    .column-title {
        text-style: bold;
        color: $text;
        background: $primary-background;
        padding: 0 1;
        width: 100%;
    }
    .column-list {
        height: 1fr;
    }
    .card {
        width: 100%;
    }
    """

    TITLE = "openspec-ui"
    SUB_TITLE = "manage your openspecs"

    BINDINGS = [
        Binding("ctrl+p", "command_palette", "Command palette", show=True),
        Binding("q", "quit", "Quit", show=True),
        Binding("ctrl+c", "quit", "Quit", show=False),
    ]

    def __init__(self, client: OpenSpecClient, root: Path) -> None:
        super().__init__()
        self.client = client
        self.root = root
        # Ephemeral live-refresh state (NOT persisted — thin-client invariant):
        # `live_refresh` toggles the poller; `_in_editor` flags a suspended
        # $EDITOR session so polling never races a half-saved file.
        self.live_refresh: bool = True
        self._in_editor: bool = False

    # -- lifecycle -------------------------------------------------------

    def on_mount(self) -> None:
        self.push_screen(DashboardScreen())

    # -- navigation actions ---------------------------------------------

    def open_dashboard(self) -> None:
        # Pop back to the dashboard if it exists, else push a fresh one.
        for screen in reversed(self.screen_stack):
            if isinstance(screen, DashboardScreen):
                while self.screen is not screen:
                    self.pop_screen()
                if isinstance(self.screen, DashboardScreen):
                    self.screen.reload()
                return
        self.pop_screen()
        self.push_screen(DashboardScreen())

    def open_kanban(self) -> None:
        for screen in reversed(self.screen_stack):
            if isinstance(screen, KanbanScreen):
                while self.screen is not screen:
                    self.pop_screen()
                if isinstance(self.screen, KanbanScreen):
                    self.screen.reload()
                return
        self.push_screen(KanbanScreen())

    def open_detail(self, change_name: str) -> None:
        self.push_screen(DetailScreen(change_name=change_name))

    def refresh_active(self) -> None:
        screen = self.screen
        if hasattr(screen, "reload"):
            screen.reload()

    # -- live refresh ----------------------------------------------------

    def toggle_live_refresh(self) -> None:
        """Flip the ephemeral live-refresh flag (not persisted)."""
        self.live_refresh = not self.live_refresh

    def foreground_busy(self) -> bool:
        """True when polling should skip: the app is suspended into $EDITOR.

        (Modals and non-top screens are handled by each screen's own "am I the
        top screen?" check in its tick.)
        """
        return self._in_editor

    @property
    def live_label(self) -> str:
        """Glyph shown in screen titles so the live/paused state is always visible."""
        return "[green]● live[/green]" if self.live_refresh else "[dim]○ paused[/dim]"

    # -- modal actions ---------------------------------------------------

    def action_command_palette(self) -> None:
        self.push_screen(CommandPaletteScreen(), self._palette_result)

    def _palette_result(self, action: str | None) -> None:
        if not action:
            return
        dispatch = {
            "open_dashboard": self.open_dashboard,
            "open_kanban": self.open_kanban,
            "refresh_active": self.refresh_active,
            "open_new_change": self.open_new_change,
            "quit": self.exit,
        }
        handler = dispatch.get(action)
        if handler is not None:
            handler()

    def open_new_change(self) -> None:
        self.push_screen(NewChangeScreen(), self._new_change_result)

    def _new_change_result(self, result) -> None:
        # result is None (cancelled) or ("created", name).
        if result is None:
            return
        kind, name = result
        if kind == "created":
            # Refresh the underlying screen so the new change appears.
            screen = self.screen
            if hasattr(screen, "reload"):
                screen.reload()
            self.open_detail(name)
