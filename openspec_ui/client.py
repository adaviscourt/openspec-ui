"""OpenSpecClient: a thin subprocess client over the `openspec` CLI.

Design invariant (see openspec/changes/add-tui-dashboard/design.md): this app
owns no state. Every read here is `openspec ... --json` or a direct file read;
every write is delegated to the openspec CLI. Nothing is cached across calls.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "OpenSpecError",
    "Change",
    "Spec",
    "SpecDetail",
    "Requirement",
    "Task",
    "TaskSection",
    "parse_tasks",
    "ChangeStage",
    "OpenSpecClient",
]


class OpenSpecError(Exception):
    """Raised when an openspec CLI call fails or returns unparseable output."""


# Pipeline stage derivation (see design.md "Kanban stage derivation").
#
# The openspec CLI does not expose an explicit pipeline stage. We derive one
# from the signals it *does* expose:
#   - archived   : the change lives under <root>/openspec/changes/archive/
#   - draft      : total tasks == 0 (no tasks defined yet)
#   - completed  : total > 0 and completed == total (and not archived)
#   - in-progress: 0 < completed < total
#
# If the CLI later exposes an explicit stage, swap this function; the rest of
# the app only depends on `ChangeStage` values.
class ChangeStage:
    DRAFT = "Draft"
    IN_PROGRESS = "In Progress"
    COMPLETED = "Completed"
    ARCHIVED = "Archived"

    ORDER = (DRAFT, IN_PROGRESS, COMPLETED, ARCHIVED)

    @classmethod
    def all(cls) -> tuple[str, ...]:
        return cls.ORDER


@dataclass
class Change:
    name: str
    completed_tasks: int
    total_tasks: int
    last_modified: str | None
    raw_status: str | None
    archived: bool = False
    #: For an archived change, its folder under `changes/archive/`.
    archive_dir: Path | None = None

    @property
    def stage(self) -> str:
        if self.archived:
            return ChangeStage.ARCHIVED
        if self.total_tasks == 0:
            return ChangeStage.DRAFT
        if self.completed_tasks >= self.total_tasks:
            return ChangeStage.COMPLETED
        return ChangeStage.IN_PROGRESS

    @property
    def percent(self) -> int:
        if self.total_tasks <= 0:
            return 0
        return round((self.completed_tasks / self.total_tasks) * 100)

    @property
    def progress_label(self) -> str:
        if self.total_tasks == 0:
            return "no tasks"
        return f"{self.completed_tasks}/{self.total_tasks} ({self.percent}%)"


@dataclass
class Spec:
    name: str
    requirement_count: int


@dataclass
class Task:
    """One checklist item from a change's `tasks.md`."""

    text: str
    done: bool


@dataclass
class TaskSection:
    """A `## heading` in `tasks.md` and the checklist items beneath it."""

    title: str
    tasks: list[Task]

    @property
    def completed(self) -> int:
        return sum(1 for task in self.tasks if task.done)

    @property
    def total(self) -> int:
        return len(self.tasks)

    @property
    def label(self) -> str:
        return f"{self.completed}/{self.total}"


@dataclass
class Requirement:
    """One requirement of a spec, with its scenarios as raw markdown."""

    text: str
    scenarios: list[str]


@dataclass
class SpecDetail:
    """A spec's overview plus its requirements, as `openspec show` reports them."""

    name: str
    title: str
    overview: str
    requirements: list[Requirement]


