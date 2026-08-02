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
        Binding("p", "toggle_live", "Live", show=True),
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
        # Live refresh: poll for external changes (agent edits, edits in
        # another window) on a cheap mtime-gated cadence.
        self.set_interval(1.0, self._tick)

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
        self._render_title()

    # -- live refresh ----------------------------------------------------

    def _render_title(self) -> None:
        self.query_one("#title", Static).update(
            f"[b]Kanban — change pipeline[/b]  {self.app.live_label}"  # type: ignore[attr-defined]
        )

    def _tick(self) -> None:
        # Only poll when this screen is visible (top of the stack), live refresh
        # is on, and the app isn't suspended into $EDITOR. The mtime probe is
        # cheap (stat-only); reload only fires when something actually moved.
        if not self.app.live_refresh:  # type: ignore[attr-defined]
            return
        if self is not self.app.screen:  # type: ignore[attr-defined]
            return
        if self.app.foreground_busy():  # type: ignore[attr-defined]
            return
        try:
            if self.client().has_changed():
                self.reload()
        except Exception:
            # Never let the poller crash the app; the next tick will retry.
            pass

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
        # Re-baseline the change cache so a stale mtime snapshot doesn't trigger
        # one redundant poll reload immediately after a forced refresh.
        self.client().reset_change_cache()

    def action_toggle_live(self) -> None:
        self.app.toggle_live_refresh()  # type: ignore[attr-defined]
        self._render_title()
