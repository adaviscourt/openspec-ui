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


_KEBAB_RE = re.compile(r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")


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
        data = self._run_json(["list"])
        root_obj = data.get("root") if isinstance(data, dict) else None
        root_path = root_obj.get("path") if isinstance(root_obj, dict) else None
        if not root_path:
            raise OpenSpecError("Could not resolve openspec root from `openspec list`.")
        self._root_cache = Path(root_path)
        return self._root_cache

    def list_changes(self) -> list[Change]:
        data = self._run_json(["list"])
        if not isinstance(data, dict):
            return []
        raw = data.get("changes") or []
        archived_names = set(self.list_archived_change_names())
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
                    archived=name in archived_names,
                )
            )
        return changes

    def list_archived_change_names(self) -> list[str]:
        """Archived changes are not in `openspec list`; read the archive dir directly."""
        root = self.root()
        archive_dir = root / "openspec" / "changes" / "archive"
        if not archive_dir.is_dir():
            return []
        return sorted(
            entry.name
            for entry in archive_dir.iterdir()
            if entry.is_dir() and not entry.name.startswith(".")
        )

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
        """Flatten status.artifactPaths into {artifact_id: [existing file paths]}."""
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
