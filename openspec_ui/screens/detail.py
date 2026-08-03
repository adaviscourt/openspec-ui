"""Detail screen: renders a change's artifacts read-only, with $EDITOR edit."""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from textual import work
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.content import Content
from textual.screen import Screen
from textual.widgets import (
    Collapsible,
    Footer,
    Header,
    MarkdownViewer,
    Static,
    TabbedContent,
    TabPane,
)
from textual.worker import get_current_worker

from openspec_ui.client import OpenSpecError, parse_tasks
from openspec_ui.screens.confirm import ConfirmScreen
from openspec_ui.widgets import EmptyState, StatusBar

#: Below this width the table of contents costs more room than the document it
#: indexes, so it is hidden regardless of the user's toggle.
TOC_MIN_WIDTH = 100


# Order of the artifact tabs. "specs" may list several files in one pane.
ARTIFACT_ORDER = ["proposal", "design", "tasks", "specs"]


class ArtifactPane(TabPane):
    """A tab pane that renders one artifact (or a group of spec files) read-only.

    Each file gets its own `MarkdownViewer`: scroll-aware, syntax-highlighted
    fences, and a navigable table of contents. When an artifact group resolves
    to several files, they become nested tabs rather than one concatenated
    document. Content is re-read from disk on every render (thin-client:
    nothing is cached).
    """

    def __init__(self, title: str, paths: list[Path], pane_id: str) -> None:
        super().__init__(title, id=pane_id)
        self._paths = list(paths)

    def paths(self) -> list[Path]:
        return list(self._paths)

    def _toc_wanted(self) -> bool:
        # During the first compose the pane may not be attached to a screen
        # yet; the screen re-applies the real value once the tabs are built.
        try:
            return bool(getattr(self.screen, "toc_visible", False))
        except Exception:
            return False

    def _viewer(self, path: Path) -> MarkdownViewer:
        try:
            text = self.app.client.read_artifact(path)  # type: ignore[attr-defined]
        except OpenSpecError as exc:
            # Render the failure as markdown so the pane still behaves like a
            # document rather than switching widget type on the error path.
            text = f"# Could not read {path.name}\n\n```\n{exc}\n```"
        return MarkdownViewer(
            text,
            show_table_of_contents=self._toc_wanted(),
            classes="artifact-viewer",
        )

    def compose(self):
        if not self._paths:
            yield EmptyState("[$foreground-muted]No such artifact.[/]")
            return
        if len(self._paths) == 1:
            yield self._viewer(self._paths[0])
            return
        # Nested tabs are built inside compose rather than by mounting a
        # TabbedContent and adding panes: its positional arguments are tab
        # titles, not panes, and add_pane needs children that only exist once
        # mounting has completed.
        with TabbedContent(classes="artifact-files"):
            for index, path in enumerate(self._paths):
                with TabPane(path.name, id=f"{self.id}-file-{index}"):
                    yield self._viewer(path)

    def reload_content(self) -> None:
        """Re-read every file from disk and rebuild the pane."""
        self.refresh(recompose=True)


