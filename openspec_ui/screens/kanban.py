"""Kanban screen: changes arranged into pipeline-stage columns."""

from __future__ import annotations

from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

from openspec_ui.client import Change, ChangeStage


STAGES = ChangeStage.all()


class KanbanColumn(Vertical):
    """A single kanban column: a header + a list of change cards."""

    def __init__(self, stage: str) -> None:
        super().__init__(classes="column")
        self.stage = stage

    def compose(self):
        yield Label(self.stage, classes="column-title")
        yield ListView(classes="column-list")

    def set_cards(self, changes: list[Change]) -> None:
        lv: ListView = self.query_one(ListView)
        lv.clear()
        for change in changes:
            lv.append(
                ListItem(
                    Label(
                        f"{change.name}\n[dim]{change.progress_label}[/dim]",
                        classes="card",
                    ),
                    name=change.name,
                )
            )
        title: Label = self.query_one(".column-title", Label)
        title.update(f"{self.stage} ({len(changes)})")


class KanbanScreen(Screen):
    BINDINGS = [
        Binding("d", "dashboard", "Dashboard", show=True),
        Binding("n", "new", "New", show=True),
        Binding("r", "refresh", "Refresh", show=True),
        Binding("left", "focus_prev", "Prev column", show=True),
        Binding("right", "focus_next", "Next column", show=True),
        Binding("h", "focus_prev", show=False),
        Binding("l", "focus_next", show=False),
        Binding("enter", "open_selected", "Open", show=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._columns: dict[str, KanbanColumn] = {}

    def compose(self) -> None:
        yield Header(show_clock=False)
        yield Static("[b]Kanban — change pipeline[/b]", id="title")
        with Horizontal(id="board"):
            for stage in STAGES:
                col = KanbanColumn(stage)
                self._columns[stage] = col
                yield col
        yield Footer()

    def on_mount(self) -> None:
        self.reload()
        # Start focus on the first column that has cards (or the first column).
        self._focus_initial_column()

    # -- data ------------------------------------------------------------

    def client(self):
        return self.app.client  # type: ignore[attr-defined]

    def reload(self) -> None:
        try:
            changes = self.client().list_changes()
        except Exception as exc:
            self.query_one("#title", Static).update(
                f"[red]Error:[/red] {exc}"
            )
            for col in self._columns.values():
                col.set_cards([])
            return
        grouped: dict[str, list[Change]] = {stage: [] for stage in STAGES}
        for change in changes:
            grouped[change.stage].append(change)
        for stage, col in self._columns.items():
            col.set_cards(grouped[stage])

    def _focus_initial_column(self) -> None:
        target: ListView | None = None
        for stage in STAGES:
            lv: ListView = self._columns[stage].query_one(ListView)
            if lv._nodes:  # has cards
                target = lv
                break
        if target is None:
            target = self._columns[STAGES[0]].query_one(ListView)
        target.focus()

    # -- navigation ------------------------------------------------------

    def _column_listviews(self) -> list[ListView]:
        return [self._columns[stage].query_one(ListView) for stage in STAGES]

    def _focused_index(self) -> int:
        lvs = self._column_listviews()
        for i, lv in enumerate(lvs):
            if lv.has_focus:
                return i
        return -1

    def action_focus_prev(self) -> None:
        i = self._focused_index()
        if i > 0:
            self._column_listviews()[i - 1].focus()

    def action_focus_next(self) -> None:
        i = self._focused_index()
        lvs = self._column_listviews()
        if 0 <= i < len(lvs) - 1:
            lvs[i + 1].focus()

    def action_open_selected(self) -> None:
        i = self._focused_index()
        if i < 0:
            return
        lv = self._column_listviews()[i]
        if lv.highlighted_child is not None and lv.highlighted_child.name:
            self.app.open_detail(lv.highlighted_child.name)  # type: ignore[attr-defined]

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.item.name:
            self.app.open_detail(event.item.name)  # type: ignore[attr-defined]

    # -- actions ---------------------------------------------------------

    def action_dashboard(self) -> None:
        self.app.open_dashboard()  # type: ignore[attr-defined]

    def action_new(self) -> None:
        self.app.open_new_change()  # type: ignore[attr-defined]

    def action_refresh(self) -> None:
        self.reload()
