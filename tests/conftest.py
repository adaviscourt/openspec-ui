"""Shared fixtures and helpers for the openspec-ui test suite.

Tests drive the real `OpenSpecUIApp` under Textual's headless test pilot. Data
comes from a fake client by default so assertions do not depend on whatever
happens to be in this repo's own `openspec/` root; the handful of tests that
exercise the real CLI are marked `integration` and skip when it is absent.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from openspec_ui.app import OpenSpecUIApp
from openspec_ui.client import Change, OpenSpecClient, Requirement, Spec, SpecDetail

REPO_ROOT = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------
# fake client
# --------------------------------------------------------------------------


class FakeClient(OpenSpecClient):
    """An OpenSpecClient that serves fixed data and never shells out.

    Every read is overridden, so a test that accidentally reaches an
    un-overridden method fails loudly rather than silently invoking the CLI.
    """

    def __init__(
        self,
        changes: list[Change] | None = None,
        specs: list[Spec] | None = None,
        artifacts: dict[str, list[Path]] | None = None,
        spec_detail: SpecDetail | None = None,
        root: Path = REPO_ROOT,
    ) -> None:
        super().__init__(openspec_cmd="openspec-must-not-be-called")
        self.changes = changes if changes is not None else default_changes()
        self.specs = specs if specs is not None else default_specs()
        self.artifacts = artifacts if artifacts is not None else {}
        self.spec_detail = spec_detail
        self._root = root
        self._dirty = False

    # -- reads ---------------------------------------------------------

    def root(self) -> Path:
        return self._root

    def list_changes(self) -> list[Change]:
        return list(self.changes)

    def list_specs(self) -> list[Spec]:
        return list(self.specs)

    def artifact_paths(self, change_name: str) -> dict[str, list[Path]]:
        return {
            key: list(self.artifacts.get(key, []))
            for key in ("proposal", "design", "tasks", "specs")
        }

    def show_spec(self, name: str) -> SpecDetail:
        if self.spec_detail is not None:
            return self.spec_detail
        return default_spec_detail(name)

    # -- live refresh --------------------------------------------------

    def has_changed(self) -> bool:
        if self._dirty:
            self._dirty = False
            return True
        return False

    def mark_dirty(self) -> None:
        """Make the next poll tick report a change."""
        self._dirty = True

    def reset_change_cache(self) -> None:
        self._dirty = False


class FailingClient(OpenSpecClient):
    """A client whose every read raises, for exercising error paths."""

    def __init__(self) -> None:
        super().__init__(openspec_cmd="openspec-does-not-exist")


def default_changes() -> list[Change]:
    return [
        Change("add-widgets", 0, 0, None, None),  # Draft
        Change("rebuild-core", 3, 8, None, None),  # In Progress
        Change("ship-release", 5, 5, None, None),  # Completed
    ]


def default_specs() -> list[Spec]:
    return [Spec("core-engine", 4), Spec("release-pipeline", 1)]


def default_spec_detail(name: str = "core-engine") -> SpecDetail:
    return SpecDetail(
        name=name,
        title=name,
        overview="What this capability is for, at enough length to be a sentence.",
        requirements=[
            Requirement(
                text="The system SHALL do the first thing.",
                scenarios=[
                    "- **WHEN** a thing happens\n- **THEN** the first outcome follows",
                    "- **WHEN** another thing happens\n- **THEN** so does that",
                ],
            ),
            Requirement(
                text="The system SHALL do the second thing.",
                scenarios=["- **WHEN** asked\n- **THEN** it obliges"],
            ),
        ],
    )


# --------------------------------------------------------------------------
# fixtures
# --------------------------------------------------------------------------


@pytest.fixture
def fake_client() -> FakeClient:
    return FakeClient()


@pytest.fixture
def make_app():
    """Build an app around a given client."""

    def _make(client: OpenSpecClient | None = None, root: Path = REPO_ROOT):
        return OpenSpecUIApp(client=client or FakeClient(), root=root)

    return _make


@pytest.fixture
def app(make_app, fake_client):
    return make_app(fake_client)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


async def settle(app, pilot, rounds: int = 6) -> None:
    """Let background reads land and the screen repaint.

    Reads run in thread workers, so a single pause is not enough: the worker
    has to finish and its `call_from_thread` render has to be processed.
    """
    for _ in range(rounds):
        await pilot.pause()
        await app.workers.wait_for_complete()
    await pilot.pause()


def screen_lines(app) -> list[str]:
    """The current screen flattened to plain text, one string per row."""
    return [
        "".join(segment.text for segment in strip._segments).rstrip()
        for strip in app.screen._compositor.render_strips()
    ]


def screen_text(app) -> str:
    return "\n".join(screen_lines(app))


def has_openspec_cli() -> bool:
    return shutil.which("openspec") is not None


requires_openspec = pytest.mark.skipif(
    not has_openspec_cli(),
    reason="requires the `openspec` CLI on PATH",
)
