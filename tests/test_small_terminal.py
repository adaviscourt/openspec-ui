"""Every screen must stay usable in an 80x24 terminal.

80x24 is the floor a terminal app is expected to survive. These tests walk each
screen at that size and assert nothing overflows the width, nothing is pushed
off the bottom, and each screen still renders content between its chrome.
"""

from __future__ import annotations

import pytest
from textual.widgets import HelpPanel, TabbedContent

from conftest import FakeClient, screen_lines, settle

SIZE = (80, 24)


@pytest.fixture
def small_app(make_app, tmp_path):
    proposal = tmp_path / "proposal.md"
    proposal.write_text("# Proposal\n\nSome prose that wraps a little.\n")
    tasks = tmp_path / "tasks.md"
    tasks.write_text("## 1. Section\n- [x] 1.1 done\n- [ ] 1.2 pending\n")
    return make_app(
        FakeClient(artifacts={"proposal": [proposal], "tasks": [tasks]})
    )


def assert_fits(app, label: str) -> None:
    lines = screen_lines(app)
    too_wide = [(i, len(line)) for i, line in enumerate(lines) if len(line) > SIZE[0]]
    assert not too_wide, f"{label}: lines exceed {SIZE[0]} cells: {too_wide[:3]}"
    assert len(lines) <= SIZE[1], f"{label}: {len(lines)} rows in a {SIZE[1]}-row view"
    body = [line for line in lines[2:-2] if line.strip()]
    assert body, f"{label}: nothing rendered between header and footer"


async def test_dashboard_fits(small_app):
    async with small_app.run_test(size=SIZE) as pilot:
        await settle(small_app, pilot)
        assert_fits(small_app, "dashboard")


async def test_dashboard_with_filter_fits(small_app):
    async with small_app.run_test(size=SIZE) as pilot:
        await settle(small_app, pilot)
        await pilot.press("slash")
        await pilot.pause()
        for char in "reb":
            await pilot.press(char)
        await settle(small_app, pilot)
        assert_fits(small_app, "dashboard+filter")


async def test_kanban_fits(small_app):
    async with small_app.run_test(size=SIZE) as pilot:
        await settle(small_app, pilot)
        await pilot.press("k")
        await settle(small_app, pilot)
        assert_fits(small_app, "kanban")


async def test_change_detail_fits(small_app):
    async with small_app.run_test(size=SIZE) as pilot:
        await settle(small_app, pilot)
        small_app.open_detail("rebuild-core")
        await settle(small_app, pilot)
        assert_fits(small_app, "change detail")


async def test_tasks_pane_fits(small_app):
    async with small_app.run_test(size=SIZE) as pilot:
        await settle(small_app, pilot)
        small_app.open_detail("rebuild-core")
        await settle(small_app, pilot)
        small_app.screen.query_one("#tabs", TabbedContent).active = "pane-tasks"
        await settle(small_app, pilot)
        assert_fits(small_app, "tasks pane")


async def test_spec_detail_fits(small_app):
    async with small_app.run_test(size=SIZE) as pilot:
        await settle(small_app, pilot)
        small_app.open_spec("core-engine")
        await settle(small_app, pilot)
        assert_fits(small_app, "spec detail")


async def test_new_change_modal_fits(small_app):
    async with small_app.run_test(size=SIZE) as pilot:
        await settle(small_app, pilot)
        await pilot.press("n")
        await settle(small_app, pilot)
        assert_fits(small_app, "new-change modal")


async def test_help_panel_fits(small_app):
    async with small_app.run_test(size=SIZE) as pilot:
        await settle(small_app, pilot)
        await pilot.press("question_mark")
        await settle(small_app, pilot)
        assert list(small_app.screen.query(HelpPanel))
        assert_fits(small_app, "help panel")
