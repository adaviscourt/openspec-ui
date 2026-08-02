## Why

The bundled `openspec view` command is a static, non-interactive chalk printout: it dumps a dashboard and exits. There is no way to browse changes and specs, glance at progress across a fleet, or jump into editing a proposal without leaving the terminal for a file manager. We want a simple, local, keyboard-driven interface for visualizing the current state of an `openspec/` folder and for editing/changing specifications — all from a single command.

## What Changes

- Introduce a new local TUI application, `openspec-ui`, built with Textual (Python), launched via `uvx openspec-ui`.
- Replace the static `openspec view` experience with an interactive dashboard: list active/draft/completed changes and specs, with task progress bars.
- Add a kanban-style pipeline view of changes (e.g. Draft → Proposed → In Progress → Review → Archived) for at-a-glance status.
- Add a change/spec detail view that renders the markdown artifacts (`proposal.md`, `design.md`, `specs/**`, `tasks.md`) read-only, preserving ASCII diagrams and monospace formatting.
- Add the ability to edit a spec/change artifact by shelling out to `$EDITOR`; the app re-reads and re-renders after the editor exits.
- Add the ability to create a new change by invoking `openspec new change <name>`.
- Define a strict thin-client invariant: the app owns no state. All reads come from `openspec ... --json` and direct file reads under `openspec/`; all writes are subprocess calls to `openspec` or `$EDITOR`.

Out of scope for this change (explicitly deferred): launching the apply/agent workflow from within the TUI, in-app wysiwyg markdown editing, mermaid rendering, multi-store orchestration, and a SvelteKit/web interface. The thin-client invariant is chosen specifically so that a future SvelteKit migration would replace only the view layer, not the data contract.

## Capabilities

### New Capabilities
- `openspec-tui`: an interactive, keyboard-driven Textual TUI for visualizing the state of an `openspec/` root, viewing change/spec artifacts, editing artifacts via `$EDITOR`, and creating new changes.

### Modified Capabilities
<!-- None. The openspec CLI and its existing commands are unchanged; this change only adds a new client that consumes them. -->

## Impact

- **New code**: a new Python package (pyproject, console-script entry point `openspec-ui`) implementing the Textual app, an `OpenSpecClient` over the `openspec` CLI (`--json`), and screen components (dashboard, kanban, detail, command palette).
- **Dependencies**: Textual (Python TUI framework); packaging for distribution via PyPI so `uvx openspec-ui` works. No changes to the `openspec` CLI itself — the app is a pure client of its existing `--json` output.
- **External systems**: relies on a locally-installed `openspec` on PATH; relies on `$EDITOR` (falling back to a sensible default) for editing actions.
- **Distribution**: published to PyPI so `uvx openspec-ui` launches it without a checkout; entry point is a single console script.
