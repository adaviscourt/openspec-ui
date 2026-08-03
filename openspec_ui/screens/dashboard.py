"""Dashboard screen: lists changes and specs for the resolved root."""

from __future__ import annotations

from datetime import datetime, timezone

from textual import work
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.content import Content
from textual.screen import Screen
from textual.widgets import DataTable, Footer, Header, Label, ListItem, ListView, Static
from textual.worker import get_current_worker

from openspec_ui.client import Change, ChangeStage
from openspec_ui.theme import PROGRESS_WIDTH, progress_bar, stage_style
from openspec_ui.widgets import EmptyState, FilterBar, Stat, StatusBar

#: Below this terminal height the headline stat row costs more than it earns,
#: so it gives its rows back to the listing.
STAT_ROW_MIN_HEIGHT = 24

#: Below this terminal width the full column set overflows 80 columns, so the
#: least load-bearing column (Modified) is dropped rather than left to scroll
#: off the right edge.
NARROW_WIDTH = 90


def format_modified(raw: str | None) -> str:
    """Render an ISO timestamp as a compact age ("3h", "2d"), or "—" if absent."""
    if not raw:
        return "—"
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return raw[:10]
    delta = datetime.now(timezone.utc) - stamp
    seconds = int(delta.total_seconds())
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


class DashboardScreen(Screen):
    BINDINGS = [
        Binding("k", "kanban", "Kanban", show=True),
        Binding("n", "new", "New", show=True),
        Binding("r", "refresh", "Refresh", show=True),
        Binding("p", "toggle_live", "Live", show=True),
        Binding("enter", "open_selected", "Open", show=True),
        Binding("slash", "show_filter", "Filter", show=True),
        Binding("escape", "clear_filter", "Clear filter", show=False),
    ]

    #: Changes table columns as (label, width). Widths are explicit because
    #: DataTable does not measure Content cells, so colour-marked-up columns
    #: would otherwise collapse to the width of their header text.
    COLUMNS = (
        ("Stage", 13),  # "◆ In Progress"
        ("Change", 32),
        ("Progress", PROGRESS_WIDTH),
        ("Tasks", 13),  # "21/21 (100%)"
        ("Modified", 9),
    )

    #: Narrow terminals drop Modified and give the name column less room, so
    #: the remaining columns fit inside 80 cells without scrolling.
    COMPACT_COLUMNS = (
        ("Stage", 13),
        ("Change", 24),
        ("Progress", PROGRESS_WIDTH),
        ("Tasks", 13),
    )

    def __init__(self) -> None:
        super().__init__()
        self._changes: list[Change] = []
        self._specs: list = []
        self._compact: bool | None = None
        # Session-only: never persisted, and re-applied after every reload so
        # live refresh and filtering do not fight over the listing.
        self._filter = ""

    # -- compose --------------------------------------------------------

    def compose(self) -> None:
        yield Header(show_clock=False, icon="")
        yield Static("", id="title")
        yield FilterBar(id="filter")
        yield Horizontal(
            Stat("specs", id="stat-specs"),
            Stat("draft", id="stat-draft"),
            Stat("active", id="stat-active"),
            Stat("completed", id="stat-completed"),
            Stat("archived", id="stat-archived"),
            id="stats",
        )
        yield VerticalScroll(
            Static("Changes", id="changes_section"),
            DataTable(id="changes", cursor_type="row", zebra_stripes=True),
            EmptyState("", id="changes_empty"),
            Static("Specifications", id="specs_section"),
            ListView(id="specs"),
            EmptyState("", id="specs_empty"),
            id="body",
        )
        yield StatusBar()
        yield Footer()

    def on_mount(self) -> None:
        self._rebuild_columns()
        table = self.query_one("#changes", DataTable)
        self.query_one("#changes_empty", EmptyState).display = False
        self.query_one("#specs_empty", EmptyState).display = False
        self.reload()
        # Focus the changes table so keyboard navigation works immediately.
        table.focus()
        # Live refresh: poll for external changes on a cheap mtime-gated cadence.
        self.set_interval(1.0, self._tick)

    def on_resize(self) -> None:
        self._apply_stat_visibility()
        # Crossing the width breakpoint changes the column set, which means
        # rebuilding the table and repainting the rows we already have.
        if self._compact != (self.size.width < NARROW_WIDTH):
            self._rebuild_columns()
            self._render_changes(self._ordered(self._changes))

    def _apply_stat_visibility(self) -> None:
        self.query_one("#stats", Horizontal).display = (
            self.size.height >= STAT_ROW_MIN_HEIGHT
        )

    def _rebuild_columns(self) -> None:
        self._compact = self.size.width < NARROW_WIDTH
        columns = self.COMPACT_COLUMNS if self._compact else self.COLUMNS
        table = self.query_one("#changes", DataTable)
        table.clear(columns=True)
        for label, width in columns:
            table.add_column(label, key=label, width=width)

    # -- data ------------------------------------------------------------

    def client(self):
        return self.app.client  # type: ignore[attr-defined]

    # -- live refresh ----------------------------------------------------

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

    def reload(self) -> None:
        """Kick off a background read. Rendering happens on the UI thread."""
        self.query_one("#body", VerticalScroll).loading = True
        self._load()

    @work(thread=True, exclusive=True, group="openspec-read")
    def _load(self) -> None:
        # Runs off the UI thread so a slow `openspec` call never freezes input.
        # `exclusive` cancels a superseded read; the is_cancelled checks below
        # are what stop a stale result from overwriting a newer render.
        worker = get_current_worker()
        try:
            changes = self.client().list_changes()
            specs = self.client().list_specs()
        except Exception as exc:  # surface CLI errors in-app, never crash
            if not worker.is_cancelled:
                self.app.call_from_thread(self._finish_error, str(exc))
            return
        if not worker.is_cancelled:
            self.app.call_from_thread(self._finish_load, changes, specs)

    def _finish_load(self, changes: list[Change], specs) -> None:
        self.query_one("#body", VerticalScroll).loading = False
        self._changes = changes
        self._specs = list(specs)
        self._render_dashboard(changes, specs)

    def _finish_error(self, message: str) -> None:
        self.query_one("#body", VerticalScroll).loading = False
        self._render_error(message)

    # -- rendering ------------------------------------------------------

    def _render_error(self, message: str) -> None:
        # A failed read is reported twice on purpose: a toast so it is noticed,
        # and a persistent inline state so it is still readable afterwards. The
        # title keeps naming the screen either way.
        self.app.notify(message, title="Could not read openspec", severity="error")
        self._render_title()
        self.query_one("#changes", DataTable).clear()
        self.query_one("#specs", ListView).clear()
        self.query_one("#specs_empty", EmptyState).display = False
        self._show_changes_empty(
            f"[$text-error]{message}[/]\n\n"
            "[$text-muted]Is `openspec` installed and on PATH?[/]"
        )

    def _show_changes_empty(self, message: str | None) -> None:
        """Swap the changes table for a centred placeholder, or back again."""
        empty = self.query_one("#changes_empty", EmptyState)
        table = self.query_one("#changes", DataTable)
        if message is None:
            empty.display = False
            table.display = True
            return
        empty.set_message(message)
        empty.display = True
        table.display = False

    def _show_specs_empty(self, message: str | None) -> None:
        empty = self.query_one("#specs_empty", EmptyState)
        specs = self.query_one("#specs", ListView)
        if message is None:
            empty.display = False
            specs.display = True
            return
        empty.set_message(message)
        empty.display = True
        specs.display = False

    @staticmethod
    def _grouped(changes: list[Change]) -> tuple[list[Change], ...]:
        archived = [c for c in changes if c.archived]
        draft = [c for c in changes if c.stage == ChangeStage.DRAFT]
        active = [c for c in changes if c.stage == ChangeStage.IN_PROGRESS]
        completed = [c for c in changes if c.stage == ChangeStage.COMPLETED]
        return draft, active, completed, archived

    def _ordered(self, changes: list[Change]) -> list[Change]:
        """Changes in pipeline order: draft, active, completed, archived."""
        draft, active, completed, archived = self._grouped(changes)
        return draft + active + completed + archived

    def _render_dashboard(self, changes: list[Change], specs) -> None:
        self._render_title()
        self._apply_stat_visibility()

        draft, active, completed, archived = self._grouped(changes)

        self.query_one("#stat-specs", Stat).set_value(len(specs))
        self.query_one("#stat-draft", Stat).set_value(len(draft))
        self.query_one("#stat-active", Stat).set_value(len(active))
        self.query_one("#stat-completed", Stat).set_value(len(completed))
        self.query_one("#stat-archived", Stat).set_value(len(archived))

        self._render_changes(self._ordered(changes))
        self._render_specs(specs)

    def _matches(self, name: str) -> bool:
        return self._filter in name.lower()

    def _render_changes(self, ordered: list[Change]) -> None:
        table: DataTable = self.query_one("#changes", DataTable)
        # Remember the highlighted change so a live refresh doesn't yank the
        # cursor back to the top while the user is reading the list.
        previous = self._highlighted_change_name()
        table.clear()

        total = len(ordered)
        # Filtering narrows the already-grouped list, so stage ordering and
        # progress survive it untouched.
        ordered = [change for change in ordered if self._matches(change.name)]

        if not ordered:
            if self._filter and total:
                self._show_changes_empty(
                    f"No change matches [b]{self._filter}[/].\n"
                    "[$text-muted]Press escape to clear the filter.[/]"
                )
            else:
                self._show_changes_empty(
                    "No changes yet.\n[$text-muted]Press n to create one.[/]"
                )
            return
        self._show_changes_empty(None)

        for change in ordered:
            style = stage_style(change.stage)
            # Tasks and Modified are deliberately unstyled: column position
            # carries the hierarchy, and muting them costs contrast on the
            # row-cursor background without buying much.
            cells = [
                Content.from_markup(f"[${style.token}]{style.glyph} {change.stage}[/]"),
                change.name,
                progress_bar(change),
                change.progress_label,
                format_modified(change.last_modified),
            ]
            if self._compact:
                cells = cells[: len(self.COMPACT_COLUMNS)]
            table.add_row(*cells, key=change.name)

        if previous is not None:
            try:
                table.move_cursor(row=table.get_row_index(previous))
                return
            except Exception:
                pass
        table.move_cursor(row=0)

    def _render_specs(self, specs) -> None:
        specs_list: ListView = self.query_one("#specs", ListView)
        specs_list.clear()
        total = len(specs)
        specs = [spec for spec in specs if self._matches(spec.name)]
        if not specs:
            if self._filter and total:
                self._show_specs_empty(f"No spec matches [b]{self._filter}[/].")
            else:
                self._show_specs_empty("No specs yet.")
            return
        self._show_specs_empty(None)
        # Pad names to the longest so the counts line up in a column, matching
        # the changes table above rather than sitting ragged beneath it.
        name_width = max(len(spec.name) for spec in specs)
        for spec in specs:
            noun = "requirement" if spec.requirement_count == 1 else "requirements"
            specs_list.append(
                ListItem(
                    Label(
                        f"{spec.name:<{name_width}}  "
                        f"[$text-muted]{spec.requirement_count:>3} {noun}[/]"
                    ),
                    name=spec.name,
                )
            )

    def _render_title(self) -> None:
        # The title names the screen and nothing else — the root path and the
        # live indicator live in the StatusBar, where no message overwrites them.
        self.query_one("#title", Static).update("OpenSpec Dashboard")

    # -- selection -------------------------------------------------------

    def _highlighted_change_name(self) -> str | None:
        """The change under the table cursor, by row key rather than by index."""
        table: DataTable = self.query_one("#changes", DataTable)
        if table.row_count == 0:
            return None
        try:
            row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        except Exception:
            return None
        return row_key.value

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.row_key is not None and event.row_key.value:
            self.app.open_detail(event.row_key.value)  # type: ignore[attr-defined]

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.list_view.id == "specs" and event.item.name:
            self.app.open_spec(event.item.name)  # type: ignore[attr-defined]

    # -- actions ---------------------------------------------------------

    def action_kanban(self) -> None:
        self.app.open_kanban()  # type: ignore[attr-defined]

    def action_new(self) -> None:
        self.app.open_new_change()  # type: ignore[attr-defined]

    def action_refresh(self) -> None:
        self.reload()
        # Re-baseline the change cache so a stale mtime snapshot doesn't trigger
        # one redundant poll reload immediately after a forced refresh.
        self.client().reset_change_cache()

    def action_toggle_live(self) -> None:
        self.app.toggle_live_refresh()  # type: ignore[attr-defined]

    # -- filtering -------------------------------------------------------

    def action_show_filter(self) -> None:
        self.query_one("#filter", FilterBar).reveal()

    def action_clear_filter(self) -> None:
        self.query_one("#filter", FilterBar).dismiss_filter()
        self._filter = ""
        self._repaint()
        self.query_one("#changes", DataTable).focus()

    def on_input_changed(self, event) -> None:
        if event.input.id != FilterBar.INPUT_ID:
            return
        self._filter = event.value.strip().lower()
        self._repaint()

    def _repaint(self) -> None:
        """Re-render from data already loaded, applying the current filter."""
        self._render_changes(self._ordered(self._changes))
        self._render_specs(self._specs)

    def action_open_selected(self) -> None:
        # Enter opens whichever list has focus, so the specs list is reachable
        # by keyboard the same way the changes table is.
        specs: ListView = self.query_one("#specs", ListView)
        if specs.has_focus and specs.highlighted_child is not None:
            name = specs.highlighted_child.name
            if name:
                self.app.open_spec(name)  # type: ignore[attr-defined]
            return
        name = self._highlighted_change_name()
        if name:
            self.app.open_detail(name)  # type: ignore[attr-defined]