class TasksPane(ArtifactPane):
    """The Tasks artifact rendered as its parsed checklist.

    Read-only by design: the thin-client invariant means task edits go through
    the openspec CLI or $EDITOR, never through this pane.
    """

    def compose(self):
        if not self._paths:
            yield EmptyState(
                "No tasks defined for this change.\n"
                "[$foreground-muted]Press e to add some.[/]"
            )
            return

        path = self._paths[0]
        try:
            text = self.app.client.read_artifact(path)  # type: ignore[attr-defined]
        except OpenSpecError as exc:
            yield EmptyState(f"[$text-error]Could not read {path.name}: {exc}[/]")
            return

        sections = parse_tasks(text)
        if not sections:
            # Nothing checkbox-shaped in there — show the file as written
            # rather than an empty checklist that implies there are no tasks.
            yield self._viewer(path)
            return

        done = sum(section.completed for section in sections)
        total = sum(section.total for section in sections)
        percent = round(done / total * 100) if total else 0
        with VerticalScroll(classes="tasks-body"):
            yield Static(
                f"{done}/{total} tasks complete ({percent}%)",
                classes="tasks-summary",
            )
            for section in sections:
                complete = section.completed == section.total
                title = f"{section.title or 'Tasks'}  ({section.label})"
                # Finished sections start collapsed so the eye lands on the
                # work that is left.
                with Collapsible(title=title, collapsed=complete, classes="task-section"):
                    for task in section.tasks:
                        # $text is a Content template variable, so the task
                        # text is substituted rather than parsed as markup —
                        # brackets in a task description stay literal.
                        yield Static(
                            Content.from_markup(
                                "[$text-success]✓[/] [$foreground-muted]$text[/]"
                                if task.done
                                else "[$text-accent]○[/] $text",
                                text=task.text,
                            ),
                            classes="task-item",
                        )


