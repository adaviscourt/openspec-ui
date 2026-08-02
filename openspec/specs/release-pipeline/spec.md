# release-pipeline Specification

## Purpose

Automates the release of the `openspec-ui` package: conventional commits merged to
`main` produce a semver bump, a git tag, and a PyPI publish — all from CI, with no
manual version editing. Decoupled from the TUI's runtime behavior; this governs
project tooling only.

## Requirements

### Requirement: Version derived from conventional commits via commitizen

The project SHALL use commitizen with the conventional-commits ruleset as the
single source of truth for the package version. The version SHALL live in
`pyproject.toml` and SHALL be advanced by `cz bump` based on the commit history,
not edited by hand.

#### Scenario: feat bump

- **WHEN** a commit with type `feat:` (or a `!` breaking marker) is released
- **THEN** `cz bump` SHALL advance the version per semver (`feat:` → minor,
  breaking → major) and update `version` in `pyproject.toml`

#### Scenario: chore produces no release

- **WHEN** the only commits since the last tag are `chore:` or `docs:`
- **THEN** `cz bump` SHALL determine there is no version increment and SHALL NOT
  create a release tag

#### Scenario: version provider is pyproject

- **WHEN** `cz bump` computes a new version
- **THEN** it SHALL write the version into `pyproject.toml` (the `pyproject`
  version provider), keeping a single version location

### Requirement: Build verification on pull requests

The CI SHALL build the package on every pull request and push to `main` and SHALL
fail if the wheel or sdist cannot be produced or the package cannot be imported,
so packaging regressions never reach a release.

#### Scenario: broken packaging blocks merge

- **WHEN** a pull request introduces a change that breaks `uv build` or makes the
  built package fail to import
- **THEN** the CI build-check job SHALL fail and the pull request SHALL be blocked

#### Scenario: healthy build passes

- **WHEN** a pull request produces a wheel and sdist and the package imports
  cleanly
- **THEN** the CI build-check job SHALL pass

### Requirement: Automated release on merge to main

CI SHALL, on every merge/push to `main`, run commitizen to determine the next
version. When a release is warranted, CI SHALL commit the version bump, update the
changelog, create a `v<version>` tag, and push it.

#### Scenario: feat merge releases

- **WHEN** a push to `main` includes a `feat:` commit since the last tag
- **THEN** the release workflow SHALL run `cz bump`, commit the bumped version and
  updated changelog, create a `v<version>` tag, and push the tag

#### Scenario: chore-only merge does not release

- **WHEN** a push to `main` contains only non-change-bearing commits since the
  last tag
- **THEN** the release workflow SHALL NOT create a tag or publish

### Requirement: Publish to PyPI on tag via trusted publishing

When a `v<version>` tag is pushed, CI SHALL build the wheel and sdist and SHALL
publish them to PyPI using trusted publishing (OIDC), with no stored API token.

#### Scenario: tag triggers publish

- **WHEN** a `v<version>` tag is pushed
- **THEN** the publish job SHALL build the artifacts with `uv build` and upload
  them to PyPI using the configured trusted publisher

#### Scenario: no PyPI token stored in the repo

- **WHEN** the publish job runs
- **THEN** it SHALL authenticate to PyPI via OIDC trusted publishing and SHALL
  NOT rely on any PyPI API token stored as a repository secret

### Requirement: Unofficial status and correct project metadata

The project metadata and README SHALL make clear that this is an unofficial,
community tool not affiliated with Fission-AI/OpenSpec, and the package URL SHALL
point at this repository.

#### Scenario: homepage points at this repo

- **WHEN** the package is published to PyPI
- **THEN** the project homepage URL SHALL be `https://github.com/mrn-dk/openspec-ui`

#### Scenario: unofficial disclaimer present

- **WHEN** a user reads the README or the PyPI project page
- **THEN** they SHALL see an explicit statement that the project is unofficial
  and not affiliated with or endorsed by Fission-AI/OpenSpec

### Requirement: Documented release ritual

The README SHALL document that releases are automated: conventional commits merge
to main, CI bumps the version, CI tags, CI publishes. Maintainers SHALL NOT edit
the version field by hand.

#### Scenario: maintainer reads the release docs

- **WHEN** a maintainer opens the README to learn how to release
- **THEN** they SHALL find that releases are triggered by conventional commits
  merged to main and that no manual version bump or tag is required
