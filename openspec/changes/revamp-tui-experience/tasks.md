## 1. Styling foundation

- [x] 1.1 Create `openspec_ui/app.tcss` and load it from `OpenSpecUIApp` via `CSS_PATH`; move the inline `App.CSS`, `CommandPaletteScreen.CSS` and `NewChangeScreen.CSS` rules into it verbatim as a first pass, and delete the inline strings
- [x] 1.2 Rewrite the moved rules to reference only semantic theme tokens (`$surface`, `$panel`, `$boost`, `$accent`, `$success`, `$warning`, `$error`, `$foreground`, `$text-muted`) with opacity modifiers; assert no hex literal remains in the stylesheet
- [x] 1.3 Add `openspec_ui/theme.py` (or equivalent) exporting a single `STAGE_STYLE` mapping from each `ChangeStage` value to its token and glyph, per design.md's stage table
- [x] 1.4 Add stage-scoped CSS classes (`.stage-draft`, `.stage-active`, `.stage-completed`, `.stage-archived`) in `app.tcss` driven by that mapping, covering column heading, card left border and dashboard badge
- [x] 1.5 Verify the app starts and every existing screen renders under `textual-dark`, `textual-light` and `ansi-dark`, with nothing invisible or unreadable
- [x] 1.6 Bump the `textual` floor in `pyproject.toml` from `>=0.86.0` to `>=1.0.0` and note the reason in the dependency comment

## 2. Status bar and notifications

- [x] 2.1 Add a `StatusBar` widget (resolved root + `● live` / `○ paused` indicator) with its rules in `app.tcss`, docked above the `Footer`
- [x] 2.2 Mount `StatusBar` on the dashboard, kanban and detail screens; drive the indicator from `App.live_refresh` so `p` updates it on every screen
- [x] 2.3 Replace `DetailScreen._notify` (title mutation + `App.bell()` + restore timer) with `App.notify()` toasts, using severity for error/warning/success; delete `_notify` and `_restore_title`
- [x] 2.4 Route the dashboard and kanban error paths (`_render_error`, the kanban title error branch) through toasts plus a persistent inline error state, so a failed read no longer overwrites the title
- [x] 2.5 Restore screen titles to naming the screen only; remove the live indicator and root path from `#title` now that `StatusBar` owns them

## 3. Non-blocking reads

- [x] 3.1 Convert `DashboardScreen.reload`, `KanbanScreen.reload` and `DetailScreen.reload` into `@work(thread=True, exclusive=True, group="openspec-read")` methods that call the client off-thread and render on the UI thread
- [x] 3.2 Set the target widget's `loading` flag while a read is in flight and clear it on both success and failure
- [x] 3.3 Keep the 1-second `_tick` and its `has_changed()` stat probe on the UI thread; make the reload it triggers go through the worker, preserving the existing "not top screen" and "in `$EDITOR`" guards
- [x] 3.4 Verify rapid repeated `r` presses collapse to a single latest read (superseded workers cancelled) and that no stale result overwrites a newer render

## 4. Command palette

- [x] 4.1 Add a static `Provider` exposing the global actions (open dashboard, open kanban, refresh, new change, quit) with both `search()` and `discover()` implemented
- [x] 4.2 Add a dynamic `Provider` that enumerates changes and specs and yields "open change <name>" / "open spec <name>" hits, calling the client from its async `search()`
- [x] 4.3 Register both in `App.COMMANDS`, delete `openspec_ui/screens/palette.py`, and remove `action_command_palette`, `_palette_result` and the custom `ctrl+p` binding from `app.py`
- [x] 4.4 Verify `ctrl+p` opens the built-in palette, that typing fuzzy-filters, that an empty palette lists commands, and that the system theme command switches theme in-session

## 5. Dashboard rewrite

- [x] 5.1 Replace the `#changes` `ListView` with a `DataTable` (columns: stage badge, name, progress, tasks, modified) keyed by change name; keep draft → active → completed → archived ordering
- [x] 5.2 Restyle `progress_bar()` to render stage-coloured block glyphs and use it as the progress cell
- [x] 5.3 Rewire `enter` and row selection to open the change via the row key rather than a list index; confirm `k`, `n`, `r`, `p` keep their current meanings
- [x] 5.4 Replace the dim one-line summary with a horizontal row of `Digits` (specs / draft / active / completed / archived), hidden when the terminal is shorter than ~24 rows
- [x] 5.5 Render the no-changes and no-specs cases as centred, actionable empty states instead of dim inline text
- [x] 5.6 Verify columns align across rows of differing name length, and that the dashboard is usable at 80×24

