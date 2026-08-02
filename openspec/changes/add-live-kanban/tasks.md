## 1. Change probe in client

- [ ] 1.1 Add `OpenSpecClient.has_changed() -> bool` that stats the mtimes of `<root>/openspec/changes/` and each change's `tasks.md` (and the specs dir for dashboard), compares against a cached snapshot kept on the client, and returns whether any mtime advanced; updates the cache when invoked
- [ ] 1.2 Add a `reset_change_cache()` helper (or reset on `reload()`) so a forced refresh re-baselines the cache and doesn't immediately re-fire

## 2. Live-refresh state on the app

- [ ] 2.1 Add ephemeral `live_refresh: bool` (default `True`) and the mtime cache to `OpenSpecUIApp`; do not persist either
- [ ] 2.2 Add a helper to detect "foreground busy": app is in `suspend()` or a modal/non-`reload`-able screen is atop the stack
- [ ] 2.3 Add `toggle_live_refresh()` and expose current state for screens to read

## 3. Polling on kanban

- [ ] 3.1 In `KanbanScreen`, start a `set_interval(~1s)` timer on mount that, when `live_refresh` and not foreground-busy, calls `client.has_changed()` and only calls `reload()` when it returns true
- [ ] 3.2 Skip ticks when the screen is not the active/top screen or when foreground-busy
- [ ] 3.3 Show `● live` / `○ paused` in the kanban title; update it on toggle and on reload
- [ ] 3.4 Bind `p` to toggle live refresh; keep `r` as a forced immediate reload that works in both live and paused states

## 4. Polling on dashboard

- [ ] 4.1 Mirror the timer logic on `DashboardScreen`, gating `list_changes()` + `list_specs()` behind `has_changed()`
- [ ] 4.2 Skip ticks when foreground-busy or not the top screen
- [ ] 4.3 Show the live/paused indicator in the dashboard title; bind `p` and keep `r`

## 5. Editor/modal race safety

- [ ] 5.1 Confirm the foreground-busy check suspends polling for the full `$EDITOR` session in `DetailScreen.action_edit` (via `app.suspend()`) and resumes only after the editor exits
- [ ] 5.2 Confirm modal screens (confirm, new-change, palette) suppress polling ticks while atop the stack

## 6. Verification

- [ ] 6.1 Manual: open kanban, flip a task checkbox in another window, confirm the card moves to the matching column within ~1s with no keypress
- [ ] 6.2 Manual: open dashboard, add/remove a change externally, confirm counts and listings update within the polling interval
- [ ] 6.3 Manual: press `p` and confirm the indicator switches to paused and ticks stop; press `p` again to resume
- [ ] 6.4 Manual: while paused, press `r` and confirm an immediate forced reload
- [ ] 6.5 Manual: invoke `e` to edit an artifact and confirm no poll fires mid-edit and the view reloads cleanly after the editor exits
- [ ] 6.6 Run `openspec validate add-live-kanban` and resolve any reported issues
- [ ] 6.7 Commit on a `feat/live-kanban` branch with Conventional Commit messages and open a PR referencing the change
