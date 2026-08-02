# Tasks: add-tui-dashboard

> Implements the `openspec-tui` capability. See `design.md` for the thin-client invariant and `specs/openspec-tui/spec.md` for behavior.

## 1. Project scaffold & packaging

- [x] 1.1 Create `pyproject.toml` with project metadata, Python version requirement, `textual` dependency, and a `openspec-ui` console-script entry point (e.g. `openspec_ui.main:main`)
- [x] 1.2 Create the Python package layout (`openspec_ui/__init__.py`, `openspec_ui/main.py`, `openspec_ui/app.py`, `openspec_ui/client.py`, `openspec_ui/screens/`, `openspec_ui/widgets/`)
- [x] 1.3 Wire `main()` to resolve the nearest `openspec/` root (error + non-zero exit if none found), construct the app, and run it
- [x] 1.4 Add a repo-local dev run path (`python -m openspec_ui` or a `run` script) so the app can be iterated on without publishing

## 2. OpenSpecClient (subprocess over `--json`)

- [x] 2.1 Implement a client that wraps `openspec list --json` and `openspec list --specs --json` and returns parsed data
- [x] 2.2 Implement `status(change)` over `openspec status --change <name> --json` (yields task progress + artifact paths)
- [x] 2.3 Implement `show_change(name)` over `openspec change show <name> --json`
- [x] 2.4 Implement `read_artifact(path)` to read markdown files under the `openspec/` root directly
- [x] 2.5 Implement `new_change(name)` over `openspec new change <name>` and surface success/failure (including "already exists")
- [x] 2.6 Handle CLI errors gracefully: capture stderr, surface a readable in-app message, never crash on a malformed/missing JSON response

## 3. Dashboard screen

- [x] 3.1 Build a dashboard screen that lists changes grouped by status (draft, active, completed) using the client
- [x] 3.2 Render each active change with a progress indicator (completed/total tasks, percentage, progress bar)
- [x] 3.3 List specs with their requirement counts
- [x] 3.4 Render an empty state when there are no changes and no specs (per spec: informative, no error)
- [x] 3.5 Add a refresh action that re-reads from disk and re-renders (validates the thin-client "external changes reflected" scenario)

## 4. Kanban pipeline screen

- [x] 4.1 Derive a pipeline stage for each change from current openspec signals (none→Draft, partial→In Progress, complete→Completed, under `archive/`→Archived); document the mapping in code
- [x] 4.2 Render a kanban layout with one column per stage, each change as a card showing name + progress
- [x] 4.3 Make cards selectable and open the change detail view on selection
- [x] 4.4 Validate the stage derivation against a real `openspec/` root and adjust the rule if the CLI later exposes explicit stages (resolves the design open question)

## 5. Change/spec detail view

- [x] 5.1 Build a detail view that renders a single artifact's markdown read-only, preserving monospace and ASCII diagram alignment
- [x] 5.2 Let the user switch between a change's artifacts (proposal, design, specs, tasks) within the detail view
- [x] 5.3 Render code blocks / preformatted content in a scrollable monospace container

## 6. Edit artifacts via `$EDITOR`

- [x] 6.1 Add an edit action (bound to `e`) that shells out to `${EDITOR:-vi}` on the current artifact's file
- [x] 6.2 After the editor exits, re-read the artifact from disk and refresh the current view
- [x] 6.3 When `$EDITOR` is unset, fall back to `vi` and inform the user which editor was used

## 7. Create a new change

- [x] 7.1 Add a create-change action that prompts for a kebab-case name
- [x] 7.2 Invoke `openspec new change <name>` via the client and refresh the dashboard; on "already exists", show an error and do not overwrite
- [x] 7.3 On success, optionally navigate to the new change's detail view

## 8. Command palette & keybinds

- [x] 8.1 Add a command palette (Ctrl+P) listing available actions (refresh, open dashboard, open kanban, edit, create change, quit)
- [x] 8.2 Define and document global + per-screen keybindings (e.g. `q`/Ctrl+C quit, `r` refresh, `e` edit, `n` new change, `?` help)
- [x] 8.3 Add a footer/help bar showing key hints for the current screen

## 9. Packaging & distribution for `uvx`

- [x] 9.1 Ensure the package builds and the `openspec-ui` console script launches with no args against the nearest root
- [x] 9.2 Verify `uvx --from <local build> openspec-ui` runs end-to-end against a sample `openspec/` root
- [x] 9.3 Prepare PyPI publish metadata (README excerpt, license, supported `openspec` version range) so `uvx openspec-ui` works once published

## 10. Verification

- [x] 10.1 Walk through every scenario in `specs/openspec-tui/spec.md` against a real `openspec/` root and confirm each passes
- [x] 10.2 Confirm no state is written outside the `openspec/` root during any view/edit/create action (thin-client invariant)
- [x] 10.3 Validate the change: `openspec validate add-tui-dashboard`
