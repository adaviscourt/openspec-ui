"""Change detail: markdown viewers, per-file tabs, TOC, tasks checklist."""

from __future__ import annotations

import pytest
from textual.widgets import Collapsible, MarkdownViewer, TabbedContent, TabPane

from conftest import FakeClient, screen_lines, settle
from openspec_ui.screens.detail import TOC_MIN_WIDTH, ArtifactPane, TasksPane
from openspec_ui.widgets import EmptyState

ASCII_DOC = """# Diagram

Some prose.

```
+--------+     +--------+
| alpha  | --> | beta   |
+--------+     +--------+
```

## Section two

- a list item
"""


@pytest.fixture
def artifacts(tmp_path):
    """A change with one proposal, two spec files and a tasks checklist."""
    proposal = tmp_path / "proposal.md"
    proposal.write_text(ASCII_DOC)
    spec_a = tmp_path / "alpha-spec.md"
    spec_a.write_text(ASCII_DOC)
    spec_b = tmp_path / "beta-spec.md"
    spec_b.write_text("# Beta\n\nbeta content\n")
    tasks = tmp_path / "tasks.md"
    tasks.write_text(
        "## 1. First\n- [x] 1.1 done thing\n- [ ] 1.2 pending thing\n"
        "\n## 2. Second\n- [x] 2.1 also done\n"
    )
    return {
        "proposal": [proposal],
        "design": [],
        "tasks": [tasks],
        "specs": [spec_a, spec_b],
    }


@pytest.fixture
def detail_app(make_app, artifacts):
    return make_app(FakeClient(artifacts=artifacts))


async def open_detail(app, pilot, size_note=""):
    await settle(app, pilot)
    app.open_detail("rebuild-core")
    await settle(app, pilot)
    return app.screen