## 6. Kanban polish

- [x] 6.1 Apply `STAGE_STYLE` to each column heading and give each card a stage-coloured left border
- [x] 6.2 Restyle cards (name, progress bar, task count) using the shared stylesheet rules rather than inline markup strings
- [x] 6.3 Render an empty column as a centred placeholder rather than a blank list
- [x] 6.4 Verify a card visibly moves between columns on live refresh and that stage colours match the dashboard badges

## 7. Detail view: markdown viewer and tabs

- [x] 7.1 Replace `ArtifactPane`'s `Static` + `rich.markdown.Markdown` with `MarkdownViewer(show_table_of_contents=True)` for single-file artifacts
- [x] 7.2 Replace the concatenated multi-file rendering with a nested `TabbedContent`, one `MarkdownViewer` per file, labelled by filename; delete the plain-text fallback and its docstring caveat
- [x] 7.3 Hide the table of contents below ~100 columns and add a binding to toggle it
- [x] 7.4 Verify ASCII diagrams and fenced code blocks still render monospace and aligned, and that the TOC jumps to the selected heading

## 8. Spec detail browser

- [x] 8.1 Add `OpenSpecClient.show_spec(name)` parsing `openspec show <name> --json --type spec --no-interactive` into `overview` and `requirements[].{text, scenarios[]}`
- [x] 8.2 Add `openspec_ui/screens/spec_detail.py` rendering the overview plus one `Collapsible` per requirement, each containing its scenarios as markdown
- [x] 8.3 Wire spec selection on the dashboard (`enter` on the specs list) and the palette's "open spec" hit to push `SpecDetailScreen`; add a back binding to the dashboard
- [x] 8.4 Render a spec with zero requirements as an empty state; surface a failed `show_spec` as a toast plus inline error
- [x] 8.5 Verify expanding and collapsing a requirement shows and hides its scenarios

## 9. Task checklist pane

- [x] 9.1 Add a `tasks.md` parser to the client producing sections (`## <heading>`) each with their `- [ ]` / `- [x]` items and a done/total count
- [x] 9.2 Render the detail view's Tasks pane as one `Collapsible` per section titled `<heading>  <done>/<total>`, with per-task completed indicators styled from the stage tokens
- [x] 9.3 Fall back to rendering the file as markdown when the parser finds no checkbox items
- [x] 9.4 Render an empty state when the change has no `tasks.md`
- [x] 9.5 Confirm the pane performs no writes — no key toggles a checkbox and `tasks.md` is unmodified after interacting with it

## 10. Filtering

- [x] 10.1 Add a hidden `Input` filter bar to the dashboard, kanban and spec listings, revealed and focused by `/` and cleared and hidden by `escape`
- [x] 10.2 Filter the rendered rows by case-insensitive substring match on name, holding the filter string on the screen instance only
- [x] 10.3 Re-apply the active filter after each live-refresh reload so filtering and polling do not fight
- [x] 10.4 Render a "nothing matched" empty state when the filter excludes everything
- [x] 10.5 Verify stage grouping and progress information survive filtering, and that relaunching opens unfiltered

## 11. Help panel

- [x] 11.1 Bind `?` to `action_show_help_panel()` at app level and confirm screen-specific bindings appear alongside global ones
- [x] 11.2 Confirm `?` does not steal input while an `Input` (filter, new-change name) has focus

## 12. Packaging, CI and docs

- [x] 12.1 Ensure `app.tcss` ships in the wheel; extend the CI import check to assert the stylesheet resolves via `importlib.resources` from the built wheel, not just from the source checkout
- [x] 12.2 Build the wheel, install it into a clean environment, and confirm `openspec-ui` starts with styling applied
- [x] 12.3 Update `README.md`: refresh the key-binding table for `?` and `/`, describe the spec browser and tasks pane, and note the `textual>=1.0.0` floor
- [x] 12.4 Run a final pass at 80×24 across every screen — dashboard, kanban, change detail, spec detail, filter active, help panel open — and fix any overflow or clipping
