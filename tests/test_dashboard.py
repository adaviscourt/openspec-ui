"""Dashboard: aligned table, row-key selection, stat row, size guards."""

from __future__ import annotations

from textual.containers import Horizontal
from textual.widgets import DataTable, ListView, Static

from conftest import FailingClient, FakeClient, screen_lines, settle
from openspec_ui.client import Change
from openspec_ui.screens.dashboard import (
    NARROW_WIDTH,
    STAT_ROW_MIN_HEIGHT,
    format_modified,
)
from openspec_ui.screens.detail import DetailScreen
from openspec_ui.screens.kanban import KanbanScreen
from openspec_ui.screens.new_change import NewChangeScreen
from openspec_ui.screens.spec_detail import SpecDetailScreen
from openspec_ui.widgets import EmptyState, Stat, StatusBar


async def test_changes_are_listed_in_pipeline_order(app):
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        table = app.screen.query_one("#changes", DataTable)
        names = [str(table.get_cell_at((row, 1))) for row in range(table.row_count)]
        assert names == ["add-widgets", "rebuild-core", "ship-release"]


async def test_columns_align_across_rows_of_differing_name_length(app):
    """The reason the table replaced a ListView of formatted strings."""
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        # A fully complete bar is all █ and a task-less one is all ─, so match
        # on any of the three glyphs and compare where each bar starts.
        bars = [
            line
            for line in screen_lines(app)
            if any(glyph in line for glyph in ("█", "░", "───"))
        ]
        assert len(bars) == 3, bars
        starts = {min(line.index(g) for g in "█░─" if g in line) for line in bars}
        assert len(starts) == 1, f"progress column not aligned: {starts}"


async def test_enter_opens_the_change_under_the_cursor(app):
    """Selection travels by row key, not by list index."""
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        table = app.screen.query_one("#changes", DataTable)
        table.move_cursor(row=table.row_count - 1)
        await pilot.pause()
        await pilot.press("enter")
        await settle(app, pilot)
        assert isinstance(app.screen, DetailScreen)
        assert app.screen.change_name == "ship-release"


async def test_enter_on_the_specs_list_opens_a_spec(app):
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        specs = app.screen.query_one("#specs", ListView)
        specs.focus()
        specs.index = 0
        await pilot.pause()
        await pilot.press("enter")
        await settle(app, pilot)
        assert isinstance(app.screen, SpecDetailScreen)
        assert app.screen.spec_name == "core-engine"


async def test_stat_row_counts_each_stage(app):
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        values = {
            name: app.screen.query_one(f"#stat-{name}", Stat)
            .query_one("Digits")
            .value
            for name in ("specs", "draft", "active", "completed", "archived")
        }
        assert values == {
            "specs": "2",
            "draft": "1",
            "active": "1",
            "completed": "1",
            "archived": "0",
        }


async def test_navigation_bindings_keep_their_meanings(app):
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)

        await pilot.press("k")
        await settle(app, pilot)
        assert isinstance(app.screen, KanbanScreen)
        await pilot.press("d")
        await settle(app, pilot)

        was_live = app.live_refresh
        await pilot.press("p")
        await pilot.pause()
        assert app.live_refresh is not was_live
        await pilot.press("p")

        await pilot.press("n")
        await settle(app, pilot)
        assert isinstance(app.screen, NewChangeScreen)
        await pilot.press("escape")
        await settle(app, pilot)

        await pilot.press("r")
        await settle(app, pilot)
        assert app.screen.query_one("#changes", DataTable).row_count == 3


class TestSizeGuards:
    async def test_stat_row_hides_on_a_short_terminal(self, make_app):
        app = make_app()
        async with app.run_test(size=(100, STAT_ROW_MIN_HEIGHT - 4)) as pilot:
            await settle(app, pilot)
            assert not app.screen.query_one("#stats", Horizontal).display

    async def test_stat_row_shows_when_there_is_room(self, make_app):
        app = make_app()
        async with app.run_test(size=(100, STAT_ROW_MIN_HEIGHT + 10)) as pilot:
            await settle(app, pilot)
            assert app.screen.query_one("#stats", Horizontal).display

    async def test_narrow_terminal_drops_the_modified_column(self, make_app):
        app = make_app()
        async with app.run_test(size=(NARROW_WIDTH - 10, 30)) as pilot:
            await settle(app, pilot)
            assert app.screen._compact
            headers = [
                str(column.label)
                for column in app.screen.query_one("#changes", DataTable).columns.values()
            ]
            assert "Modified" not in headers

    async def test_nothing_overflows_eighty_columns(self, make_app):
        app = make_app()
        async with app.run_test(size=(80, 24)) as pilot:
            await settle(app, pilot)
            too_wide = [line for line in screen_lines(app) if len(line) > 80]
            assert not too_wide, too_wide


class TestEmptyAndErrorStates:
    async def test_empty_root_renders_actionable_placeholders(self, make_app):
        app = make_app(FakeClient(changes=[], specs=[]))
        async with app.run_test(size=(100, 34)) as pilot:
            await settle(app, pilot)
            visible = [e for e in app.screen.query(EmptyState) if e.display]
            messages = [str(e.content) for e in visible]
            assert len(visible) == 2, messages
            assert any("create one" in m for m in messages)

    async def test_failed_read_reports_twice_and_keeps_the_title(self, make_app):
        """A toast so it is noticed, an inline state so it stays readable."""
        app = make_app(FailingClient())
        async with app.run_test(size=(100, 30)) as pilot:
            await settle(app, pilot)
            assert list(app._notifications)
            title = str(app.screen.query_one("#title", Static).content)
            assert title == "OpenSpec Dashboard"
            inline = app.screen.query_one("#changes_empty", EmptyState)
            assert inline.display and "openspec" in str(inline.content)

    async def test_failed_read_leaves_the_status_bar_intact(self, make_app):
        app = make_app(FailingClient())
        async with app.run_test(size=(100, 30)) as pilot:
            await settle(app, pilot)
            bar = app.screen.query_one(StatusBar)
            live = str(bar.query_one("#status-live", Static).content)
            assert "live" in live or "paused" in live


class TestFormatModified:
    def test_absent(self):
        assert format_modified(None) == "—"

    def test_unparseable_falls_back_to_the_date_prefix(self):
        assert format_modified("not-a-timestamp") == "not-a-time"

    def test_recent(self):
        from datetime import datetime, timedelta, timezone

        stamp = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
        assert format_modified(stamp) == "3h"


async def test_cursor_stays_put_across_a_reload(make_app):
    """A live refresh must not yank the cursor back to the top."""
    client = FakeClient()
    app = make_app(client)
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        table = app.screen.query_one("#changes", DataTable)
        table.move_cursor(row=2)
        await pilot.pause()
        before = app.screen._highlighted_change_name()

        client.changes = [*client.changes, Change("late-arrival", 0, 3, None, None)]
        app.screen.reload()
        await settle(app, pilot)

        assert app.screen._highlighted_change_name() == before
