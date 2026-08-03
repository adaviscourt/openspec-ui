"""The Textual App and shared app-level behavior."""

from __future__ import annotations

from pathlib import Path

from textual.app import App
from textual.binding import Binding
from textual.reactive import reactive

from openspec_ui.client import OpenSpecClient
from openspec_ui.commands import NavigationCommands, OpenSpecItems
from openspec_ui.screens.dashboard import DashboardScreen
from openspec_ui.screens.kanban import KanbanScreen
from openspec_ui.screens.detail import DetailScreen
from openspec_ui.screens.new_change import NewChangeScreen
from openspec_ui.screens.spec_detail import SpecDetailScreen


class OpenSpecUIApp(App):
    """Interactive dashboard for an OpenSpec root (thin client; owns no state)."""

    # All styling lives in app.tcss — one stylesheet, semantic tokens only.
    CSS_PATH = "app.tcss"

    TITLE = "openspec-ui"
    SUB_TITLE = "manage your openspecs"

    # Textual's own palette providers (theme switcher, screenshot, …) plus ours.
    COMMANDS = App.COMMANDS | {NavigationCommands, OpenSpecItems}

    BINDINGS = [
        # `?` is a printable key, so a focused Input swallows it before the
        # screen sees it — typing "?" into the filter still types a "?".
        Binding("question_mark", "show_help_panel", "Help", show=True),
        Binding("q", "quit", "Quit", show=True),
        Binding("ctrl+c", "quit", "Quit", show=False),
    ]

    # Ephemeral live-refresh state (NOT persisted — thin-client invariant).
    # Reactive so every mounted StatusBar re-renders on toggle without each
    # screen having to push the change itself.
    live_refresh: reactive[bool] = reactive(True)

    def __init__(self, client: OpenSpecClient, root: Path) -> None:
        super().__init__()
        self.client = client
        self.root = root
        # `_in_editor` flags a suspended $EDITOR session so polling never races
        # a half-saved file.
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

    def open_spec(self, spec_name: str) -> None:
        self.push_screen(SpecDetailScreen(spec_name=spec_name))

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

    # -- modal actions ---------------------------------------------------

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
