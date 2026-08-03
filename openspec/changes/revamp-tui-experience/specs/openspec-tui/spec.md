## ADDED Requirements

### Requirement: Presentation follows the terminal's theme

The application SHALL derive every colour it renders from the active terminal-interface theme's semantic roles (surface, panel, accent, success, warning, muted text) rather than from hard-coded colour values, SHALL NOT ship or define a palette of its own, and SHALL NOT persist a theme preference anywhere. The interface SHALL remain legible under both light and dark themes, including themes that render using the terminal's own ANSI palette.

#### Scenario: Legible under a light theme

- **WHEN** the application is displayed under a light theme
- **THEN** all text, borders, badges, and progress indicators SHALL remain legible against their backgrounds, with no element rendered in a colour that assumes a dark background

#### Scenario: Legible under a terminal-palette theme

- **WHEN** the application is displayed under a theme that maps colours to the terminal's own ANSI palette
- **THEN** the interface SHALL render without missing or invisible elements, because no styling depends on a colour value the theme does not define

#### Scenario: No theme state written

- **WHEN** the user changes the active theme during a session and then quits and relaunches the application
- **THEN** the application SHALL start under its default theme, having written no theme preference to disk

### Requirement: Pipeline stage is identified by colour

The application SHALL assign each pipeline stage a distinct semantic colour and SHALL apply that same colour to every representation of that stage — kanban column heading, change card accent, and dashboard stage badge — so the stage of a change is identifiable without reading its text.

#### Scenario: Consistent stage colour across views

- **WHEN** a change is displayed in both the dashboard and the kanban view
- **THEN** its stage badge in the dashboard and its card accent and column heading in the kanban view SHALL use the same stage colour

#### Scenario: Stages are visually distinguishable

- **WHEN** the kanban view is displayed with changes in more than one stage
- **THEN** each stage's column heading SHALL be rendered in a colour distinct from the other stages' headings

### Requirement: Transient feedback via notifications

The application SHALL report transient outcomes — a cancelled edit, an editor fallback, a completed reload, a failed operation — as dismissible notifications rendered outside the content area, and SHALL NOT convey them by overwriting a screen's title or by ringing the terminal bell.

#### Scenario: Cancelled edit reported

- **WHEN** the user cancels the edit confirmation
- **THEN** the application SHALL show a notification stating the edit was cancelled
- **AND** the screen's title SHALL continue to show the change being viewed

#### Scenario: Failure reported

- **WHEN** an operation fails (for example the openspec CLI returns an error)
- **THEN** the application SHALL show a notification carrying the error message, styled to indicate failure
- **AND** the application SHALL remain usable rather than exiting

### Requirement: Non-blocking reads with loading indication

The application SHALL perform reads that invoke the openspec CLI without blocking user input, and SHALL display a loading indicator on the affected view while such a read is in flight.

#### Scenario: Interface stays responsive during a slow read

- **WHEN** a view triggers a read that takes noticeable time to return
- **THEN** the application SHALL continue to accept and process key presses while the read is in progress
- **AND** SHALL display a loading indicator on the view awaiting data

#### Scenario: Indicator cleared on completion

- **WHEN** an in-flight read completes, whether successfully or with an error
- **THEN** the application SHALL remove the loading indicator and render either the loaded content or the error

### Requirement: Discoverable key bindings

The application SHALL provide a help view, reachable by a documented key from any screen, that lists the key bindings active on the current screen with a description of each.

#### Scenario: Opening help

- **WHEN** the user presses the help key on any screen
- **THEN** the application SHALL display the key bindings available on that screen, each with its description

#### Scenario: Help reflects the current screen

- **WHEN** the user opens help on a screen with screen-specific bindings
- **THEN** the listed bindings SHALL include that screen's bindings, not only the application-wide ones

### Requirement: Fuzzy command palette

The application SHALL provide a command palette that filters available commands by fuzzy matching against typed text, SHALL list its commands when opened with no text typed, and SHALL offer navigation to a specific change or spec by name in addition to its global actions.

#### Scenario: Filtering commands by typing

- **WHEN** the user opens the command palette and types characters
- **THEN** the palette SHALL show only commands matching the typed text, ranked by match quality

#### Scenario: Jumping to a change by name

- **WHEN** the user opens the command palette and types part of an existing change's name
- **THEN** the palette SHALL offer a command that opens that change's detail view
- **AND** selecting it SHALL open that change

#### Scenario: Discovery with no input

- **WHEN** the user opens the command palette and has typed nothing
- **THEN** the palette SHALL list the available commands rather than an empty result

### Requirement: Spec detail browser

The application SHALL provide a detail view for a specification, opened by selecting a spec, that displays the spec's overview and each of its requirements, and that allows the user to expand a requirement to read its scenarios.

#### Scenario: Opening a spec

- **WHEN** the user selects a spec in the dashboard
- **THEN** the application SHALL open a detail view showing that spec's overview and the text of each of its requirements

#### Scenario: Expanding a requirement

- **WHEN** the user expands a requirement in the spec detail view
- **THEN** the application SHALL display that requirement's scenarios
- **AND** collapsing it SHALL hide them again

#### Scenario: Spec with no requirements

- **WHEN** the user opens a spec that declares no requirements
- **THEN** the application SHALL render an empty state saying so, without erroring

### Requirement: Task checklist view

