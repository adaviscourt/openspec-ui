"""Command palette: a modal listing available actions."""

from __future__ import annotations

from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Label, ListItem, ListView


class PaletteItem(ListItem):
    def __init__(self, label: str, action: str) -> None:
        super().__init__(Label(label), name=action)


class CommandPaletteScreen(ModalScreen):
    CSS = """
    CommandPaletteScreen {
        align: center middle;
    }
    #palette {
        width: 60;
        max-width: 90%;
        height: auto;
        max-height: 70%;
        border: round $primary;
        background: $panel;
    }
    #palette Label.title {
        padding: 0 1;
        text-style: bold;
        background: $primary;
        color: $text;
    }
    """

    BINDINGS = [Binding("escape", "cancel", "Cancel", show=True)]

    def __init__(self) -> None:
        super().__init__()
        # (label, action_method_name) — actions dispatched on the app.
        self._actions = [
            ("Open dashboard", "open_dashboard"),
            ("Open kanban", "open_kanban"),
            ("Refresh current view", "refresh_active"),
            ("New change", "open_new_change"),
            ("Quit", "quit"),
        ]

    def compose(self):
        with Vertical(id="palette"):
            yield Label("Command palette", classes="title")
            yield ListView(
                *[PaletteItem(label, action) for label, action in self._actions],
                id="list",
            )

    def on_mount(self) -> None:
        self.query_one("#list", ListView).focus()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        action = event.item.name
        self.dismiss(action)

    def action_cancel(self) -> None:
        self.dismiss(None)
