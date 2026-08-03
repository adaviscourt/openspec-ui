"""Kanban screen: changes arranged into pipeline-stage columns."""

from __future__ import annotations

from textual import work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static
from textual.worker import get_current_worker

from openspec_ui.client import Change, ChangeStage
from openspec_ui.theme import progress_bar, stage_style
from openspec_ui.widgets import EmptyState, FilterBar, StatusBar


STAGES = ChangeStage.all()


#: Cards are narrow, so their bar is shorter than the dashboard's. Sized to
#: fit a column at 80 terminal columns, where each of the four is ~14 cells.
CARD_PROGRESS_WIDTH = 10


class ChangeCard(Vertical):
    """One change as a kanban card: name, progress bar, task count.

    Structure and styling are split: the pieces are separate widgets carrying
    CSS classes, rather than one Label with colour markup baked into a string.
    """

    def __init__(self, change: Change) -> None:
        super().__init__(classes=f"card {stage_style(change.stage).css_class}")
        self.change = change

    def compose(self):
        yield Static(self.change.name, classes="card-name")
        yield Static(
            progress_bar(self.change, width=CARD_PROGRESS_WIDTH),
            classes="card-progress",
        )
        yield Static(self.change.progress_label, classes="card-tasks")


class KanbanColumn(Vertical):
    """A single kanban column: a header + a list of change cards."""

    def __init__(self, stage: str) -> None:
        super().__init__(classes="column")
        self.stage = stage

    def compose(self):
        # The heading carries the stage's own colour class, so a column is
        # identifiable without reading its label. Name and count are separate
        # widgets so the count stays pinned right and the name ellipsizes
        # under it — a trailing count gets truncated away on narrow columns.
        style = stage_style(self.stage)
        with Horizontal(classes=f"column-title {style.css_class}"):
            yield Label(
                f"{style.glyph} {self.stage}", classes="column-title-name"
            )
            yield Label("0", classes="column-title-count")
        yield ListView(classes="column-list")
        yield EmptyState("", id=None)

    def _placeholder(self) -> EmptyState:
        return self.query_one(EmptyState)

    def set_cards(self, changes: list[Change]) -> None:
        lv: ListView = self.query_one(ListView)
        lv.clear()
        for change in changes:
            lv.append(ListItem(ChangeCard(change), name=change.name))
        self.query_one(".column-title-count", Label).update(str(len(changes)))
        # An empty column reads as a deliberate state, not a failed render.
        self._show_placeholder("[$text-muted]nothing here[/]" if not changes else None)

    def set_error(self, message: str) -> None:
        self._show_placeholder(f"[$text-error]{message}[/]")

    def set_placeholder(self, message: str) -> None:
        """Override the empty-column placeholder (e.g. while filtering)."""
        self._show_placeholder(message)

    def _show_placeholder(self, message: str | None) -> None:
        placeholder = self._placeholder()
        lv = self.query_one(ListView)
        if message is None:
            placeholder.display = False
            lv.display = True
            return
        placeholder.set_message(message)
        placeholder.display = True
        lv.display = False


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
        Binding("slash", "show_filter", "Filter", show=True),
        Binding("escape", "clear_filter", "Clear filter", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._columns: dict[str, KanbanColumn] = {}
        self._focused_once = False
        self._changes: list[Change] = []
        # Session-only; re-applied after every reload.
        self._filter = ""

    def compose(self) -> None:
        yield Header(show_clock=False, icon="")
        yield Static("Kanban — change pipeline", id="title")
        yield FilterBar(id="filter")
        with Horizontal(id="board"):
            for stage in STAGES:
                col = KanbanColumn(stage)
                self._columns[stage] = col
                yield col
        yield StatusBar()
        yield Footer()

    def on_mount(self) -> None:
        self.reload()
        # Live refresh: poll for external changes (agent edits, edits in
        # another window) on a cheap mtime-gated cadence.
        self.set_interval(1.0, self._tick)

    # -- data ------------------------------------------------------------

    def client(self):
        return self.app.client  # type: ignore[attr-defined]

    def reload(self) -> None:
        """Kick off a background read. Rendering happens on the UI thread."""
        self.query_one("#board", Horizontal).loading = True
        self._load()

    @work(thread=True, exclusive=True, group="openspec-read")
    def _load(self) -> None:
        # Off the UI thread; `exclusive` cancels a superseded read and the
        # is_cancelled checks stop a stale result landing over a newer one.
        worker = get_current_worker()
        try:
            changes = self.client().list_changes()
        except Exception as exc:
            if not worker.is_cancelled:
                self.app.call_from_thread(self._finish_error, str(exc))
            return
        if not worker.is_cancelled:
            self.app.call_from_thread(self._finish_load, changes)

    def _finish_load(self, changes: list[Change]) -> None:
        self.query_one("#board", Horizontal).loading = False
        self._changes = changes
        self._repaint()
        # Focus is set after the first load lands, so it can land on the first
        # column that actually has cards rather than on an empty one.
        if not self._focused_once:
            self._focused_once = True
            self._focus_initial_column()

    def _repaint(self) -> None:
        """Re-group and re-render already-loaded changes under the filter."""
        matching = [c for c in self._changes if self._filter in c.name.lower()]
        grouped: dict[str, list[Change]] = {stage: [] for stage in STAGES}
        for change in matching:
            grouped.setdefault(change.stage, []).append(change)
        filtered_out = self._filter and not matching and self._changes
        for stage, col in self._columns.items():
            col.set_cards(grouped.get(stage, []))
            if filtered_out:
                col.set_placeholder("[$foreground-muted]no match[/]")

    # -- filtering -------------------------------------------------------

    def action_show_filter(self) -> None:
        self.query_one("#filter", FilterBar).reveal()

    def action_clear_filter(self) -> None:
        self.query_one("#filter", FilterBar).dismiss_filter()
        self._filter = ""
        self._repaint()
        self._focus_initial_column()

    def on_input_changed(self, event) -> None:
        if event.input.id != FilterBar.INPUT_ID:
            return
        self._filter = event.value.strip().lower()
        self._repaint()

    def _finish_error(self, message: str) -> None:
        self.query_one("#board", Horizontal).loading = False
        self._render_error(message)

    # -- live refresh ----------------------------------------------------

    def _render_title(self) -> None:
        # State (root, live/paused) belongs to the StatusBar; the title only
        # names the screen so nothing can overwrite the indicator.
        self.query_one("#title", Static).update("Kanban — change pipeline")

    def _render_error(self, message: str) -> None:
        """Report a failed read as a toast plus a persistent inline state."""
        self.app.notify(message, title="Could not read openspec", severity="error")
        for col in self._columns.values():
            col.set_cards([])
            col.set_error(message)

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
