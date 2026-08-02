# openspec-tui Specification

## Purpose

An interactive, keyboard-driven terminal interface for visualizing the current state of an `openspec/` root and for editing or creating specifications, launched as a single command.

## Requirements

### Requirement: Launchable as a single command

The application SHALL be launchable as a single console command (`openspec-ui`) with no arguments required for default operation, and SHALL be installable and runnable via `uvx openspec-ui` without a project checkout.

#### Scenario: Launch with uvx

- **WHEN** a user runs `uvx openspec-ui` in a directory containing an `openspec/` root (or any subdirectory of one)
- **THEN** the application SHALL resolve the nearest `openspec/` root and open the interactive interface against it
- **AND** the application SHALL NOT require the user to clone a repository or set up a project

#### Scenario: No openspec root found

- **WHEN** the application is launched in a directory with no enclosing `openspec/` root
- **THEN** the application SHALL display a clear error message and exit non-zero

### Requirement: Dashboard view of changes and specs

The application SHALL provide an interactive dashboard listing changes and specifications for the resolved root, grouped by status (draft, active, completed), with task progress indicators. While the dashboard is open and live refresh is not paused, the view SHALL periodically re-read state from disk and re-render so counts and progress bars stay current without a manual keypress.

#### Scenario: Active changes shown with progress

- **WHEN** the dashboard is displayed and one or more active changes exist
- **THEN** each active change SHALL be listed with its name and a progress indicator reflecting completed/total tasks

#### Scenario: Empty root

- **WHEN** the resolved root contains no changes and no specs
- **THEN** the dashboard SHALL render an empty state that tells the user no changes or specs exist, without erroring

#### Scenario: External change reflected while dashboard is open

- **WHEN** the dashboard is open and live refresh is active, and an external process modifies a change's tasks or adds/removes a change or spec
- **THEN** the dashboard SHALL, within its polling interval, re-read from disk and update counts, progress bars, and listings to match the current state, without any user keypress

### Requirement: Kanban pipeline view of changes

The application SHALL provide a kanban-style pipeline view that arranges changes into columns by pipeline stage, so the user can see the distribution of work at a glance. While the kanban view is open and live refresh is not paused, the view SHALL periodically re-read state from disk and re-render so that cards move between columns as their task progress changes, without requiring the user to press a key.

#### Scenario: Changes distributed across stages

- **WHEN** the kanban view is displayed and changes exist at various stages
- **THEN** each change SHALL appear as a card in the column matching its current stage

#### Scenario: Navigating and inspecting a card

- **WHEN** the user selects a change card in the kanban view
- **THEN** the application SHALL allow the user to open that change's detail view

#### Scenario: External change reflected while view is open

- **WHEN** the kanban view is open and live refresh is active, and an external process (e.g. an agent or editor in another window) modifies a change's tasks so its completed-task count changes
- **THEN** the kanban view SHALL, within its polling interval, re-read from disk and move the affected card to the column matching the new stage, without any user keypress

#### Scenario: Polling cost between changes

- **WHEN** the kanban view is open and live refresh is active, and no file under the `openspec/` root has changed since the last poll
- **THEN** the application SHALL NOT spawn the `openspec` CLI subprocess on that poll tick, instead gating the expensive re-read on a cheap change probe

### Requirement: Read-only artifact detail view

The application SHALL provide a detail view that renders the markdown artifacts of a change or spec (`proposal.md`, `design.md`, `specs/**`, `tasks.md`) read-only, preserving monospace and ASCII diagram formatting.

#### Scenario: Rendered markdown preserves formatting

- **WHEN** the user opens a change's detail view for an artifact containing ASCII box diagrams or code blocks
- **THEN** the rendered view SHALL preserve the monospace alignment of that content so diagrams remain legible

#### Scenario: Switching between artifacts of a change

- **WHEN** the user is viewing a change's detail view
- **THEN** the application SHALL let the user switch between that change's artifacts (proposal, design, specs, tasks)

### Requirement: Edit artifacts via external editor

The application SHALL allow the user to edit a change or spec artifact by launching the user's `$EDITOR` on the artifact's file, and SHALL re-read and re-render the artifact after the editor exits.

#### Scenario: Edit with configured editor

- **WHEN** the user invokes the edit action on an artifact and `$EDITOR` is set
- **THEN** the application SHALL launch that editor on the artifact's file
- **AND** after the editor exits, the application SHALL reload the artifact from disk and refresh the current view

#### Scenario: Editor not configured

- **WHEN** the user invokes the edit action and `$EDITOR` is not set
- **THEN** the application SHALL fall back to a default editor and inform the user which editor was used

### Requirement: Create a new change

The application SHALL allow the user to create a new change by invoking the openspec CLI's change-creation command, prompting for the new change's name.

#### Scenario: Successful creation

- **WHEN** the user invokes the create-change action and provides a valid kebab-case name that does not already exist
- **THEN** the application SHALL create the change via the openspec CLI and refresh its view to show the new change

#### Scenario: Name already exists

- **WHEN** the user provides a change name that already exists in the resolved root
- **THEN** the application SHALL display an error and SHALL NOT overwrite the existing change

### Requirement: Thin client with no owned state

The application SHALL NOT persist or own any state of its own. All reads SHALL come from the openspec CLI's `--json` output and direct file reads under the `openspec/` root; all mutations SHALL be delegated to the openspec CLI or to `$EDITOR`.

#### Scenario: Reflects external changes on refresh

- **WHEN** the `openspec/` root is modified by an external process (e.g. an agent creating artifacts) while the application is open
- **THEN** a refresh SHALL re-read from disk and reflect the current state, without relying on any cached or owned copy

#### Scenario: No state written outside openspec root

- **WHEN** the user views, edits, or creates changes through the application
- **THEN** the application SHALL NOT write any state of its own anywhere except by invoking the openspec CLI or `$EDITOR` on files within the `openspec/` root

### Requirement: Live refresh with pause and indicator

The application SHALL periodically refresh open views (kanban and dashboard) from disk while live refresh is active, SHALL let the user pause and resume live refresh, and SHALL display a visible indicator of whether live refresh is currently active or paused.

#### Scenario: Live refresh on by default

- **WHEN** the user opens the kanban or dashboard view
- **THEN** live refresh SHALL be active by default, periodically reloading the view from disk

#### Scenario: User pauses live refresh

- **WHEN** the user invokes the pause-live-refresh action
- **THEN** the application SHALL stop periodic reloading and SHALL display an indicator that live refresh is paused

#### Scenario: User resumes live refresh

- **WHEN** the user invokes the resume-live-refresh action while paused
- **THEN** the application SHALL resume periodic reloading and SHALL display an indicator that live refresh is active

#### Scenario: Manual refresh always available

- **WHEN** the user presses the manual refresh key while live refresh is either active or paused
- **THEN** the application SHALL immediately reload the current view from disk

### Requirement: Polling pauses during foreground edits

The application SHALL NOT poll for external changes while the user is editing in `$EDITOR` or while a modal/suspended screen is in the foreground, so live refresh never reads a half-saved file or competes with a foreground operation.

#### Scenario: Editing an artifact suspends polling

- **WHEN** the user invokes the edit action and the application suspends into `$EDITOR`
- **THEN** the application SHALL pause live refresh for the duration of the editor session and SHALL resume it only after the editor exits and the view reloads

#### Scenario: Modal screen suspends polling

- **WHEN** a modal or suspended screen is in the foreground
- **THEN** the application SHALL skip polling ticks until that screen is dismissed
