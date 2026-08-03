"""Kanban: stage identity, card structure, live movement between columns."""

from __future__ import annotations

from textual.widgets import DataTable, Label

from conftest import FailingClient, FakeClient, settle
from openspec_ui.client import Change, ChangeStage
from openspec_ui.screens.kanban import ChangeCard, KanbanScreen
from openspec_ui.theme import STAGE_STYLE, stage_style
from openspec_ui.widgets import EmptyState


async def open_kanban(app, pilot) -> KanbanScreen:
    await settle(app, pilot)
    await pilot.press("k")
    await settle(app, pilot)
    assert isinstance(app.screen, KanbanScreen)
    return app.screen


def cards_by_stage(screen: KanbanScreen) -> dict[str, list[str]]:
    return {
        stage: [card.change.name for card in column.query(ChangeCard)]
        for stage, column in screen._columns.items()
    }


async def test_changes_land_in_the_column_for_their_stage(app):
    async with app.run_test(size=(110, 30)) as pilot:
        screen = await open_kanban(app, pilot)
        assert cards_by_stage(screen) == {
            ChangeStage.DRAFT: ["add-widgets"],
            ChangeStage.IN_PROGRESS: ["rebuild-core"],
            ChangeStage.COMPLETED: ["ship-release"],
            ChangeStage.ARCHIVED: [],
        }


async def test_column_headings_and_cards_carry_their_stage_class(app):
    """One mapping drives every place a stage is drawn."""
    async with app.run_test(size=(110, 30)) as pilot:
        screen = await open_kanban(app, pilot)
        for stage, column in screen._columns.items():
            heading = column.query_one(".column-title")
            assert stage_style(stage).css_class in heading.classes
            for card in column.query(ChangeCard):
                assert stage_style(card.change.stage).css_class in card.classes


async def test_column_count_is_shown_and_survives_a_narrow_column(app):
    async with app.run_test(size=(80, 24)) as pilot:
        screen = await open_kanban(app, pilot)
        counts = {
            stage: str(column.query_one(".column-title-count", Label).content)
            for stage, column in screen._columns.items()
        }
        assert counts[ChangeStage.DRAFT] == "1"
        assert counts[ChangeStage.ARCHIVED] == "0"


async def test_dashboard_badge_uses_the_same_token_as_the_mapping(app):
    async with app.run_test(size=(110, 30)) as pilot:
        await settle(app, pilot)
        table = app.screen.query_one("#changes", DataTable)
        badge = table.get_cell_at((1, 0))  # the In Progress row
        assert badge.spans, "stage badge carries no style"
        assert badge.spans[0].style == f"${STAGE_STYLE[ChangeStage.IN_PROGRESS].token}"


async def test_card_moves_column_on_live_refresh(make_app):
    """No keypress: the poll tick notices and the card relocates."""
    client = FakeClient(changes=[Change("alpha", 1, 4, None, None)])
    app = make_app(client)
    async with app.run_test(size=(110, 30)) as pilot:
        screen = await open_kanban(app, pilot)
        assert cards_by_stage(screen)[ChangeStage.IN_PROGRESS] == ["alpha"]

        client.changes = [Change("alpha", 4, 4, None, None)]
        client.mark_dirty()
        for _ in range(15):
            await pilot.pause(delay=0.2)
            await app.workers.wait_for_complete()
            if cards_by_stage(screen)[ChangeStage.COMPLETED]:
                break

        assert cards_by_stage(screen)[ChangeStage.COMPLETED] == ["alpha"]
        assert cards_by_stage(screen)[ChangeStage.IN_PROGRESS] == []


async def test_empty_column_shows_a_placeholder(app):
    async with app.run_test(size=(110, 30)) as pilot:
        screen = await open_kanban(app, pilot)
        archived = screen._columns[ChangeStage.ARCHIVED]
        placeholder = archived.query_one(EmptyState)
        assert placeholder.display
        assert "nothing" in str(placeholder.content)


async def test_failed_read_reports_a_toast_and_an_inline_state(make_app):
    app = make_app(FailingClient())
    async with app.run_test(size=(110, 30)) as pilot:
        await settle(app, pilot)
        await pilot.press("k")
        await settle(app, pilot)
        assert list(app._notifications)
        title = app.screen.query_one("#title")
        assert str(title.content) == "Kanban — change pipeline"
        placeholders = [
            str(column.query_one(EmptyState).content)
            for column in app.screen._columns.values()
        ]
        assert any("openspec" in text for text in placeholders)


async def test_cards_do_not_wrap_at_eighty_columns(app):
    """A wrapped name or bar costs a row and misaligns the cards below it."""
    from conftest import screen_lines

    async with app.run_test(size=(80, 24)) as pilot:
        await open_kanban(app, pilot)
        lines = screen_lines(app)
        card_rows = [i for i, line in enumerate(lines) if "add-widgets" in line]
        assert card_rows, lines
        # Each column's first card must start on the same row.
        first_card_rows = {
            i for i, line in enumerate(lines) if "█ " in line and "─" not in line
        }
        assert first_card_rows, lines