class DetailScreen(Screen):
    BINDINGS = [
        Binding("e", "edit", "Edit", show=True),
        Binding("r", "refresh", "Refresh", show=True),
        Binding("d", "dashboard", "Dashboard", show=True),
        Binding("left", "prev_tab", "Prev tab", show=True),
        Binding("right", "next_tab", "Next tab", show=True),
        Binding("h", "prev_tab", show=False),
        Binding("l", "next_tab", show=False),
        Binding("t", "toggle_toc", "Contents", show=True),
    ]

    def __init__(self, change_name: str) -> None:
        super().__init__()
        self.change_name = change_name
        self._pane_ids: list[str] = []
        # User preference for the table of contents; the width guard below can
        # still override it. Session-only, like every other bit of UI state.
        self._toc_wanted = True

    @property
    def toc_visible(self) -> bool:
        """Whether panes should show a table of contents right now."""
        return self._toc_wanted and self.size.width >= TOC_MIN_WIDTH

    def on_resize(self) -> None:
        self._apply_toc()

    def _apply_toc(self) -> None:
        visible = self.toc_visible
        for viewer in self.query(MarkdownViewer):
            viewer.show_table_of_contents = visible

    def action_toggle_toc(self) -> None:
        if self.size.width < TOC_MIN_WIDTH:
            self.app.notify(
                "Not enough width for the table of contents.", severity="warning"
            )
            return
        self._toc_wanted = not self._toc_wanted
        self._apply_toc()

    def compose(self) -> None:
        yield Header(show_clock=False, icon="")
        yield Static("", id="title")
        yield TabbedContent(id="tabs")
        yield StatusBar()
        yield Footer()

    def on_mount(self) -> None:
        self.reload()

    def client(self):
        return self.app.client  # type: ignore[attr-defined]

    def reload(self) -> None:
        """Kick off a background read. Rendering happens on the UI thread."""
        self.query_one("#tabs", TabbedContent).loading = True
        self._load()

    @work(thread=True, exclusive=True, group="openspec-read")
    def _load(self) -> None:
        # `artifact_paths` shells out to `openspec status`; keep it off the UI
        # thread so opening a change never freezes input.
        worker = get_current_worker()
        try:
            artifact_paths = self.client().artifact_paths(self.change_name)
        except OpenSpecError as exc:
            if not worker.is_cancelled:
                self.app.call_from_thread(self._finish_error, str(exc))
            return
        if not worker.is_cancelled:
            self.app.call_from_thread(self._finish_load, artifact_paths)

    def _finish_error(self, message: str) -> None:
        self.query_one("#tabs", TabbedContent).loading = False
        self.app.notify(message, title="Could not read change", severity="error")
        self._set_title()

    def _finish_load(self, artifact_paths: dict[str, list[Path]]) -> None:
        self.query_one("#tabs", TabbedContent).loading = False
        self._set_title()
        tabs: TabbedContent = self.query_one("#tabs", TabbedContent)
        tabs.clear_panes()
        self._pane_ids = []
        for art_id in ARTIFACT_ORDER:
            paths = artifact_paths.get(art_id, [])
            pane_id = f"pane-{art_id}"
            self._pane_ids.append(pane_id)
            # Tasks get the checklist rendering; everything else is markdown.
            pane_type = TasksPane if art_id == "tasks" else ArtifactPane
            tabs.add_pane(pane_type(art_id.capitalize(), paths, pane_id=pane_id))
        # Default to the first tab.
        if self._pane_ids:
            tabs.active = self._pane_ids[0]
        self._apply_toc()

    def _set_title(self) -> None:
        # Names the change only; the root path lives in the StatusBar.
        self.query_one("#title", Static).update(f"Change: {self.change_name}")

    # -- tab navigation -------------------------------------------------

    def action_prev_tab(self) -> None:
        self._shift_tab(-1)

    def action_next_tab(self) -> None:
        self._shift_tab(+1)

    def _shift_tab(self, delta: int) -> None:
        if not self._pane_ids:
            return
        tabs: TabbedContent = self.query_one("#tabs", TabbedContent)
        cur = tabs.active
        if cur not in self._pane_ids:
            tabs.active = self._pane_ids[0]
            return
        i = self._pane_ids.index(cur)
        tabs.active = self._pane_ids[(i + delta) % len(self._pane_ids)]

    # -- edit via $EDITOR ------------------------------------------------

    def _current_pane(self) -> ArtifactPane | None:
        tabs: TabbedContent = self.query_one("#tabs", TabbedContent)
        active_id = tabs.active
        if not active_id:
            return None
        pane = tabs.get_pane(active_id)
        return pane if isinstance(pane, ArtifactPane) else None

    def action_edit(self) -> None:
        pane = self._current_pane()
        if pane is None or not pane.paths():
            self.app.notify("Nothing to edit in this tab.", severity="warning")
            return
        editor = self.client().editor_command()
        # Warn the user before the terminal jumps into the editor.
        self.app.push_screen(  # type: ignore[attr-defined]
            ConfirmScreen(
                title="Edit artifact",
                message=(
                    f"This will open {len(pane.paths())} artifact(s) in "
                    f"{editor}. The TUI will suspend while you edit. Proceed?"
                ),
            ),
            lambda confirmed: self._after_edit_confirm(confirmed, pane, editor),
        )

    def _after_edit_confirm(self, confirmed: bool, pane: "ArtifactPane", editor: str) -> None:
        if not confirmed:
            self.app.notify("Edit cancelled.", severity="warning")
            return
        if editor == "vi":
            self.app.notify("$EDITOR not set; using vi.", severity="warning")
        for path in pane.paths():
            self._run_editor(editor, path)
        # Re-read from disk and re-render the active pane (thin-client invariant).
        pane.reload_content()
        self.app.notify(
            f"Reloaded {len(pane.paths())} artifact(s).", severity="information"
        )

    def _run_editor(self, editor: str, path: Path) -> None:
        # Flag the suspended session so the live-refresh poller skips ticks for
        # the full editor run (the kanban/dashboard screens are buried under the
        # detail screen anyway, but this is the explicit race-safety guard).
        self.app._in_editor = True  # type: ignore[attr-defined]
        try:
            # Suspend the TUI and run the editor in this terminal.
            cmd = f"{editor} {shlex.quote(str(path))}"
            with self.app.suspend():  # type: ignore[attr-defined]
                subprocess.call(cmd, shell=True)
        finally:
            self.app._in_editor = False  # type: ignore[attr-defined]

    # -- other actions ---------------------------------------------------

    def action_refresh(self) -> None:
        self.reload()

    def action_dashboard(self) -> None:
        self.app.open_dashboard()  # type: ignore[attr-defined]
