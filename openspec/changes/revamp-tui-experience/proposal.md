## Why

The TUI is functionally complete but visually flat and structurally shallow: every kanban column wears the same header colour, the dashboard is a `ListView` of pre-formatted label strings that cannot align into columns, notifications hijack the title bar and ring the terminal bell, and the command palette is a hand-rolled modal list instead of Textual's fuzzy one. Meanwhile every `openspec` subprocess call runs on the UI thread, so a slow CLI invocation freezes the interface with no loading affordance.

Beyond looks, the app under-uses the data it already has: specs are listed only as a name and a requirement count with nothing to open, a change's tasks are reduced to an `x/y` string even though `tasks.md` is a parseable checklist, and there is no way to filter a long list of changes or specs. This change makes the interface look and feel like a well-made Textual app and gives the two under-served nouns — specs and tasks — real views.

## What Changes

**Presentation**

- Move all styling out of inline Python `CSS` strings into a single external `app.tcss` loaded via `CSS_PATH`, expressed entirely in Textual's semantic design tokens (`$surface`, `$panel`, `$accent`, `$success`, `$warning`, `$text-muted`) so the app inherits the terminal's light/dark theme rather than shipping its own palette.
- Give each pipeline stage a distinct accent colour applied consistently everywhere it appears — kanban column header, card left border, dashboard stage badge — so stage is readable at a glance without reading text.
- Replace the dashboard's string-formatted `ListView` with an aligned, column-based table: stage badge, change name, progress bar, task count, last modified.
- Add a headline stat row to the dashboard (specs / draft / active / completed / archived) rendered as large figures rather than a dim one-line summary.
- Replace title-bar text mutation plus `App.bell()` with Textual toast notifications (`App.notify`) for all transient feedback (edit cancelled, editor fallback, reload complete, errors).
- Add a persistent status bar carrying the resolved root and the live/paused indicator, so screen titles no longer double as a notification surface.
- Render empty states as centred, actionable placeholders instead of dim inline text.

**Structure**

- Replace the bespoke `CommandPaletteScreen` with Textual's built-in command palette backed by a custom `Provider`, gaining fuzzy search and discovery hits for free; existing actions plus jump-to-change and jump-to-spec become palette commands.
- Render single-artifact detail panes with Textual's `MarkdownViewer` (scroll-aware, syntax-highlighted code blocks, navigable table of contents) instead of `rich.markdown.Markdown` inside a `Static`, and give a multi-file specs pane one nested tab per file instead of concatenating them as plain text.
- Move every `openspec` subprocess call off the UI thread into Textual thread workers, with a loading indicator while a read is in flight, so the interface never blocks on the CLI.
- Add a help panel bound to `?` listing the active key bindings for the current screen.

**New views**

- **Spec browser**: opening a spec from the dashboard shows its overview and its requirements, each expandable to reveal its scenarios, sourced from `openspec show <spec> --json --type spec`.
- **Task checklist pane**: a change's detail view gains a Tasks pane that renders `tasks.md` as its parsed section/checkbox tree with per-section progress, read-only (edits still go through `$EDITOR`).
- **Filter**: `/` opens an inline filter on the dashboard, kanban and spec browser that narrows the visible changes/specs by substring match, cleared with `escape`.

No behaviour is removed. Existing key bindings keep their meanings; live refresh, `$EDITOR` editing, change creation and the thin-client invariant are all preserved.

## Capabilities

### New Capabilities

None. Every addition here extends the existing `openspec-tui` capability rather than introducing a separate one.

### Modified Capabilities

- `openspec-tui`: adds requirements for consistent themed presentation that follows the terminal, stage-identifying colour, transient feedback via toast notifications, non-blocking CLI reads with a loading indicator, a discoverable key-binding help panel, a spec detail/requirements browser, a task checklist pane, and filtering of changes and specs. Modifies the existing dashboard requirement (aligned columnar listing plus headline counts), the artifact detail requirement (markdown viewer with table of contents, one tab per spec file), and the live-refresh indicator requirement (indicator lives in a dedicated status bar).

## Impact

- **Code**: `openspec_ui/app.py` (theme wiring, `CSS_PATH`, command `Provider`, worker plumbing, palette removal), `openspec_ui/screens/dashboard.py`, `kanban.py`, `detail.py`, `new_change.py`, `confirm.py`; `openspec_ui/screens/palette.py` is deleted; new `openspec_ui/app.tcss`, new `openspec_ui/screens/spec_detail.py`, new widgets module for the shared card/badge/progress widgets.
- **Client**: `openspec_ui/client.py` gains `show_spec(name)` (parsing `openspec show --json --type spec`) and a `tasks.md` checklist parser; existing reads are wrapped so they can be called from worker threads.
- **Packaging**: `pyproject.toml` must ship `app.tcss` as package data in the wheel; the `textual>=0.86.0` floor rises to a version providing themes, `MarkdownViewer`, and the command `Provider` API.
- **Dependencies**: no new runtime dependencies.
- **Docs**: `README.md` screenshots and key-binding table need updating; `?` and `/` are new bindings.
- **Risk**: the largest surface is the dashboard rewrite and the worker refactor; both are internal to the app and the thin-client invariant (no owned, persisted state) is unaffected.
