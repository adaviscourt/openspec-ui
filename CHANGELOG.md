## v0.5.0 (2026-08-03)

### Feat

- merge tui-experience — test suite, screenshots, README focus (#14)

## v0.4.0 (2026-08-03)

### Feat

- **tui**: revamp the TUI experience (#11)

## v0.3.0 (2026-08-02)

### Feat

- **tui**: live-refreshing kanban and dashboard

## v0.2.1 (2026-08-02)

### Fix

- **release**: tolerate NO_COMMITS_TO_BUMP on chore/docs-only pushes

## v0.2.0 (2026-08-02)

### Feat

- add release pipeline (commitizen + trusted-publish CD)
- confirm before opening $EDITOR from detail view
- render artifact detail view as markdown
- implement openspec-ui Textual TUI dashboard, kanban, detail, editor
- propose add-tui-dashboard change (proposal, specs, design, tasks)

### Fix

- **release**: set git identity before cz bump and chain publish to bump
- dismiss new-change modal directly instead of via set_timer
- dashboard uses event.list_view and auto-focuses/Highlights first change