The application SHALL provide, within a change's detail view, a read-only checklist rendering of that change's `tasks.md` showing its sections, its individual tasks with their completed state, and each section's completed/total count. The view SHALL NOT allow tasks to be toggled from within the application; task edits SHALL continue to go through the external editor.

#### Scenario: Tasks rendered as a checklist

- **WHEN** the user views the tasks pane of a change whose `tasks.md` contains sections of checkbox items
- **THEN** the application SHALL display each section with its heading and completed/total count
- **AND** SHALL display each task with an indicator of whether it is completed

#### Scenario: Tasks pane is read-only

- **WHEN** the user attempts to toggle a task's completed state from the tasks pane
- **THEN** the application SHALL NOT modify `tasks.md`

#### Scenario: Change without tasks

- **WHEN** the user views the tasks pane of a change that has no `tasks.md`
- **THEN** the application SHALL render an empty state indicating no tasks are defined, without erroring

### Requirement: Filtering changes and specs

The application SHALL let the user narrow the changes and specs visible in the dashboard, kanban and spec listings by typing a filter, matching entries whose name contains the typed text, and SHALL let the user clear the filter and restore the full listing.

#### Scenario: Narrowing a listing

- **WHEN** the user activates the filter and types text
- **THEN** the view SHALL display only the changes or specs whose names contain that text
- **AND** the remaining entries SHALL keep their stage grouping and progress information

#### Scenario: Clearing the filter

- **WHEN** the user clears or dismisses the filter
- **THEN** the view SHALL restore the full listing

#### Scenario: Filter matches nothing

- **WHEN** the typed filter matches no change or spec
- **THEN** the view SHALL render an empty state indicating nothing matched, without erroring

#### Scenario: Filter is not persisted

- **WHEN** the user filters a view and then relaunches the application
- **THEN** the view SHALL open unfiltered, the filter having been session-only state

## MODIFIED Requirements

### Requirement: Dashboard view of changes and specs

The application SHALL provide an interactive dashboard listing changes and specifications for the resolved root, grouped by status (draft, active, completed), with task progress indicators. Changes SHALL be presented in aligned columns — stage, name, progress, task count, last modified — so values in the same column line up across rows. The dashboard SHALL also present headline counts of specs and of changes per stage as a prominent summary. While the dashboard is open and live refresh is not paused, the view SHALL periodically re-read state from disk and re-render so counts and progress bars stay current without a manual keypress.

#### Scenario: Active changes shown with progress

- **WHEN** the dashboard is displayed and one or more active changes exist
- **THEN** each active change SHALL be listed with its name and a progress indicator reflecting completed/total tasks

#### Scenario: Change attributes align across rows

- **WHEN** the dashboard lists two or more changes whose names differ in length
- **THEN** each change attribute SHALL appear in the same column position on every row, so progress indicators and task counts line up vertically

#### Scenario: Headline counts shown

- **WHEN** the dashboard is displayed
- **THEN** it SHALL show the total number of specs and the number of changes in each stage as prominent figures

#### Scenario: Empty root

- **WHEN** the resolved root contains no changes and no specs
- **THEN** the dashboard SHALL render an empty state that tells the user no changes or specs exist, without erroring

#### Scenario: External change reflected while dashboard is open

- **WHEN** the dashboard is open and live refresh is active, and an external process modifies a change's tasks or adds/removes a change or spec
- **THEN** the dashboard SHALL, within its polling interval, re-read from disk and update counts, progress bars, and listings to match the current state, without any user keypress

### Requirement: Read-only artifact detail view

The application SHALL provide a detail view that renders the markdown artifacts of a change or spec (`proposal.md`, `design.md`, `specs/**`, `tasks.md`) read-only, preserving monospace and ASCII diagram formatting. Rendered artifacts SHALL be independently scrollable and SHALL offer a navigable table of contents of the artifact's headings. When an artifact group resolves to more than one file, each file SHALL be presented in its own selectable tab rather than concatenated into a single view.

#### Scenario: Rendered markdown preserves formatting

- **WHEN** the user opens a change's detail view for an artifact containing ASCII box diagrams or code blocks
- **THEN** the rendered view SHALL preserve the monospace alignment of that content so diagrams remain legible

#### Scenario: Switching between artifacts of a change

- **WHEN** the user is viewing a change's detail view
- **THEN** the application SHALL let the user switch between that change's artifacts (proposal, design, specs, tasks)

#### Scenario: Navigating a long artifact

- **WHEN** the user views an artifact longer than the viewport
- **THEN** the application SHALL let the user scroll the artifact
- **AND** SHALL offer a table of contents of its headings that jumps to the selected heading

#### Scenario: Artifact group with several files

- **WHEN** the user opens an artifact group that resolves to more than one file (for example a change's delta specs)
- **THEN** each file SHALL be selectable in its own tab, labelled with that file's name
- **AND** the selected file SHALL be rendered with the same markdown formatting as a single-file artifact

### Requirement: Live refresh with pause and indicator

The application SHALL periodically refresh open views (kanban and dashboard) from disk while live refresh is active, SHALL let the user pause and resume live refresh, and SHALL display a visible indicator of whether live refresh is currently active or paused. The indicator SHALL live in a persistent status area that also shows the resolved openspec root, and SHALL NOT be rendered into a screen title that other messages overwrite.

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

#### Scenario: Indicator survives transient messages

- **WHEN** the application reports a transient message while live refresh is active
- **THEN** the live-refresh indicator and the resolved root SHALL remain visible in the status area
