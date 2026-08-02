## Why

The README's install line is `uvx openspec-ui`, but the package is not on PyPI
(404), so that command fails today. There is no CI of any kind in the repo and
versioning is a static `0.1.0` with no release ritual. To make the TUI runnable
on *other* repos via the documented one-liner, the project needs an automated
release pipeline that turns conventional commits into published semver releases
on PyPI with no manual version bumping.

## What Changes

- Adopt **commitizen** as the version authority: a `[tool.commitizen]` config in
  `pyproject.toml` using the conventional-commits ruleset and the `pyproject`
  version provider, so `cz bump` computes the next semver from the commit log and
  updates `version` in `pyproject.toml`.
- Add a **CI workflow** (`.github/workflows/ci.yml`) that runs on PRs/pushes to
  main: build the wheel+sdist via `uv build` and assert the package imports, so
  packaging breaks never reach a release.
- Add a **release workflow** (`.github/workflows/release.yml`) with two jobs:
  1. *bump* — on merge to `main`, run `cz bump --yes --changelog`, commit the
     version bump + updated `CHANGELOG.md`, create and push a `v<version>` tag.
     Releases fire automatically on every qualifying conventional commit
     (`feat:`/`fix:`/etc.); pure `chore:`/`docs:` commits produce no release.
  2. *publish* — triggered by the tag push, builds the wheel+sdist and uploads to
     PyPI using **trusted publishing (OIDC)** — no stored API tokens.
- Fix the stale `[project.urls] Homepage` to point at this repo
  (`https://github.com/mrn-dk/openspec-ui`) rather than the upstream OpenSpec org.
- Add an explicit **"Unofficial — not affiliated with Fission-AI/OpenSpec"**
  disclaimer to the README and to the PyPI project metadata (`description` /
  a `README` note), so no one mistakes this fan project for an official one.
- Document the **release ritual** in the README: conventional commits land on
  main → CI bumps → CI tags → CI publishes. Maintainers never touch versions by
  hand.

## Capabilities

### New Capabilities
- `release-pipeline`: automated, conventional-commit-driven release process that
  builds, version-bumps, tags, and publishes the package to PyPI from CI.

### Modified Capabilities
<!-- None: this is project tooling, not a change to the openspec-tui runtime behavior. -->

## Impact

- **Config**: `pyproject.toml` gains `[tool.commitizen]` and a corrected
  `Homepage` URL; `CHANGELOG.md` is introduced and maintained by `cz`.
- **CI**: new `.github/workflows/ci.yml` (build-check) and
  `.github/workflows/release.yml` (bump + publish). Requires a one-time
  **trusted-publisher** registration on pypi.org mapping this repo +
  the `release.yml` workflow — a manual web step outside the repo (documented in
  the README / design).
- **Docs**: README gains the unofficial disclaimer and the release-ritual
  explanation; the install line stays `uvx openspec-ui` and becomes truthful.
- **Dependencies**: no runtime dependency changes. `commitizen` is a dev/CI tool,
  not a package runtime dependency; it runs in CI (and optionally locally).
- **Risk**: automated releases on every `feat:` merge is aggressive for an alpha;
  mitigated by commitizen only releasing on change-bearing conventional types,
  and by the build-check job gating merges that break packaging.
