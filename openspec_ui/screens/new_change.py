"""New-change modal: prompts for a kebab-case name and creates the change."""

from __future__ import annotations

from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Label


class NewChangeScreen(ModalScreen):
    CSS = """
    NewChangeScreen {
        align: center middle;
    }
    #new-change {
        width: 60;
        max-width: 90%;
        height: auto;
        border: round $primary;
        background: $panel;
        padding: 1 2;
    }
    Label.title {
        text-style: bold;
        padding-bottom: 1;
    }
    #status {
        padding-top: 1;
    }
    """

    BINDINGS = [Binding("escape", "cancel", "Cancel", show=True)]

    def compose(self):
        with Vertical(id="new-change"):
            yield Label("Create a new change", classes="title")
            yield Label("Enter a kebab-case name (e.g. add-dark-mode):")
            yield Input(id="name", placeholder="add-dark-mode")
            yield Label("", id="status")

    def on_mount(self) -> None:
        self.query_one("#name", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        name = (event.value or "").strip()
        if not name:
            self._status("[red]Name cannot be empty.[/red]")
            return
        client = self.app.client  # type: ignore[attr-defined]
        success, message = client.new_change(name)
        if success:
            self._status(f"[green]{message}[/green]")
            # Notify the parent screen to refresh, then close.
            self.set_timer(0.4, lambda: self.dismiss(("created", name)))
        else:
            self._status(f"[red]{message}[/red]")

    def _status(self, msg: str) -> None:
        self.query_one("#status", Label).update(msg)

    def action_cancel(self) -> None:
        self.dismiss(None)
