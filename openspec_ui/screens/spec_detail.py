"""Spec detail screen: a spec's overview and its requirements, drilled down.

A spec with nine requirements and thirty scenarios is unreadable flat, so each
requirement is a `Collapsible` that reveals its scenarios on demand.
"""

from __future__ import annotations

from textual import work
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Collapsible, Footer, Header, Markdown, Static
from textual.worker import get_current_worker

from openspec_ui.client import OpenSpecError, SpecDetail
from openspec_ui.widgets import EmptyState, StatusBar


class SpecDetailScreen(Screen):
    BINDINGS = [
        Binding("d", "dashboard", "Dashboard", show=True),
        Binding("r", "refresh", "Refresh", show=True),
        Binding("escape", "dashboard", "Back", show=True),
    ]

    def __init__(self, spec_name: str) -> None:
        super().__init__()
        self.spec_name = spec_name

    def compose(self):
        yield Header(show_clock=False, icon="")
        yield Static("", id="title")
        yield VerticalScroll(id="spec-body")
        yield StatusBar()
        yield Footer()

    def on_mount(self) -> None:
        self._set_title()
        self.reload()

    def client(self):
        return self.app.client  # type: ignore[attr-defined]

    def _set_title(self) -> None:
        self.query_one("#title", Static).update(f"Spec: {self.spec_name}")

    # -- data ------------------------------------------------------------

    def reload(self) -> None:
        """Kick off a background read. Rendering happens on the UI thread."""
        self.query_one("#spec-body", VerticalScroll).loading = True
        self._load()

    @work(thread=True, exclusive=True, group="openspec-read")
    def _load(self) -> None:
        worker = get_current_worker()
        try:
            detail = self.client().show_spec(self.spec_name)
        except OpenSpecError as exc:
            if not worker.is_cancelled:
                self.app.call_from_thread(self._finish_error, str(exc))
            return
        if not worker.is_cancelled:
            self.app.call_from_thread(self._finish_load, detail)

    # -- rendering -------------------------------------------------------

    def _body(self) -> VerticalScroll:
        return self.query_one("#spec-body", VerticalScroll)

    def _finish_error(self, message: str) -> None:
        body = self._body()
        body.loading = False
        body.remove_children()
        # Toast so it is noticed, inline state so it stays readable.
        self.app.notify(message, title="Could not read spec", severity="error")
        body.mount(EmptyState(f"[$text-error]{message}[/]"))

    def _finish_load(self, detail: SpecDetail) -> None:
        body = self._body()
        body.loading = False
        body.remove_children()
        self._set_title()

        if detail.overview:
            body.mount(Markdown(detail.overview, classes="spec-overview"))

        if not detail.requirements:
            body.mount(
                EmptyState(
                    "This spec declares no requirements yet.\n"
                    "[$text-muted]Press e on its change to add some.[/]"
                )
            )
            return

        count = len(detail.requirements)
        noun = "requirement" if count == 1 else "requirements"
        body.mount(Static(f"{count} {noun}", classes="spec-count"))

        for index, requirement in enumerate(detail.requirements, start=1):
            if requirement.scenarios:
                content = Markdown("\n\n".join(requirement.scenarios))
            else:
                content = Static(
                    "[$text-muted]No scenarios.[/]", classes="requirement-empty"
                )
            # Content must be passed to the constructor: mounting onto a
            # Collapsible afterwards attaches to the Collapsible itself rather
            # than to its Contents, which renders the child unconditionally and
            # leaves expand/collapse doing nothing.
            #
            # The scenario count sits in the title so the shape of a requirement
            # is readable without expanding it.
            count = len(requirement.scenarios)
            noun = "scenario" if count == 1 else "scenarios"
            body.mount(
                Collapsible(
                    content,
                    # Count goes before the requirement text, not after it:
                    # requirement text is a long SHALL statement that gets
                    # truncated at the pane's width, which would take a
                    # trailing count with it.
                    title=f"{index}. ({count} {noun}) {requirement.text}",
                    classes="requirement",
                )
            )

    # -- actions ---------------------------------------------------------

    def action_refresh(self) -> None:
        self.reload()

    def action_dashboard(self) -> None:
        self.app.open_dashboard()  # type: ignore[attr-defined]
