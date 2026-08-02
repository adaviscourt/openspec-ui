"""A small confirmation modal used before destructive/jarring actions."""

from __future__ import annotations

from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Label


class ConfirmScreen(ModalScreen):
    """A yes/no modal. Dismisses with True (confirm) or False (cancel).

    `message` is shown as the body; `title` as the heading. The default
    focus is on the Cancel button so a reflexive Enter won't accidentally
    trigger the destructive action.
    """

    CSS = """
    ConfirmScreen {
        align: center middle;
    }
    #confirm-box {
        width: 64;
        max-width: 90%;
        height: auto;
        border: round $primary;
        background: $panel;
        padding: 1 2;
    }
    #confirm-title {
        text-style: bold;
        padding-bottom: 1;
    }
    #confirm-message {
        padding-bottom: 1;
    }
    #confirm-buttons {
        align-horizontal: right;
        height: auto;
    }
    #confirm-buttons Button {
        margin-left: 1;
    }
    """

    BINDINGS = [Binding("escape", "cancel", "Cancel", show=True)]

    def __init__(self, title: str, message: str) -> None:
        super().__init__()
        self._title = title
        self._message = message

    def compose(self):
        with Vertical(id="confirm-box"):
            yield Label(self._title, id="confirm-title")
            yield Label(self._message, id="confirm-message")
            with Vertical(id="confirm-buttons"):
                yield Button("Cancel", id="cancel", variant="default")
                yield Button("Proceed", id="proceed", variant="warning")

    def on_mount(self) -> None:
        # Default focus on Cancel so Enter alone won't confirm.
        self.query_one("#cancel", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "proceed":
            self.dismiss(True)
        elif event.button.id == "cancel":
            self.dismiss(False)

    def action_cancel(self) -> None:
        self.dismiss(False)
