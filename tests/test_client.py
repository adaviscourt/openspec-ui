"""Client-level behaviour: the tasks.md parser and polling cost."""

from __future__ import annotations

import subprocess

import pytest

from conftest import requires_openspec
from openspec_ui.client import OpenSpecClient, parse_tasks


class TestParseTasks:
    def test_no_checkboxes_yields_nothing(self):
        """The caller uses "no sections" as the signal to fall back to markdown."""
        assert parse_tasks("# Title\n\nJust prose, no checklist.\n") == []

    def test_flat_list_is_kept_under_an_untitled_section(self):
        sections = parse_tasks("- [x] first\n- [ ] second\n")
        assert [(s.title, s.completed, s.total) for s in sections] == [("", 1, 2)]

    def test_sections_carry_their_own_counts(self):
        sections = parse_tasks(
            "## 1. One\n- [x] a\n\n## 2. Two\n- [ ] b\n- [x] c\n"
        )
        assert [(s.title, s.label) for s in sections] == [
            ("1. One", "1/1"),
            ("2. Two", "1/2"),
        ]

    def test_headings_without_tasks_are_dropped(self):
        sections = parse_tasks("## Empty\n\nprose\n\n## Real\n- [ ] x\n")
        assert [s.title for s in sections] == ["Real"]

    def test_checkboxes_inside_fences_are_ignored(self):
        """Task files often show example markup in a fenced block."""
        sections = parse_tasks(
            "## S\n- [x] real task\n\n```\n- [ ] example in a fence\n```\n"
        )
        assert [(s.title, s.label) for s in sections] == [("S", "1/1")]
        assert sections[0].tasks[0].text == "real task"

    @pytest.mark.parametrize("mark,expected", [("x", True), ("X", True), (" ", False)])
    def test_checkbox_marks(self, mark, expected):
        sections = parse_tasks(f"## S\n- [{mark}] item\n")
        assert sections[0].tasks[0].done is expected

    @pytest.mark.parametrize("bullet", ["-", "*", "+"])
    def test_bullet_styles(self, bullet):
        sections = parse_tasks(f"## S\n{bullet} [ ] item\n")
        assert sections[0].total == 1

    def test_task_text_is_preserved_verbatim(self):
        sections = parse_tasks("## S\n- [ ] 1.1 Add `foo` to [bar] (baz)\n")
        assert sections[0].tasks[0].text == "1.1 Add `foo` to [bar] (baz)"

    def test_empty_input(self):
        assert parse_tasks("") == []


class TestPollingCost:
    """The mtime gate exists so idle polling does not spawn the CLI."""

    @requires_openspec
    def test_idle_ticks_spawn_no_subprocess(self, monkeypatch):
        calls: list[list[str]] = []
        real_run = subprocess.run

        def spy(args, **kwargs):
            calls.append(args)
            return real_run(args, **kwargs)

        client = OpenSpecClient()
        client.has_changed()  # first call baselines, and may resolve the root

        monkeypatch.setattr(subprocess, "run", spy)
        for _ in range(5):
            client.has_changed()

        assert calls == [], f"idle polling shelled out: {calls}"

    @requires_openspec
    def test_root_is_resolved_once(self, monkeypatch):
        client = OpenSpecClient()
        first = client.root()

        calls: list[list[str]] = []
        real_run = subprocess.run

        def spy(args, **kwargs):
            calls.append(args)
            return real_run(args, **kwargs)

        monkeypatch.setattr(subprocess, "run", spy)
        for _ in range(3):
            assert client.root() == first
        assert calls == [], f"root() re-resolved via subprocess: {calls}"


class TestArchivedChanges:
    """`openspec list` omits archived changes; the client reads the archive dir."""

    @staticmethod
    def _client(tmp_path, monkeypatch, active=()):
        changes = tmp_path / "openspec" / "changes"
        (changes / "archive").mkdir(parents=True)
        for name in active:
            (changes / name).mkdir()
        client = OpenSpecClient(openspec_cmd="openspec-must-not-be-called")
        client._root_cache = tmp_path
        listed = [
            {"name": name, "completedTasks": 1, "totalTasks": 2, "status": "in-progress"}
            for name in active
        ]
        monkeypatch.setattr(client, "_run_json", lambda args: {"changes": listed})
        return client, changes / "archive"

    def test_archived_changes_are_listed_with_prefix_dropped(self, tmp_path, monkeypatch):
        client, archive = self._client(tmp_path, monkeypatch, active=["add-live"])
        older = archive / "2026-11-04-add-old"
        older.mkdir()
        (older / "tasks.md").write_text("## 1. Group\n- [x] 1.1 a\n- [ ] 1.2 b\n")
        (archive / "2026-12-01-add-new").mkdir()
        (archive / ".gitkeep").write_text("")

        changes = client.list_changes()

        assert [c.name for c in changes] == ["add-live", "add-new", "add-old"]
        live, new, old = changes
        assert not live.archived and live.stage == "In Progress"
        assert new.archived and new.stage == "Archived"
        assert new.last_modified == "2026-12-01T00:00:00+00:00"
        assert (old.completed_tasks, old.total_tasks) == (1, 2)
        assert old.archive_dir == older

    def test_archived_artifacts_come_from_the_archive_folder(self, tmp_path, monkeypatch):
        client, archive = self._client(tmp_path, monkeypatch)
        folder = archive / "2026-11-04-add-old"
        (folder / "specs" / "area" / "cap").mkdir(parents=True)
        for name in ("proposal.md", "tasks.md"):
            (folder / name).write_text("# x\n")
        (folder / "specs" / "area" / "cap" / "spec.md").write_text("# spec\n")

        paths = client.artifact_paths("add-old")

        assert paths == {
            "proposal": [folder / "proposal.md"],
            "design": [],
            "tasks": [folder / "tasks.md"],
            "specs": [folder / "specs" / "area" / "cap" / "spec.md"],
        }

    def test_new_change_refuses_an_archived_name(self, tmp_path, monkeypatch):
        client, archive = self._client(tmp_path, monkeypatch)
        (archive / "2026-11-04-add-old").mkdir()

        ok, message = client.new_change("add-old")

        assert not ok and "already exists" in message
