"""Command palette providers.

Registered in `OpenSpecUIApp.COMMANDS`, these feed Textual's built-in palette
(`ctrl+p`), which brings fuzzy matching and the system commands — including the
theme switcher — for free. The app ships no palette screen of its own.
"""

from __future__ import annotations

import asyncio
from functools import partial
from typing import Callable, NamedTuple

from textual.command import DiscoveryHit, Hit, Hits, Provider

__all__ = ["NavigationCommands", "OpenSpecItems"]


class _Command(NamedTuple):
    name: str
    help: str
    run: Callable[[], None]


class NavigationCommands(Provider):
    """The app's global actions."""

    def _commands(self) -> list[_Command]:
        app = self.app
        return [
            _Command("Open dashboard", "Changes and specs for this root", app.open_dashboard),
            _Command("Open kanban", "Changes arranged by pipeline stage", app.open_kanban),
            _Command("Refresh current view", "Re-read the current view from disk", app.refresh_active),
            _Command("New change", "Create a change via the openspec CLI", app.open_new_change),
            # No Quit entry: Textual's system commands already provide one, and
            # two identically-named commands in the palette read as a bug.
        ]

    async def discover(self) -> Hits:
        # What the palette lists before anything is typed.
        for command in self._commands():
            yield DiscoveryHit(command.name, command.run, help=command.help)

    async def search(self, query: str) -> Hits:
        matcher = self.matcher(query)
        for command in self._commands():
            score = matcher.match(command.name)
            if score > 0:
                yield Hit(
                    score,
                    matcher.highlight(command.name),
                    command.run,
                    help=command.help,
                )


class OpenSpecItems(Provider):
    """Jump straight to a change or a spec by name."""

    def __init__(self, screen, match_style=None) -> None:
        super().__init__(screen, match_style)
        self._items: list[_Command] = []

    async def startup(self) -> None:
        # Read once when the palette opens rather than per keystroke, and off
        # the event loop — the client shells out to the openspec CLI.
        self._items = await asyncio.to_thread(self._fetch)

    def _fetch(self) -> list[_Command]:
        app = self.app
        items: list[_Command] = []
        # A palette that cannot list changes is still useful for specs (and
        # vice versa), so each read fails independently and silently — the
        # screens already report read failures loudly.
        try:
            for change in app.client.list_changes():
                items.append(
                    _Command(
                        f"Open change: {change.name}",
                        change.progress_label,
                        partial(app.open_detail, change.name),
                    )
                )
        except Exception:
            pass
        try:
            for spec in app.client.list_specs():
                noun = "requirement" if spec.requirement_count == 1 else "requirements"
                items.append(
                    _Command(
                        f"Open spec: {spec.name}",
                        f"{spec.requirement_count} {noun}",
                        partial(app.open_spec, spec.name),
                    )
                )
        except Exception:
            pass
        return items

    async def discover(self) -> Hits:
        for item in self._items:
            yield DiscoveryHit(item.name, item.run, help=item.help)

    async def search(self, query: str) -> Hits:
        matcher = self.matcher(query)
        for item in self._items:
            score = matcher.match(item.name)
            if score > 0:
                yield Hit(score, matcher.highlight(item.name), item.run, help=item.help)
