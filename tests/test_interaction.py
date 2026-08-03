"""Cross-cutting interaction: workers, palette, filtering, help, notifications."""

from __future__ import annotations

import threading
import time

from textual.command import CommandPalette
from textual.containers import VerticalScroll
from textual.widgets import DataTable, HelpPanel, Input, OptionList, Static

from conftest import FailingClient, FakeClient, settle
from openspec_ui.screens.detail import DetailScreen
from openspec_ui.screens.kanban import ChangeCard, KanbanScreen
from openspec_ui.screens.new_change import NewChangeScreen
from openspec_ui.screens.spec_detail import SpecDetailScreen
from openspec_ui.widgets import EmptyState, FilterBar, StatusBar


# --------------------------------------------------------------------------
# workers
# --------------------------------------------------------------------------


class SlowClient(FakeClient):
    """Delays reads so the in-flight window is observable."""

    def __init__(self, delay: float = 0.4) -> None:
        super().__init__()
        self.delay = delay
        self.threads: list[str] = []

    def list_changes(self):
        self.threads.append(threading.current_thread().name)
        time.sleep(self.delay)
        return super().list_changes()


class TestNonBlockingReads:
    async def test_ui_answers_keys_while_a_read_is_in_flight(self, make_app):
        client = SlowClient(delay=0.5)
        app = make_app(client)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            assert app.screen.query_one("#body", VerticalScroll).loading

            started = time.monotonic()
            await pilot.press("p")
            elapsed = time.monotonic() - started

            assert elapsed < 0.3, f"input blocked for {elapsed:.2f}s"
            assert app.live_refresh is False
            await app.workers.wait_for_complete()

    async def test_reads_run_off_the_ui_thread(self, make_app):
        client = SlowClient(delay=0.1)
        app = make_app(client)
        async with app.run_test(size=(100, 30)) as pilot:
            await settle(app, pilot)
        assert client.threads
        assert "MainThread" not in client.threads

    async def test_loading_flag_clears_on_success(self, make_app):
        app = make_app(SlowClient(delay=0.1))
        async with app.run_test(size=(100, 30)) as pilot:
            await settle(app, pilot)
            assert not app.screen.query_one("#body", VerticalScroll).loading

    async def test_loading_flag_clears_on_failure(self, make_app):
        app = make_app(FailingClient())
        async with app.run_test(size=(100, 30)) as pilot:
            await settle(app, pilot)
            assert not app.screen.query_one("#body", VerticalScroll).loading

    async def test_superseded_reads_do_not_render(self, make_app):
        """Rapid refreshes collapse to the latest; no stale result lands."""
        app = make_app(SlowClient(delay=0.3))
        async with app.run_test(size=(100, 30)) as pilot:
            await settle(app, pilot)
            renders: list[int] = []
            screen = app.screen
            original = screen._finish_load

            def counting(changes, specs):
                renders.append(len(changes))
                return original(changes, specs)

            screen._finish_load = counting
            for _ in range(5):
                await pilot.press("r")
            await app.workers.wait_for_complete()
            await pilot.pause()

            assert len(renders) <= 1, f"{len(renders)} renders for 5 refreshes"


# --------------------------------------------------------------------------
# notifications and status bar
# --------------------------------------------------------------------------


class TestNotifications:
    async def test_live_toggle_updates_every_mounted_status_bar(self, app):
        def live_text() -> str:
            return str(
                app.screen.query_one(StatusBar)
                .query_one("#status-live", Static)
                .content
            )

        async with app.run_test(size=(100, 30)) as pilot:
            await settle(app, pilot)
            assert "live" in live_text()
            await pilot.press("p")
            await pilot.pause()
            assert "paused" in live_text()

            await pilot.press("k")
            await settle(app, pilot)
            assert "paused" in live_text()

    async def test_status_bar_shows_the_resolved_root(self, app):
        async with app.run_test(size=(100, 30)) as pilot:
            await settle(app, pilot)
            root_text = str(
                app.screen.query_one(StatusBar)
                .query_one("#status-root", Static)
                .content
            )
            assert str(app.root) in root_text


# --------------------------------------------------------------------------
# command palette
# --------------------------------------------------------------------------


def palette_options(app) -> list[str]:
    option_list = app.screen.query_one(OptionList)
    return [
        str(option_list.get_option_at_index(i).prompt)
        for i in range(option_list.option_count)
    ]


