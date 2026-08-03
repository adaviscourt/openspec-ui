"""Spec browser: overview, expandable requirements, empty and error states."""

from __future__ import annotations

from textual.widgets import Collapsible

from conftest import (
    FailingClient,
    FakeClient,
    default_spec_detail,
    requires_openspec,
    settle,
)
from openspec_ui.client import OpenSpecClient, SpecDetail
from openspec_ui.screens.spec_detail import SpecDetailScreen
from openspec_ui.widgets import EmptyState


async def open_spec(app, pilot, name: str = "core-engine"):
    await settle(app, pilot)
    app.open_spec(name)
    await settle(app, pilot)
    assert isinstance(app.screen, SpecDetailScreen)
    return app.screen


async def test_requirements_are_listed(app):
    async with app.run_test(size=(100, 34)) as pilot:
        screen = await open_spec(app, pilot)
        collapsibles = list(screen.query(Collapsible))
        assert len(collapsibles) == 2


async def test_scenario_counts_precede_the_requirement_text(app):
    """A long SHALL statement truncates; a trailing count would go with it."""
    async with app.run_test(size=(100, 34)) as pilot:
        screen = await open_spec(app, pilot)
        titles = [str(c.title) for c in screen.query(Collapsible)]
        assert titles[0].startswith("1. (2 scenarios)")
        assert titles[1].startswith("2. (1 scenario)")


async def test_scenarios_are_hidden_until_expanded(app):
    """Content must live inside Contents, or collapsing hides nothing."""
    async with app.run_test(size=(100, 34)) as pilot:
        screen = await open_spec(app, pilot)
        first = screen.query(Collapsible).first()
        contents = first.query_one(Collapsible.Contents)
        assert contents.children, "requirement content is not inside Contents"

        assert not contents.display
        first.collapsed = False
        await pilot.pause()
        assert contents.display
        first.collapsed = True
        await pilot.pause()
        assert not contents.display


async def test_escape_returns_to_the_dashboard(app):
    async with app.run_test(size=(100, 34)) as pilot:
        await open_spec(app, pilot)
        await pilot.press("escape")
        await settle(app, pilot)
        assert not isinstance(app.screen, SpecDetailScreen)


async def test_spec_without_requirements_renders_an_empty_state(make_app):
    detail = SpecDetail(
        name="bare", title="bare", overview="A capability with nothing in it yet.",
        requirements=[],
    )
    app = make_app(FakeClient(spec_detail=detail))
    async with app.run_test(size=(100, 34)) as pilot:
        screen = await open_spec(app, pilot, "bare")
        assert list(screen.query(EmptyState))
        assert not list(screen.query(Collapsible))


async def test_failed_read_reports_a_toast_and_an_inline_error(make_app):
    app = make_app(FailingClient())
    async with app.run_test(size=(100, 34)) as pilot:
        await settle(app, pilot)
        app.open_spec("whatever")
        await settle(app, pilot)
        assert list(app._notifications)
        assert list(app.screen.query(EmptyState))


@requires_openspec
def test_show_spec_parses_the_cli_contract():
    """Guards the shape this app depends on from `openspec show --type spec`."""
    client = OpenSpecClient()
    detail = client.show_spec("openspec-tui")
    assert detail.name == "openspec-tui"
    assert len(detail.overview) > 20
    assert detail.requirements
    first = detail.requirements[0]
    assert first.text and "SHALL" in first.text
    assert first.scenarios and all(isinstance(s, str) for s in first.scenarios)


def test_default_spec_detail_fixture_is_representative():
    detail = default_spec_detail()
    assert detail.requirements[0].scenarios
