## Context

The bundled `openspec view` command (see `@fission-ai/openspec/dist/core/view.js`) is a non-interactive chalk printout: it dumps a dashboard of changes/specs and exits. There is no interactive terminal interface for browsing or acting on an `openspec/` root. This change adds one as a separate Python application that consumes the existing `openspec` CLI over subprocess — the CLI and its commands are unchanged.

Everything the app needs is already reachable via `--json`:
- `openspec list --json` / `openspec list --specs --json`
- `openspec status --change <name> --json` (task progress, artifact paths)
- `openspec change show <name> --json`
- `openspec instructions apply --change <name> --json`

Artifact bodies are plain markdown files under `openspec/changes/<name>/` and `openspec/specs/`, read directly.

## Goals / Non-Goals

**Goals:**
- A single-command, keyboard-driven TUI (`uvx openspec-ui`) for visualizing an `openspec/` root.
- Dashboard, kanban pipeline, and artifact detail views.
- Editing artifacts via `$EDITOR` and creating new changes via the openspec CLI.
- A strict thin-client invariant (no owned state) so the view layer can be replaced later without touching the data contract.

**Non-Goals:**
- Launching the apply/agent workflow or any orchestration from within the TUI. The app only visualizes state and edits artifacts; running agents is the agent harness's job.
- In-app wysiwyg markdown editing. Editing is delegated to `$EDITOR`.
- Mermaid diagram rendering or rich markdown rendering beyond preserving monospace/ASCII formatting.
- Multi-store orchestration. v1 operates on the single nearest `openspec/` root (no `--store`).
- A web/SvelteKit interface. Textual now; SvelteKit remains a deliberately-preserved future option, not a v1 goal.

## Decisions

### Textual over SvelteKit or Ink

**Decision:** Build with [Textual](https://textual.textualize.io/) (Python TUI framework).

**Rationale:** The user's job in this tool is oversight, triage, and quick edits — read-heavy + action-heavy, not authoring-heavy. Textual's widget library (DataTable, Tree, TabbedContent, command palette, CSS styling) maps directly onto a dashboard/kanban/detail UI and is more batteries-included than Ink, which would require hand-rolling layout from `<Box>`/`<Text>`. SvelteKit's visual richness buys capabilities (mermaid, wysiwyg editing) that matter most for authoring — which is the agent's job, not the human's. Textual also renders ASCII box diagrams perfectly, which matches the content style of openspec design docs.

**Alternatives considered:**
- *SvelteKit (web):* unlimited visual richness and native drag-and-drop kanban, but heavier (browser + dev server), and the richness buys little for the read/triage job. Kept open as a future option by the thin-client invariant.
- *Ink (React-in-terminal, Node):* shares openspec's language and could import its JS API in-process, but ships no widget toolkit — more hand-rolling for less polish than Textual. Not worth the ecosystem mismatch for a v1.

### Thin client over a stable CLI contract (no owned state)

**Decision:** The app owns no state. Every read is `openspec ... --json` or a direct file read; every write is a subprocess call (`openspec new change`, `$EDITOR`).

**Rationale:** This makes the SvelteKit-later option a genuine rewrite of only the view layer, not a data-model migration. It also means external mutation (an agent creating artifacts while the TUI is open) is handled trivially: refresh re-reads from disk. It avoids building a second source of truth that could drift from the filesystem.

**Trade-off:** Subprocess latency on every read. Acceptable for an interactive TUI with a single local root; mitigated by caching only within a single refresh cycle, never across it.

### Editing via `$EDITOR` shell-out, not in-app editing

**Decision:** The `e` action shells out to `${EDITOR:-vi}` on the artifact's file, then re-reads on exit.

**Rationale:** Building a markdown editor inside Textual is expensive and would never match the user's real editor. The `$EDITOR` convention is what every terminal file manager uses and is what users expect. This also keeps "write" logic out of the app entirely — the editor writes the file; the app just reads it back.

### Packaging for `uvx`

**Decision:** Distribute as a Python package on PyPI exposing a `openspec-ui` console-script entry point, so `uvx openspec-ui` runs it without a checkout.

**Rationale:** Matches the "simple, local, one command" goal and the project's existing distribution style (`uvx`). `uvx` resolves and runs a PyPI package in an isolated environment, so the user needs only `uv` installed plus `openspec` on PATH.

**Alternative considered:** repo-local script (`python -m openspec_ui`). Rejected as the primary path because it requires a checkout; can be offered as a dev convenience during development.

### Single nearest root (no `--store`)

**Decision:** v1 resolves and operates on the single nearest `openspec/` root only. No multi-store or `--store` flag in the UI.

**Rationale:** Multi-store orchestration is explicitly deferred; the CLI already supports `--store` if needed later, and the thin-client invariant means adding it later only changes how the client selects a root, not the views.

## Risks / Trade-offs

- [Subprocess latency on every read] → Mitigation: keep `--json` calls fast (they already are), and avoid re-fetching unchanged data within a single refresh. Never cache across refreshes.
- [Textual rendering of very large markdown artifacts] → Mitigation: render with a scrollable monospace container; truncate-with-indicator only if a pathological size is hit, and prefer virtualized scrolling if needed.
- [`$EDITOR` not set] → Mitigation: fall back to a default (`vi`) and inform the user; document the `EDITOR` env var.
- [CLI `--json` shape changes across openspec versions] → Mitigation: pin/declare a supported openspec version range in package metadata; parse defensively and surface CLI errors clearly rather than crashing.
- [Kanban stage derivation is not defined by the CLI] → Mitigation: derive stages from existing signals (task progress: none → draft, partial → in progress, complete → completed/archived; `archive/` folder → archived). Document this mapping in the code and keep it swappable if the CLI later exposes explicit stages.

## Open Questions

- What is the exact set of pipeline stages and the derivation rule from current openspec signals? The design proposes (draft / in progress / review / archived) derived from task progress and the `archive/` folder, but the CLI does not currently expose an explicit "review" state. This can be resolved during implementation by validating the derivation against a real root, without changing the specs.
