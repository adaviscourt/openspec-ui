"""Dashboard screen: lists changes and specs for the resolved root."""

from __future__ import annotations

from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

from openspec_ui.client import Change, ChangeStage


def progress_bar(change: Change, width: int = 16) -> str:
    if change.total_tasks <= 0:
        return "─" * width
    filled = round((change.completed_tasks / change.total_tasks) * width)
    return "█" * filled + "░" * (width - filled)


class DashboardScreen(Screen):
    BINDINGS = [
        Binding("k", "kanban", "Kanban", show=True),
        Binding("n", "new", "New", show=True),
        Binding("r", "refresh", "Refresh", show=True),
        Binding("enter", "open_selected", "Open", show=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._changes: list[Change] = []

    # -- compose --------------------------------------------------------

    def compose(self) -> None:
        yield Header(show_clock=False)
        yield Static("", id="title")
        yield Static("", id="summary")
        yield VerticalScroll(
            Static("", id="changes_section"),
            ListView(id="changes"),
            Static("", id="specs_section"),
            ListView(id="specs"),
            id="body",
        )
        yield Footer()

    def on_mount(self) -> None:
        self.reload()
        # Focus the changes list so keyboard navigation works immediately.
        self.query_one("#changes", ListView).focus()

    # -- data ------------------------------------------------------------

    @property
    def app_(self):
        return self.app  # type: ignore[attr-defined]

    def client(self):
        return self.app.client  # type: ignore[attr-defined]

    def reload(self) -> None:
        try:
            changes = self.client().list_changes()
            specs = self.client().list_specs()
        except Exception as exc:  # surface CLI errors in-app, never crash
            self._render_error(str(exc))
            return
        self._changes = changes
        self._render_dashboard(changes, specs)
        # Highlight the first change (if any) so Enter opens it immediately.
        changes_list = self.query_one("#changes", ListView)
        if changes_list._nodes:
            try:
                changes_list.index = 0
            except Exception:
                pass

    # -- rendering ------------------------------------------------------

    def _render_error(self, message: str) -> None:
        self.query_one("#title", Static).update("openspec-ui — error")
        self.query_one("#summary", Static).update("")
        self.query_one("#changes_section", Static).update("")
        self.query_one("#specs_section", Static).update("")
        self.query_one("#changes", ListView).clear()
        self.query_one("#specs", ListView).clear()
        self.query_one("#body", VerticalScroll).update(
            Static(f"[red]Error:[/red] {message}\n\nIs `openspec` installed and on PATH?")
        )

    def _render_dashboard(self, changes: list[Change], specs) -> None:
        root = self.client().root()
        self.query_one("#title", Static).update(
            f"[b]OpenSpec Dashboard[/b]  [dim]{root}[/dim]"
        )

        archived = [c for c in changes if c.archived]
        draft = [c for c in changes if c.stage == ChangeStage.DRAFT]
        active = [c for c in changes if c.stage == ChangeStage.IN_PROGRESS]
        completed = [c for c in changes if c.stage == ChangeStage.COMPLETED]

        summary = (
            f"{len(specs)} specs · "
            f"{len(draft)} draft · {len(active)} active · "
            f"{len(completed)} completed · {len(archived)} archived"
        )
        self.query_one("#summary", Static).update(f"[dim]{summary}[/dim]")

        changes_list: ListView = self.query_one("#changes", ListView)
        changes_list.clear()
        section = self.query_one("#changes_section", Static)

        if not changes:
            section.update("[dim]No changes yet. Press [b]n[/b] to create one.[/dim]")
        else:
            section.update("[b]Changes[/b]")
            ordered = draft + active + completed + archived
            for change in ordered:
                label = (
                    f"[{change.stage}] {change.name}  "
                    f"[dim]{change.progress_label}[/dim]  "
                    f"{progress_bar(change)}"
                )
                changes_list.append(ListItem(Label(label), name=change.name))

        specs_section = self.query_one("#specs_section", Static)
        specs_list: ListView = self.query_one("#specs", ListView)
        specs_list.clear()
        if not specs:
            specs_section.update("[dim]No specs.[/dim]")
        else:
            specs_section.update("[b]Specifications[/b]")
            for spec in specs:
                noun = "requirement" if spec.requirement_count == 1 else "requirements"
                specs_list.append(
                    ListItem(
                        Label(
                            f"{spec.name}  [dim]{spec.requirement_count} {noun}[/dim]"
                        ),
                        name=spec.name,
                    )
                )

    # -- selection -------------------------------------------------------

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.list_view.id == "changes" and event.item.name:
            self.app.open_detail(event.item.name)  # type: ignore[attr-defined]

    # -- actions ---------------------------------------------------------

    def action_kanban(self) -> None:
        self.app.open_kanban()  # type: ignore[attr-defined]

    def action_new(self) -> None:
        self.app.open_new_change()  # type: ignore[attr-defined]

    def action_refresh(self) -> None:
        self.reload()

    def action_open_selected(self) -> None:
        changes: ListView = self.query_one("#changes", ListView)
        if changes.highlighted_child is not None:
            name = changes.highlighted_child.name
            if name:
                self.app.open_detail(name)  # type: ignore[attr-defined]