class TestMarkdownRendering:
    async def test_single_file_artifact_gets_one_viewer(self, detail_app):
        async with detail_app.run_test(size=(120, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            pane = screen.query_one("#pane-proposal", ArtifactPane)
            assert len(list(pane.query(MarkdownViewer))) == 1

    async def test_ascii_diagrams_stay_aligned(self, detail_app):
        """Monospace preservation is a spec requirement, not a nicety."""
        async with detail_app.run_test(size=(120, 34)) as pilot:
            await open_detail(detail_app, pilot)
            box_lines = [ln for ln in screen_lines(detail_app) if "+--------+" in ln]
            assert box_lines, "diagram not rendered"
            assert len({ln.index("+--------+") for ln in box_lines}) == 1

    async def test_multi_file_artifact_becomes_one_tab_per_file(self, detail_app):
        async with detail_app.run_test(size=(120, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            pane = screen.query_one("#pane-specs", ArtifactPane)
            nested = pane.query_one(TabbedContent)
            labels = [str(tab._title) for tab in nested.query(TabPane)]
            assert labels == ["alpha-spec.md", "beta-spec.md"]
            assert len(list(pane.query(MarkdownViewer))) == 2

    async def test_missing_artifact_renders_an_empty_state(self, detail_app):
        async with detail_app.run_test(size=(120, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            pane = screen.query_one("#pane-design", ArtifactPane)
            assert list(pane.query(EmptyState))


class TestTableOfContents:
    async def test_shown_on_a_wide_terminal(self, detail_app):
        async with detail_app.run_test(size=(120, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            viewers = list(screen.query(MarkdownViewer))
            assert viewers and all(v.show_table_of_contents for v in viewers)

    async def test_suppressed_on_a_narrow_terminal(self, detail_app):
        async with detail_app.run_test(size=(TOC_MIN_WIDTH - 20, 30)) as pilot:
            screen = await open_detail(detail_app, pilot)
            assert not any(
                v.show_table_of_contents for v in screen.query(MarkdownViewer)
            )

    async def test_t_toggles_it(self, detail_app):
        async with detail_app.run_test(size=(120, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            await pilot.press("t")
            await pilot.pause()
            assert not any(
                v.show_table_of_contents for v in screen.query(MarkdownViewer)
            )
            await pilot.press("t")
            await pilot.pause()
            assert all(v.show_table_of_contents for v in screen.query(MarkdownViewer))

    async def test_lists_the_document_headings(self, detail_app):
        async with detail_app.run_test(size=(120, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            viewer = screen.query_one("#pane-proposal", ArtifactPane).query_one(
                MarkdownViewer
            )
            headings = [entry[1] for entry in viewer.document.table_of_contents]
            assert headings == ["Diagram", "Section two"]

    async def test_selecting_a_heading_scrolls_the_document(self, detail_app, tmp_path):
        long_doc = tmp_path / "long.md"
        long_doc.write_text(
            "# Top\n\n" + ("filler paragraph\n\n" * 60) + "## Far Below\n\nend\n"
        )
        async with detail_app.run_test(size=(120, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            viewer = screen.query_one("#pane-proposal", ArtifactPane).query_one(
                MarkdownViewer
            )
            await viewer.document.load(long_doc)
            await pilot.pause()
            viewer.scroll_to(y=0, animate=False)
            await pilot.pause()

            assert viewer.document.goto_anchor("far-below")
            await pilot.pause()
            assert viewer.scroll_offset.y > 0


class TestTasksPane:
    async def test_sections_render_with_their_counts(self, detail_app):
        async with detail_app.run_test(size=(110, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            screen.query_one("#tabs", TabbedContent).active = "pane-tasks"
            await settle(detail_app, pilot)
            pane = screen.query_one("#pane-tasks", TasksPane)
            titles = [str(c.title) for c in pane.query(Collapsible)]
            assert titles == ["1. First  (1/2)", "2. Second  (1/1)"]

    async def test_overall_progress_is_shown(self, detail_app):
        async with detail_app.run_test(size=(110, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            screen.query_one("#tabs", TabbedContent).active = "pane-tasks"
            await settle(detail_app, pilot)
            pane = screen.query_one("#pane-tasks", TasksPane)
            summary = str(pane.query_one(".tasks-summary").content)
            assert "2/3" in summary and "67%" in summary

    async def test_items_carry_done_and_pending_indicators(self, detail_app):
        async with detail_app.run_test(size=(110, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            screen.query_one("#tabs", TabbedContent).active = "pane-tasks"
            await settle(detail_app, pilot)
            pane = screen.query_one("#pane-tasks", TasksPane)
            items = [str(i.content) for i in pane.query(".task-item")]
            assert len(items) == 3
            assert any("✓" in i for i in items) and any("○" in i for i in items)

    async def test_pane_never_writes_to_disk(self, detail_app, artifacts):
        """Task edits go through the CLI or $EDITOR — never this pane."""
        tasks_file = artifacts["tasks"][0]
        before = tasks_file.read_bytes()
        async with detail_app.run_test(size=(110, 34)) as pilot:
            screen = await open_detail(detail_app, pilot)
            screen.query_one("#tabs", TabbedContent).active = "pane-tasks"
            await settle(detail_app, pilot)
            for key in ("space", "enter", "x", "left", "right", "up", "down"):
                await pilot.press(key)
            await settle(detail_app, pilot)
        assert tasks_file.read_bytes() == before

    async def test_falls_back_to_markdown_without_checkboxes(self, make_app, tmp_path):
        prose = tmp_path / "tasks.md"
        prose.write_text("# Tasks\n\nWe will do things. No checkboxes.\n")
        app = make_app(FakeClient(artifacts={"tasks": [prose]}))
        async with app.run_test(size=(110, 34)) as pilot:
            screen = await open_detail(app, pilot)
            screen.query_one("#tabs", TabbedContent).active = "pane-tasks"
            await settle(app, pilot)
            pane = screen.query_one("#pane-tasks", TasksPane)
            assert list(pane.query(MarkdownViewer))
            assert not list(pane.query(Collapsible))

    async def test_change_without_tasks_shows_an_empty_state(self, make_app):
        app = make_app(FakeClient(artifacts={}))
        async with app.run_test(size=(110, 34)) as pilot:
            screen = await open_detail(app, pilot)
            screen.query_one("#tabs", TabbedContent).active = "pane-tasks"
            await settle(app, pilot)
            pane = screen.query_one("#pane-tasks", TasksPane)
            empty = pane.query(EmptyState)
            assert empty and "No tasks" in str(empty.first().content)
