## 1. Versioning & metadata config

- [x] 1.1 Add `[tool.commitizen]` to `pyproject.toml`: `name = "cz_conventional_commits"`, `version = "0.1.0"`, `version_provider = "pep621"` (task said "pyproject" but that is not a valid commitizen provider; `pep621` reads the PEP 621 `[project] version` field), `version_scheme = "semver"`, `tag_format = "v$version"`, `update_changelog_on_bump = true`, `changelog_incremental = true`
- [x] 1.2 Fix `[project.urls] Homepage` to `https://github.com/mrn-dk/openspec-ui`; add `Repository` and `Issues` URLs pointing at the same repo
- [x] 1.3 Verify `cz version` reads `0.1.0` from `pyproject.toml` and `cz bump --dry-run` reasons over the commit log without error

## 2. README: disclaimer & release docs

- [x] 2.1 Add an "Unofficial" banner near the top of README stating the project is not affiliated with or endorsed by Fission-AI/OpenSpec
- [x] 2.2 Add a "Releases" section documenting the automated ritual: conventional commits merge to main → CI bumps version + changelog → CI tags `v<version>` → CI publishes to PyPI; maintainers do not edit the version field by hand
- [x] 2.3 Add a "Trusted publisher setup (one-time)" note documenting the manual pypi.org registration step (repo `mrn-dk/openspec-ui`, workflow `release.yml`, environment `pypi`) so it's not a hidden gotcha

## 3. CI workflow: build-check on PR

- [x] 3.1 Create `.github/workflows/ci.yml` triggering on `pull_request` and `push` to `main`, on a Linux runner with a pinned recent `uv`
- [x] 3.2 Add a build-check job: `uv build`, then assert `dist/*.whl` and `dist/*.tar.gz` exist
- [x] 3.3 In the build-check job, install the built wheel into a fresh venv and run `python -c "import openspec_ui; from openspec_ui.main import main; assert callable(main)"` to catch packaging/entry-point regressions

## 4. Release workflow: bump job

- [x] 4.1 Create `.github/workflows/release.yml` with a `bump` job triggered `on: push` to `main`, on a Linux runner with a pinned recent `uv` and `commitizen` installed
- [x] 4.2 In the `bump` job, set `permissions: contents: write` and run `cz bump --yes --changelog`
- [x] 4.3 In the `bump` job, push the bump commit and the `v<version>` tag back to the repo — *implemented; resolved live: design Open Question #1 confirmed real (default GITHUB_TOKEN tag push does NOT trigger a separate workflow run), so publish was restructured to `needs: bump` in the same run instead of a separate tag-trigger job; v0.2.0 bump commit + tag pushed successfully in run 30756728386*
- [x] 4.4 Ensure pure `chore:`/`docs:`-only pushes to main produce no tag (commitizen determines no increment) — *implemented (the bump job's `Check whether a tag was created` step gates the push on a real tag, so no-increment runs push nothing and `publish` is skipped via `needs.bump.outputs.tagged`)*

## 5. Release workflow: publish job

- [x] 5.1 Add a `publish` job to `release.yml` triggered `on: push` of `v*` tags, on a Linux runner with a pinned recent `uv`
- [x] 5.2 Set the `publish` job `permissions: id-token: write, contents: read` (OIDC trusted publishing; no PyPI token secret)
- [x] 5.3 In the `publish` job, run `uv build` then `uv publish` (uv publish speaks OIDC when `id-token: write` is granted)
- [x] 5.4 Confirm the publish job uses an environment named to match the PyPI trusted-publisher registration (e.g. `pypi`); align with whatever was registered — *uses `environment: pypi`; final confirmation is the live step 6.1/6.5*

## 6. Bootstrap & verification

- [x] 6.1 Confirm the trusted-publisher registration on pypi.org is in place for `mrn-dk/openspec-ui` + workflow `release.yml` + the chosen environment (manual web step, documented in README) — *confirmed by user; publish job authenticated via OIDC successfully*
- [x] 6.2 Bootstrap the first tag: either push `v0.1.0` manually or confirm the first `release.yml` bump run creates it from `0.1.0`; pick whichever yields a clean first release — *confirmed: `cz bump` with no prior tag uses the `0.1.0` baseline from pyproject and creates `v0.2.0` directly; no manual seed needed*
- [x] 6.3 Merge the change to `main` on a `feat/release-pipeline` branch; observe `ci.yml` build-check passes — *merged via PR #4; ci.yml build-check passed (run 30756707770)*
- [x] 6.4 Observe `release.yml` bump job runs on the merge and creates/commits the version bump + changelog + `v<version>` tag — *observed: bump job created commit `bump: version 0.1.0 → 0.2.0` + tag `v0.2.0` (run 30756728386)*
- [x] 6.5 Observe the `publish` job runs on the tag push and uploads to PyPI; verify the version appears on pypi.org/project/openspec-ui — *observed: `uv publish` uploaded `openspec_ui-0.2.0-py3-none-any.whl` + `.tar.gz`; pypi.org/pypi/openspec-ui/json reports latest `0.2.0`*
- [x] 6.6 Verify `uvx openspec-ui` installs and runs against an unrelated repo containing an `openspec/` root (the documented install line now works) — *verified: `uvx openspec-ui` in `/home/mrn/dev/repos/latigo` launched the TUI against that repo's openspec root (6 specs rendered)*
- [x] 6.7 Verify the PyPI page shows the corrected Homepage URL and the unofficial disclaimer text — *verified: project_urls Homepage=`https://github.com/mrn-dk/openspec-ui`; summary begins "An unofficial, community-built…"*
- [x] 6.8 Run `openspec validate add-release-pipeline` and resolve any reported issues