class TestCommandPalette:
    async def test_opens_and_lists_commands_with_nothing_typed(self, app):
        async with app.run_test(size=(100, 34)) as pilot:
            await settle(app, pilot)
            await pilot.press("ctrl+p")
            await settle(app, pilot)
            assert isinstance(app.screen, CommandPalette)
            listed = " | ".join(palette_options(app)).lower()
            for expected in ("dashboard", "kanban", "new change", "theme"):
                assert expected in listed

    async def test_lists_no_duplicate_commands(self, app):
        """Textual already provides Quit; two would read as a bug."""
        async with app.run_test(size=(100, 34)) as pilot:
            await settle(app, pilot)
            await pilot.press("ctrl+p")
            await settle(app, pilot)
            names = [opt.split("\n")[0] for opt in palette_options(app)]
            assert len(names) == len(set(names)), names

    async def test_typing_narrows_the_list(self, app):
        async with app.run_test(size=(100, 34)) as pilot:
            await settle(app, pilot)
            await pilot.press("ctrl+p")
            await settle(app, pilot)
            before = len(palette_options(app))
            for char in "kanb":
                await pilot.press(char)
            await settle(app, pilot)
            after = palette_options(app)
            assert 0 < len(after) < before
            assert any("kanban" in option.lower() for option in after)

    async def test_jumps_to_a_change_by_name(self, app):
        async with app.run_test(size=(100, 34)) as pilot:
            await settle(app, pilot)
            await pilot.press("ctrl+p")
            await settle(app, pilot)
            for char in "rebuild":
                await pilot.press(char)
            await settle(app, pilot)
            await pilot.press("enter")
            await settle(app, pilot)
            assert isinstance(app.screen, DetailScreen)
            assert app.screen.change_name == "rebuild-core"

    async def test_jumps_to_a_spec_by_name(self, app):
        async with app.run_test(size=(100, 34)) as pilot:
            await settle(app, pilot)
            await pilot.press("ctrl+p")
            await settle(app, pilot)
            for char in "core-eng":
                await pilot.press(char)
            await settle(app, pilot)
            await pilot.press("enter")
            await settle(app, pilot)
            assert isinstance(app.screen, SpecDetailScreen)
            assert app.screen.spec_name == "core-engine"

    async def test_theme_changes_in_session(self, app):
        async with app.run_test(size=(100, 34)) as pilot:
            await settle(app, pilot)
            app.theme = "nord"
            await pilot.pause()
            assert app.theme == "nord"


# --------------------------------------------------------------------------
# filtering
# --------------------------------------------------------------------------


async def type_filter(pilot, text: str) -> None:
    await pilot.press("slash")
    await pilot.pause()
    for char in text:
        await pilot.press(char)
    for _ in range(3):
        await pilot.pause()


class TestFiltering:
    async def test_slash_reveals_the_bar_and_narrows_the_listing(self, app):
        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            bar = app.screen.query_one("#filter", FilterBar)
            assert not bar.display

            table = app.screen.query_one("#changes", DataTable)
            before = table.row_count
            await type_filter(pilot, "rebuild")

            assert bar.display
            assert 0 < table.row_count < before

    async def test_filtered_rows_keep_stage_and_progress(self, app):
        from conftest import screen_lines

        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            await type_filter(pilot, "rebuild")
            row = [ln for ln in screen_lines(app) if "rebuild-core" in ln]
            assert row and "In Progress" in row[0] and "3/8" in row[0]

    async def test_escape_clears_and_restores(self, app):
        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            table = app.screen.query_one("#changes", DataTable)
            before = table.row_count
            await type_filter(pilot, "rebuild")
            await pilot.press("escape")
            await settle(app, pilot)
            assert not app.screen.query_one("#filter", FilterBar).display
            assert table.row_count == before

    async def test_no_match_renders_an_empty_state(self, app):
        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            await type_filter(pilot, "zzzznope")
            empty = app.screen.query_one("#changes_empty", EmptyState)
            assert empty.display and "matches" in str(empty.content)

    async def test_filter_survives_a_reload(self, app):
        """Live refresh must not resurrect filtered-out rows."""
        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            table = app.screen.query_one("#changes", DataTable)
            await type_filter(pilot, "rebuild")
            narrowed = table.row_count
            app.screen.reload()
            await settle(app, pilot)
            assert table.row_count == narrowed

    async def test_relaunch_opens_unfiltered(self, make_app):
        app = make_app()
        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            await type_filter(pilot, "rebuild")

        fresh = make_app()
        async with fresh.run_test(size=(110, 34)) as pilot:
            await settle(fresh, pilot)
            bar = fresh.screen.query_one("#filter", FilterBar)
            assert not bar.display and not bar.value

    async def test_kanban_filters_its_cards(self, app):
        async with app.run_test(size=(110, 30)) as pilot:
            await settle(app, pilot)
            await pilot.press("k")
            await settle(app, pilot)
            screen = app.screen
            assert isinstance(screen, KanbanScreen)

            def card_count() -> int:
                return sum(
                    len(list(column.query(ChangeCard)))
                    for column in screen._columns.values()
                )

            before = card_count()
            await type_filter(pilot, "rebuild")
            assert 0 < card_count() < before

            await pilot.press("escape")
            await settle(app, pilot)
            assert card_count() == before


# --------------------------------------------------------------------------
# help panel
# --------------------------------------------------------------------------


class TestHelpPanel:
    async def test_question_mark_opens_help_with_screen_bindings(self, app):
        from conftest import screen_text

        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            await pilot.press("question_mark")
            await settle(app, pilot)
            assert list(app.screen.query(HelpPanel))
            text = screen_text(app)
            assert "Kanban" in text and "Filter" in text

    async def test_help_reflects_the_current_screen(self, app):
        from conftest import screen_text

        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            await pilot.press("k")
            await settle(app, pilot)
            await pilot.press("question_mark")
            await settle(app, pilot)
            assert "Dashboard" in screen_text(app)

    async def test_question_mark_types_into_a_focused_filter(self, app):
        """`?` is printable, so a focused Input must win."""
        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            await pilot.press("slash")
            await pilot.pause()
            await pilot.press("question_mark")
            for _ in range(3):
                await pilot.pause()
            assert not list(app.screen.query(HelpPanel))
            assert app.screen.query_one("#filter", FilterBar).value == "?"

    async def test_question_mark_types_into_the_new_change_input(self, app):
        async with app.run_test(size=(110, 34)) as pilot:
            await settle(app, pilot)
            await pilot.press("n")
            await settle(app, pilot)
            assert isinstance(app.screen, NewChangeScreen)
            await pilot.press("question_mark")
            for _ in range(3):
                await pilot.pause()
            assert not list(app.screen.query(HelpPanel))
            assert app.screen.query_one("#name", Input).value == "?"
