## Why

The kanban and dashboard only update when the user manually presses `r`. Today an
agent (or a human in another window) can flip task checkboxes in `tasks.md`, but the
open TUI never reflects it until someone asks. The result is a "frozen" view that
fails at the one thing a kanban is for: showing where work stands *right now*. This
becomes acute when running an agent alongside the TUI — the whole point of keeping
the dashboard open is to watch the agent's progress, not to keep pressing refresh.

## What Changes

- The kanban view SHALL periodically re-read state from disk and re-render, so cards
  drift between columns as their task progress changes while the view is open.
- The dashboard view SHALL refresh on the same cadence, keeping change/spec counts and
  progress bars current without a manual keypress.
- Refresh SHALL be cheap: between actual file changes the polling cost SHALL be near
  zero, so a 1s cadence does not spawn a subprocess on every tick.
- Polling SHALL pause while the user is editing in `$EDITOR` or interacting with a
  modal/suspended screen, so live refresh never races a half-saved file or fights a
  foreground operation.
- The user SHALL be able to pause and resume live refresh (e.g. while an agent is
  mid-commit, or to silence churn), with a visible indicator of the live/paused state.
- Manual refresh (`r`) SHALL remain available and SHALL force an immediate reload
  regardless of the live state.

## Capabilities

### New Capabilities
<!-- None: this extends an existing capability rather than introducing a new one. -->

### Modified Capabilities
- `openspec-tui`: add live-refresh behavior to the kanban and dashboard views so they
  reflect external changes (agent edits, edits in another window) without a manual
  refresh, while preserving the thin-client invariant and avoiding races with the
  in-app editor.

## Impact

- **Code**: `openspec_ui/screens/kanban.py` and `openspec_ui/screens/dashboard.py`
  gain a poll timer and pause guard; `openspec_ui/app.py` may carry shared live-state
  policy so the indicator stays consistent across screens. `openspec_ui/client.py`
  gains a cheap "has anything changed?" probe (file mtime check) used to gate the
  expensive `openspec list --json` call.
- **Thin-client invariant**: unchanged. Polling re-reads from disk/CLI exactly as
  `reload()` already does; no new owned state. The pause/mode flag is ephemeral
  UI state, not persisted project state.
- **Dependencies**: none new (Textual's `set_interval`/timers suffice).
- **Risk**: polling subprocess cost on large roots, and the editor-race edge case;
  both are addressed by mtime-gating and pause-while-suspended respectively.
