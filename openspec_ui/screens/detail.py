"""Detail screen: renders a change's artifacts read-only, with $EDITOR edit."""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from rich.markdown import Markdown
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import Footer, Header, Static, TabbedContent, TabPane

from openspec_ui.client import OpenSpecError
from openspec_ui.screens.confirm import ConfirmScreen


# Order of the artifact tabs. "specs" may list several files in one pane.
ARTIFACT_ORDER = ["proposal", "design", "tasks", "specs"]


class ArtifactPane(TabPane):
    """A tab pane that renders one artifact (or a group of spec files) read-only.

    Single artifacts are rendered as rich markdown (headings, bold, lists,
    fenced code blocks in monospace). When multiple spec files share a pane,
    each is rendered under a header as plain monospace text — Static can't
    compose several Markdown documents cleanly in one view, and plain text
    preserves ASCII alignment just as well. Content is re-read from disk on
    every render (thin-client: nothing is cached).
    """

    def __init__(self, title: str, paths: list[Path], pane_id: str) -> None:
        super().__init__(title, id=pane_id)
        self._paths = list(paths)

    def compose(self):
        yield Static()

    def on_mount(self) -> None:
        self.render_content()

    def paths(self) -> list[Path]:
        return list(self._paths)

    def render_content(self) -> None:
        static: Static = self.query_one(Static)
        if not self._paths:
            static.update("[dim](no artifact)[/dim]")
            return
        if len(self._paths) == 1:
            p = self._paths[0]
            try:
                text = self.app.client.read_artifact(p)  # type: ignore[attr-defined]
            except OpenSpecError as exc:
                static.update(f"[red]Error reading {p.name}:[/red] {exc}")
                return
            static.update(Markdown(text))
            return
        # Multiple files: plain monospace under headers (ASCII preserved).
        parts: list[str] = []
        for p in self._paths:
            try:
                text = self.app.client.read_artifact(p)  # type: ignore[attr-defined]
            except OpenSpecError as exc:
                text = f"[red]Error reading {p.name}:[/red] {exc}"
            header = f"[b]{p.name}[/b]  [dim]{p}[/dim]"
            parts.append(f"{header}\n{'─' * 40}\n{text}")
        static.update("\n\n".join(parts))

    def reload_content(self) -> None:
        self.render_content()


class DetailScreen(Screen):
    BINDINGS = [
        Binding("e", "edit", "Edit", show=True),
        Binding("r", "refresh", "Refresh", show=True),
        Binding("d", "dashboard", "Dashboard", show=True),
        Binding("left", "prev_tab", "Prev tab", show=True),
        Binding("right", "next_tab", "Next tab", show=True),
        Binding("h", "prev_tab", show=False),
        Binding("l", "next_tab", show=False),
    ]

    def __init__(self, change_name: str) -> None:
        super().__init__()
        self.change_name = change_name
        self._pane_ids: list[str] = []

    def compose(self) -> None:
        yield Header(show_clock=False)
        yield Static("", id="title")
        yield TabbedContent(id="tabs")
        yield Footer()

    def on_mount(self) -> None:
        self.reload()

    def client(self):
        return self.app.client  # type: ignore[attr-defined]

    def reload(self) -> None:
        try:
            artifact_paths = self.client().artifact_paths(self.change_name)
            root = self.client().root()
        except OpenSpecError as exc:
            self.query_one("#title", Static).update(f"[red]Error:[/red] {exc}")
            return
        self._set_title(root)
        tabs: TabbedContent = self.query_one("#tabs", TabbedContent)
        tabs.clear_panes()
        self._pane_ids = []
        for art_id in ARTIFACT_ORDER:
            paths = artifact_paths.get(art_id, [])
            pane_id = f"pane-{art_id}"
            self._pane_ids.append(pane_id)
            tabs.add_pane(ArtifactPane(art_id.capitalize(), paths, pane_id=pane_id))
        # Default to the first tab.
        if self._pane_ids:
            tabs.active = self._pane_ids[0]

    def _set_title(self, root: Path | None = None) -> None:
        label = f"[b]Change:[/b] {self.change_name}"
        if root is not None:
            label += f"  [dim]{root}[/dim]"
        self.query_one("#title", Static).update(label)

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
            self._notify("Nothing to edit in this tab.", style="yellow")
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
            self._notify("Edit cancelled.", style="yellow")
            return
        if editor == "vi":
            self._notify("$EDITOR not set; using vi.", style="yellow")
        for path in pane.paths():
            self._run_editor(editor, path)
        # Re-read from disk and re-render the active pane (thin-client invariant).
        pane.reload_content()
        self._notify(f"Reloaded {len(pane.paths())} artifact(s).", style="green")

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

    def _notify(self, message: str, *, style: str = "white") -> None:
        self.app.bell()  # type: ignore[attr-defined]
        self.query_one("#title", Static).update(f"[{style}]{message}[/{style}]")
        self.set_timer(2.0, self._restore_title)

    def _restore_title(self) -> None:
        try:
            root = self.client().root()
        except Exception:
            root = None
        self._set_title(root)

    # -- other actions ---------------------------------------------------

    def action_refresh(self) -> None:
        self.reload()

    def action_dashboard(self) -> None:
        self.app.open_dashboard()  # type: ignore[attr-defined]