_KEBAB_RE = re.compile(r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")

# `openspec archive` names the folder `YYYY-MM-DD-<change>`.
_ARCHIVE_DIR_RE = re.compile(r"^(?P<date>\d{4}-\d{2}-\d{2})-(?P<name>.+)$")

# `## 1. Section name` / `## Section name`
_SECTION_RE = re.compile(r"^\s{0,3}#{2,3}\s+(?P<title>.+?)\s*$")
# `- [ ] 1.1 do the thing` / `* [x] do the thing`
_TASK_RE = re.compile(r"^\s*[-*+]\s+\[(?P<mark>[ xX])\]\s*(?P<text>.*?)\s*$")


def parse_tasks(text: str) -> list[TaskSection]:
    """Parse a `tasks.md` into its sections and checklist items.

    Returns an empty list when the file contains no checkbox items at all, which
    is the caller's signal to fall back to rendering the file as markdown rather
    than showing a misleading empty checklist. Items appearing before any
    heading are collected under an untitled leading section, so a flat task list
    is not silently dropped.
    """
    sections: list[TaskSection] = []
    current: TaskSection | None = None
    in_fence = False

    for line in text.splitlines():
        stripped = line.strip()
        # Never read checkboxes out of a fenced code block — task files often
        # show example markup.
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        task_match = _TASK_RE.match(line)
        if task_match:
            if current is None:
                current = TaskSection(title="", tasks=[])
                sections.append(current)
            current.tasks.append(
                Task(
                    text=task_match.group("text"),
                    done=task_match.group("mark").lower() == "x",
                )
            )
            continue

        section_match = _SECTION_RE.match(line)
        if section_match:
            current = TaskSection(title=section_match.group("title"), tasks=[])
            sections.append(current)

    # Drop headings that carried no checklist items, and report "no checklist"
    # rather than a list of empty sections.
    sections = [section for section in sections if section.tasks]
    return sections


def is_valid_change_name(name: str) -> bool:
    """A kebab-case check used by the create-change flow before invoking the CLI."""
    return bool(name) and bool(_KEBAB_RE.match(name)) and "--" not in name


class OpenSpecClient:
    """Thin client over the `openspec` CLI + direct file reads."""

    def __init__(self, openspec_cmd: str = "openspec") -> None:
        self._cmd = openspec_cmd
        # Cached openspec root (resolved once via `openspec list --json`); reused
        # so the mtime probe below does not shell out on every tick.
        self._root_cache: Path | None = None
        # mtime snapshot used by `has_changed()`. None means "needs baselining".
        self._mtime_cache: dict[str, float | None] | None = None

    # -- root resolution -------------------------------------------------

    @staticmethod
    def find_root(start: Path | None = None) -> Path | None:
        """Walk upwards from `start` (default cwd) looking for an `openspec/` dir.

        This is a file-read-only operation (no subprocess) so we can fail fast
        with a clear error before launching the TUI. The openspec CLI performs
        its own equivalent resolution when invoked.
        """
        path = (start or Path.cwd()).resolve()
        for candidate in [path, *path.parents]:
            if (candidate / "openspec").is_dir():
                return candidate
        return None

    # -- subprocess helper ----------------------------------------------

    def _run_json(self, args: list[str]) -> object:
        try:
            proc = subprocess.run(
                [self._cmd, *args, "--json"],
                capture_output=True,
                text=True,
            )
        except FileNotFoundError as exc:
            raise OpenSpecError(
                f"Could not find the `openspec` executable on PATH ({exc}). "
                "Install @fission-ai/openspec first."
            ) from exc
        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            raise OpenSpecError(stderr or f"`openspec {' '.join(args)}` failed.")
        stdout = (proc.stdout or "").strip()
        if not stdout:
            raise OpenSpecError(f"`openspec {' '.join(args)}` produced no output.")
        try:
            return json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise OpenSpecError(
                f"Could not parse JSON from `openspec {' '.join(args)}`: {exc}"
            ) from exc

    # -- reads -----------------------------------------------------------

    def root(self) -> Path:
        # Served from cache after the first resolve. The live-refresh poller
        # calls this on every tick via has_changed(); without the fast path it
        # spawns `openspec list` once a second, which is exactly the subprocess
        # the mtime gate exists to avoid.
        if self._root_cache is not None:
            return self._root_cache
        data = self._run_json(["list"])
        root_obj = data.get("root") if isinstance(data, dict) else None
        root_path = root_obj.get("path") if isinstance(root_obj, dict) else None
        if not root_path:
            raise OpenSpecError("Could not resolve openspec root from `openspec list`.")
        self._root_cache = Path(root_path)
        return self._root_cache

    def list_changes(self) -> list[Change]:
        """Active changes from `openspec list`, then archived changes, newest first.

        `openspec list` leaves archived changes out, so they are read from the
        archive dir directly (see `list_archived_changes`).
        """
        data = self._run_json(["list"])
        if not isinstance(data, dict):
            return []
        raw = data.get("changes") or []
        changes: list[Change] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name") or entry.get("id") or ""
            if not name:
                continue
            changes.append(
                Change(
                    name=name,
                    completed_tasks=int(entry.get("completedTasks", 0) or 0),
                    total_tasks=int(entry.get("totalTasks", 0) or 0),
                    last_modified=entry.get("lastModified"),
                    raw_status=entry.get("status"),
                )
            )
        changes.extend(self.list_archived_changes())
        return changes

    def _archive_dirs(self) -> list[Path]:
        archive_dir = self.root() / "openspec" / "changes" / "archive"
        if not archive_dir.is_dir():
            return []
        return sorted(
            (
                entry
                for entry in archive_dir.iterdir()
                if entry.is_dir() and not entry.name.startswith(".")
            ),
            key=lambda entry: entry.name,
            reverse=True,
        )

    @staticmethod
    def _archived_change(folder: Path) -> Change:
        """Build a Change from an archive folder, read directly from its files.

        The name drops the `YYYY-MM-DD-` prefix `openspec archive` adds, and that
        date becomes `last_modified`, so the Modified column shows when it was
        archived. Task counts come from the folder's `tasks.md`.
        """
        match = _ARCHIVE_DIR_RE.match(folder.name)
        name = match.group("name") if match else folder.name
        last_modified = f"{match.group('date')}T00:00:00+00:00" if match else None
        completed = total = 0
        tasks_md = folder / "tasks.md"
        if tasks_md.is_file():
            try:
                sections = parse_tasks(tasks_md.read_text(encoding="utf-8"))
            except OSError:
                sections = []
            completed = sum(section.completed for section in sections)
            total = sum(section.total for section in sections)
        return Change(
            name=name,
            completed_tasks=completed,
            total_tasks=total,
            last_modified=last_modified,
            raw_status="archived",
            archived=True,
            archive_dir=folder,
        )

    def list_archived_changes(self) -> list[Change]:
        """Archived changes are not in `openspec list`; read the archive dir directly."""
        return [self._archived_change(folder) for folder in self._archive_dirs()]

    def list_archived_change_names(self) -> list[str]:
        """Change names (date prefix dropped) of everything in the archive dir."""
        return sorted({change.name for change in self.list_archived_changes()})

    def _archive_dir_for(self, change_name: str) -> Path | None:
        """The archive folder of `change_name`, if it is archived and not active."""
        if (self.root() / "openspec" / "changes" / change_name).is_dir():
            return None
        for folder in self._archive_dirs():
            match = _ARCHIVE_DIR_RE.match(folder.name)
            if (match.group("name") if match else folder.name) == change_name:
                return folder
        return None

    # -- change probe (mtime-gated; no subprocess) ----------------------

    @staticmethod
    def _stat_into(snap: dict[str, float | None], path: Path) -> None:
        """Record a path's mtime, or None if it is absent.

        A None entry is a real signal: a file appearing/disappearing (e.g. a
        change gaining a `tasks.md`, or a change being added/removed) flips an
        entry between None and a float, which `has_changed` detects.
        """
        try:
            snap[str(path)] = path.stat().st_mtime
        except FileNotFoundError:
            snap[str(path)] = None

    def _probe_mtimes(self, root: Path) -> dict[str, float | None]:
        """Cheap stat-only snapshot of the files that determine card position.

        Covers: the changes dir + each change's `tasks.md` + the archive dir
        (add/remove/progress signals), and the specs dir + each spec's `spec.md`
        (for the dashboard's spec listing). No subprocess — just `os.stat`.
        """
        snap: dict[str, float | None] = {}
        changes_dir = root / "openspec" / "changes"
        self._stat_into(snap, changes_dir)
        self._stat_into(snap, changes_dir / "archive")
        if changes_dir.is_dir():
            for entry in changes_dir.iterdir():
                if (
                    not entry.is_dir()
                    or entry.name == "archive"
                    or entry.name.startswith(".")
                ):
                    continue
                # stat the change dir (add/remove bumps parent mtime too) and
                # its tasks.md (progress flips).
                self._stat_into(snap, entry / "tasks.md")
        specs_dir = root / "openspec" / "specs"
        self._stat_into(snap, specs_dir)
        if specs_dir.is_dir():
            for entry in specs_dir.iterdir():
                if not entry.is_dir() or entry.name.startswith("."):
                    continue
                self._stat_into(snap, entry / "spec.md")
        return snap

    def has_changed(self) -> bool:
        """Return True iff a determining file's mtime moved since the last call.

        Cheap (stat-only) gate used by the live-refresh poller to decide whether
        to shell out to `openspec list`. The cache is updated in place, so a
        second call after a reported change returns False (idempotent). The very
        first call, and any call after `reset_change_cache()`, baselines against
        the current state and returns False — so opening a screen or a manual
        refresh does not immediately re-fire.
        """
        root = self.root()  # cached after first resolve; no subprocess on ticks
        snap = self._probe_mtimes(root)
        if self._mtime_cache is None:
            self._mtime_cache = snap
            return False
        changed = snap != self._mtime_cache
        if changed:
            self._mtime_cache = snap
        return changed

    def reset_change_cache(self) -> None:
        """Re-baseline the mtime cache so the next poll does not re-fire.

        Called after a *forced* manual refresh (`r`), which reads current state
        directly; without this, a stale cache could trigger one redundant poll
        reload. The next `has_changed()` call baselines silently.
        """
        self._mtime_cache = None

    def list_specs(self) -> list[Spec]:
        data = self._run_json(["list", "--specs"])
        if not isinstance(data, dict):
            return []
        raw = data.get("specs") or []
        specs: list[Spec] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name") or entry.get("id") or ""
            if not name:
                continue
            specs.append(
                Spec(
                    name=name,
                    requirement_count=int(entry.get("requirementCount", 0) or 0),
                )
            )
        return specs

    def show_spec(self, name: str) -> SpecDetail:
        """Return a spec's overview and requirements via `openspec show --type spec`.

        Read through the CLI rather than by parsing `spec.md` ourselves, so the
        app stays on the CLI's contract (thin-client invariant).
        """
        data = self._run_json(["show", name, "--type", "spec", "--no-interactive"])
        if not isinstance(data, dict):
            raise OpenSpecError(f"Unexpected show output for spec '{name}'.")
        requirements: list[Requirement] = []
        for entry in data.get("requirements") or []:
            if not isinstance(entry, dict):
                continue
            scenarios = [
                scenario.get("rawText", "")
                for scenario in (entry.get("scenarios") or [])
                if isinstance(scenario, dict)
            ]
            requirements.append(
                Requirement(
                    text=(entry.get("text") or "").strip(),
                    scenarios=[s for s in scenarios if s.strip()],
                )
            )
        return SpecDetail(
            name=data.get("id") or name,
            title=data.get("title") or name,
            overview=(data.get("overview") or "").strip(),
            requirements=requirements,
        )

    def status(self, change_name: str) -> dict:
        """Return parsed `openspec status --change <name> --json` (artifact paths, progress)."""
        data = self._run_json(["status", "--change", change_name])
        if not isinstance(data, dict):
            raise OpenSpecError(f"Unexpected status output for change '{change_name}'.")
        return data

    def show_change(self, change_name: str) -> dict:
        """Return parsed `openspec change show <name> --json --no-interactive`.

        The `change show` family is deprecated and prints a warning to stderr,
        but its JSON (to stdout) is still the richest per-change view. We pass
        --no-interactive to avoid hanging on prompts.
        """
        try:
            proc = subprocess.run(
                [self._cmd, "change", "show", change_name, "--json", "--no-interactive"],
                capture_output=True,
                text=True,
            )
        except FileNotFoundError as exc:
            raise OpenSpecError(f"Could not find the `openspec` executable ({exc}).") from exc
        stdout = (proc.stdout or "").strip()
        if not stdout:
            raise OpenSpecError(
                (proc.stderr or "").strip()
                or f"`openspec change show {change_name}` produced no output."
            )
        try:
            return json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise OpenSpecError(f"Could not parse change show JSON: {exc}") from exc

    def artifact_paths(self, change_name: str) -> dict[str, list[Path]]:
        """Flatten status.artifactPaths into {artifact_id: [existing file paths]}.

        `openspec status` does not know archived changes, so for one of those the
        files are found in its archive folder instead.
        """
        folder = self._archive_dir_for(change_name)
        if folder is not None:
            return {
                "proposal": [p for p in [folder / "proposal.md"] if p.is_file()],
                "design": [p for p in [folder / "design.md"] if p.is_file()],
                "tasks": [p for p in [folder / "tasks.md"] if p.is_file()],
                "specs": sorted(p for p in (folder / "specs").glob("**/*.md") if p.is_file()),
            }
        status = self.status(change_name)
        out: dict[str, list[Path]] = {}
        for art_id, art in (status.get("artifactPaths") or {}).items():
            paths = []
            for p in art.get("existingOutputPaths") or []:
                if Path(p).exists():
                    paths.append(Path(p))
            out[art_id] = paths
        return out

    def read_artifact(self, path: Path | str) -> str:
        p = Path(path)
        if not p.exists():
            raise OpenSpecError(f"Artifact not found: {p}")
        try:
            return p.read_text(encoding="utf-8")
        except OSError as exc:
            raise OpenSpecError(f"Could not read {p}: {exc}") from exc

    # -- writes ----------------------------------------------------------

    def new_change(self, name: str) -> tuple[bool, str]:
        """Create a new change via `openspec new change <name>`.

        Returns (success, message). Refuses to proceed if the name looks invalid
        or already exists, so we never overwrite an existing change.
        """
        if not is_valid_change_name(name):
            return False, f"Not a valid kebab-case change name: {name!r}"
        existing = {c.name for c in self.list_changes()}
        existing.update(self.list_archived_change_names())
        if name in existing:
            return False, f"A change named {name!r} already exists."

        try:
            proc = subprocess.run(
                [self._cmd, "new", "change", name],
                capture_output=True,
                text=True,
            )
        except FileNotFoundError as exc:
            return False, f"Could not find the `openspec` executable ({exc})."

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            return False, stderr or f"`openspec new change {name}` failed."
        return True, (proc.stdout or "").strip() or f"Created change '{name}'."

    # -- editor ----------------------------------------------------------

    @staticmethod
    def editor_command() -> str:
        """Resolve the editor, falling back to `vi`, per the spec's edit requirement."""
        return os.environ.get("EDITOR") or "vi"
