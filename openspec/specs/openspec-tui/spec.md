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

The application SHALL provide an interactive dashboard listing changes and specifications for the resolved root, grouped by status (draft, active, completed), with task progress indicators.

#### Scenario: Active changes shown with progress

- **WHEN** the dashboard is displayed and one or more active changes exist
- **THEN** each active change SHALL be listed with its name and a progress indicator reflecting completed/total tasks

#### Scenario: Empty root

- **WHEN** the resolved root contains no changes and no specs
- **THEN** the dashboard SHALL render an empty state that tells the user no changes or specs exist, without erroring

### Requirement: Kanban pipeline view of changes

The application SHALL provide a kanban-style pipeline view that arranges changes into columns by pipeline stage, so the user can see the distribution of work at a glance.

#### Scenario: Changes distributed across stages

- **WHEN** the kanban view is displayed and changes exist at various stages
- **THEN** each change SHALL appear as a card in the column matching its current stage

#### Scenario: Navigating and inspecting a card

- **WHEN** the user selects a change card in the kanban view
- **THEN** the application SHALL allow the user to open that change's detail view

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
