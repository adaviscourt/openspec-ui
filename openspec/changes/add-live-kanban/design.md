## Context

Today the dashboard and kanban refresh only on explicit user action (`r`) or on
entry. `DashboardScreen.reload()` and `KanbanScreen.reload()` already re-derive
everything from disk/CLI and re-render — they are idempotent and side-effect free,
just rarely invoked. See `proposal.md` for why a static view fails the "watch an
agent work alongside the TUI" use case.

The thin-client invariant (see `openspec/specs/openspec-tui/spec.md`) forbids the
app from owning state; this change respects it by reusing the existing read paths
on a timer, and by keeping the only new state — the live/paused flag — as ephemeral
UI state, never persisted.

## Goals / Non-Goals

**Goals:**
- Make open kanban/dashboard views reflect external edits (agent, editor in another
  window) within a short interval, with no user keypress.
- Keep the per-tick cost near zero when nothing has changed, so a 1s cadence is
  affordable on roots with many changes.
- Never let polling race a foreground `$EDITOR` session or fight a modal screen.
- Preserve the manual-refresh key and the thin-client invariant.

**Non-Goals:**
- Spawning, steering, or otherwise orchestrating an agent. The agent runs elsewhere;
  the TUI only observes. (That was explored and deferred — see Open Questions.)
- Pushing changes upstream into the `openspec` CLI. We consume existing reads only.
- Live-refreshing the detail (artifact) view. It re-reads on entry and on `r`; adding
  polling there risks racing the in-app editor and adds little value for the stated
  use case. Left to a future change if wanted.
- Cross-process change notifications (inotify/watchman). Polling is portable and
  sufficient; filesystem events would be a later optimization.

## Decisions

### Decision 1: Poll on a timer, gated by a cheap mtime probe (do not shell out every tick)

`openspec list --json` parses every change's `tasks.md` and is not free. Spawning
node every second on a 20-change root is wasteful and visibly spins the fan. Instead
each tick does a cheap `os.stat` (mtime) over the set of files that determine card
position — primarily each change's `tasks.md` plus the change directory listings —
and only invokes `openspec list`/`list --specs` when an mtime actually moved.

```
   every ~1s tick:
     stat all <root>/openspec/changes/*/tasks.md  (+ change dir mtime for add/remove)
       └─ any mtime newer than last-seen? ──▶ reload()  (shells out, re-renders)
       └─ else                                ──▶ do nothing
```

**Rationale:** the agent flips one checkbox at a time, so mtime moves are the real
signal; ticks between edits are pure overhead and this drops them to a handful of
`stat` calls. **Alternative considered:** shell out every tick (simple, but costly
and noisy); use inotify/watchman (push-based, zero idle cost, but adds a native
dependency and platform portability work — overkill for a viewer).

### Decision 2: Default cadence ~1s, mtime-gated; manual refresh remains `r`

A 1s tick feels live but costs nothing when idle thanks to the mtime gate. Manual
`r` is kept verbatim and forces an immediate reload even when paused, so a paused
view is never stuck unable to refresh.

### Decision 3: Pause policy is "no polling while a foreground operation is active"

Polling is skipped whenever any of:
- the app is suspended into `$EDITOR` (`app.suspend()` context is active),
- a modal screen (confirm, new-change, palette) is atop the stack,
- the current screen lacks a `reload` (e.g. we're on detail), or
- the user has explicitly paused live refresh.

This reuses Textual's existing screen-stack/suspend awareness; we don't invent a
separate "is-editing" flag. **Rationale:** the editor-race (reading a half-saved
`tasks.md`) is the one correctness edge, and "don't poll while suspended" closes it
without per-call guards. **Alternative:** guard only the specific file being edited
— narrower but fragile (the editor may touch other files, swap files, etc.).

### Decision 4: Live/paused state lives on the app, surfaced via the title bar

`OpenSpecUIApp` holds an ephemeral `live_refresh: bool` (default on) plus the
`last_seen_mtimes` cache used by the probe. Screens read the flag; the active
screen's title bar shows a `● live` / `○ paused` glyph so the state is always
visible without a dedicated widget. A single key (proposed: `p`) toggles pause
and is bound on both kanban and dashboard. **Rationale:** one source of truth for
both screens; ephemeral (not persisted) so it doesn't violate the thin-client rule.

### Decision 5: New client method `has_changed() -> bool` for the probe

`OpenSpecClient` gains `has_changed()` which stats the determining files and
compares against a cache it keeps. This keeps the file-system knowledge in the
client layer (where all other reads live) rather than in screens. `reload()`
paths continue to call `list_changes()`/`list_specs()` unchanged; the probe only
decides *whether* to call them.

## Risks / Trade-offs

- **mtime false negatives** (e.g. an editor that writes atomically via a temp file
  may update mtime on rename, which `stat` still catches) → mtime is robust for our
  purposes; if a tool mangles mtime, the manual `r` and pause/resume remain escape
  hatches.
- **Adding/removing changes** changes the set of files to probe → the probe also
  stats the `changes/` directory mtimes (a new subdir bumps parent mtime) so
  structural changes are detected without enumerating unknown children every tick.
- **Stale view while paused** → accepted; the manual refresh key covers it, and the
  indicator makes the paused state obvious.
- **Polling on a huge root** (hundreds of changes) → the mtime probe is O(n) `stat`
  calls per tick; for hundreds of changes this is still microseconds. If it ever
  matters, raise the cadence or switch to directory-mtime-only. Out of scope for now.
- **Two writers to tasks.md** (agent + user's editor in another window) → pre-existing
  risk, not introduced here; polling just reflects whoever wrote last.

## Migration Plan

1. Implement on a `feat/live-kanban` branch (per project conventional-branch rule).
2. Ship behind no flag — the feature is additive and defaults to the current
   behavior plus live updates; `r` and all existing flows are unchanged.
3. Manual verification: run `openspec-ui`, open kanban, flip a task in another
   window, confirm the card moves within ~1s. Then edit in-app (`e`) and confirm
   no polling churn / no half-render mid-edit.
4. Rollback: revert the commit; no data or persisted state to migrate.

## Open Questions

- **Should the detail (artifact) view also live-refresh?** Deferred — it re-reads
  on entry and on `r`, and live-refreshing rendered markdown risks racing the in-app
  editor. Can be a follow-up change if the watching-an-agent-edit use case demands it.
- **Exact key for pause/resume.** `p` is proposed (mnemonic, unused on kanban/dashboard
  today); confirm during implementation. Does not affect specs or approach.
