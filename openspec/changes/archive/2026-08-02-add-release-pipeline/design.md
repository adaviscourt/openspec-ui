## Context

The package builds cleanly with hatchling (`uv build` produces a wheel+sdist
today; the entry point `openspec-ui = openspec_ui.main:main` is already correct).
What's missing: any CI, any versioning ritual, a PyPI presence, and accurate
project metadata. See `proposal.md` for why and `specs/release-pipeline/spec.md`
for the behavior contract.

The project has **no test suite**, so "CI passes" cannot mean "tests pass"; the
CI gate is *build verification* instead (the package builds and imports). Adding
tests is a separate, deliberately excluded concern.

Two things live outside this repo and cannot be automated by it:
1. **Trusted-publisher registration on pypi.org** — a one-time manual web step:
   create the project, add the GitHub repo + workflow filename as a trusted
   publisher. The workflows assume this is done; the README must document it.
2. **The first manual tag** — commitizen can only bump *relative to an existing
   tag*. With no tags yet (`git tag` is empty), the very first release needs a
   seeded `v0.1.0` tag (or a `cz bump` run that creates it). See Open Questions.

## Goals / Non-Goals

**Goals:**
- `uvx openspec-ui` (the documented install) becomes truthful: every `feat:`/`fix:`
  merge to main produces a PyPI release with no human touching versions.
- A build-check gate stops packaging regressions at PR time.
- Trusted publishing (no secrets to leak/rotate).
- Honest, unofficial project metadata.

**Non-Goals:**
- Adding a test suite / test-running in CI (separate concern; build-check stands in).
- Publishing pre-releases / dev builds from non-main branches.
- Cross-platform testing matrices (single Linux runner; the TUI is POSIX-only per
  its classifiers anyway).
- A changelog rendered on a site — `CHANGELOG.md` in-repo is enough.
- Signing artifacts with GPG / Sigstore (provenance) — good practice, out of scope
  for the first cut; can be layered on later.

## Decisions

### Decision 1: commitizen as version authority, `pyproject` version provider

Add `[tool.commitizen]` to `pyproject.toml`:

```toml
[tool.commitizen]
name = "cz_conventional_commits"
version = "0.1.0"
version_provider = "pyproject"   # read+write [project] version in this file
version_scheme = "semver"
tag_format = "v$version"        # matches what the publish job listens for
update_changelog_on_bump = true
changelog_incremental = true
```

`version_provider = "pyproject"` keeps a single source of truth (the existing
`[project] version`); `cz bump` rewrites it. `tag_format = "v$version"` produces
`v0.2.0`, which the publish job matches with `on: push: tags: ['v*']`.

**Alternative considered:** `hatch-vcs` (derive version from a git tag at build
time). Rejected here because the user explicitly wants commitizen to drive bumps;
hatch-vcs would make the tag the input and bypass `cz bump`'s commit-log reasoning.
They can be combined later if a build-time version fallback is wanted, but two
version sources invites drift — keep one.

### Decision 2: two workflows, not one — `ci.yml` (PR gate) and `release.yml` (bump+publish)

```
   ┌─ ci.yml ────────────────────────────────┐
   │  on: pull_request, push to main         │
   │  job: build-check                       │
   │    uv build → assert wheel+sdist exist   │
   │    pip install dist/*.whl → python -c     │
   │       "import openspec_ui; main exists"   │
   └──────────────────────────────────────────┘
   ┌─ release.yml ────────────────────────────┐
   │  on: push to main                         │  ── the "X" trigger
   │  job: bump  (needs write to repo+tags)    │
   │    cz bump --yes --changelog               │
   │    push the bump commit + the v* tag       │
   │  ───────────────────────────────────────  │
   │  on: push of v* tags  (separate trigger)  │
   │  job: publish                              │
   │    uv build → twine upload (OIDC)         │
   │    permissions: id-token: write (trusted) │
   └──────────────────────────────────────────┘
```

Splitting the publish trigger off the tag push (rather than chaining it as a
dependent job in the bump workflow) keeps the publish job *re-runnable on any
tag*: if a publish fails and you re-tag, you don't need to re-run the bump.
**Alternative:** a single workflow with two jobs where `publish: needs: bump` and
`publish: if: startsWith(github.ref, 'refs/tags/v')`. Rejected because it couples
publish to bump's run and complicates re-runs on existing tags.

**Permissions:** the `bump` job needs `contents: write` (to push commits+tags).
The `publish` job needs `id-token: write` (OIDC) and `contents: read`. These are
per-job to stay minimal.

### Decision 3: trusted publishing (OIDC), no stored token

The `publish` job uses PyPI's trusted-publishing flow:

```yaml
permissions:
  id-token: write
  contents: read
steps:
  - uv build
  - name: Publish
    run: uv publish            # uv publish speaks OIDC when id-token: write
```

No `PYPI_API_TOKEN` secret is ever stored. Requires the one-time pypi.org
registration (publisher = this repo, environment = `pypi`, workflow =
`release.yml`). Documented in README + design Open Questions.

### Decision 4: build verification replaces test-running

The `ci.yml` job does: `uv build` (succeeds → wheel+sdist exist), then installs
the built wheel into a fresh venv and runs `python -c "import openspec_ui; from
openspec_ui.main import main; assert callable(main)"`. This catches the most
common packaging failures (missing modules, broken entry point, bad `packages`
config) without inventing a test suite. **Alternative:** skip CI until tests
exist — rejected; build-check is cheap and genuinely useful today.

### Decision 5: metadata + disclaimer

- `[project.urls] Homepage` → `https://github.com/mrn-dk/openspec-ui`.
- Add a `[project.urls] Repository` and `Issues` pointing at the same repo.
- README gets an "Unofficial" banner near the top: *"openspec-ui is an unofficial,
  community-built TUI and is not affiliated with or endorsed by Fission-AI/OpenSpec."*
- Optionally a `classifiers` note; PyPI has no "unofficial" classifier, so the
  disclaimer lives in `description` and README only.

## Risks / Trade-offs

- **Auto-releasing on every `feat:` merge** is aggressive for an alpha. → Mitigated:
  only `feat:`/`fix:`/breaking bump (pure `chore:`/`docs:` produce nothing), and
  build-check gates merges that break packaging. If it's still too noisy, raise the
  bar later (e.g. only release on tags from a `release` branch) — out of scope now.
- **First-release bootstrap** (no existing tag) — commitizen needs a prior tag.
  → Mitigation: the design specifies seeding `v0.1.0` once (see Open Questions),
  after which `cz bump` always has a reference. Documented, not left as a surprise.
- **Bump job pushing to main** needs a PAT or the default `GITHUB_TOKEN` with
  `contents: write`. The default token works but its commits don't trigger downstream
  workflows — which is *fine* here because publish is triggered by the **tag** push
  (tags also pushed by the token; tag pushes do trigger workflows), not the commit
  push. Worth verifying during implementation; if tag pushes from the default token
  don't trigger publish, use a PAT or `actions: write`. Listed in Open Questions.
- **Trusted publisher misconfiguration** → publish job fails with an OIDC error; the
  build still exists in CI artifacts so it's recoverable. README documents the
  registration step so it's not a hidden gotcha.
- **`uv publish` availability** — `uv publish` with OIDC is current; pin a recent
  `uv` in the workflow (`ghcr.io/astral-sh/uv` or `setup-uv` action) to avoid drift.

## Migration Plan

1. Implement on a `feat/release-pipeline` branch (conventional-branch rule).
2. Add the commitizen config, fix the Homepage URL, add the README disclaimer.
3. Add `ci.yml` and `release.yml`.
4. **Manual out-of-repo step (documented, not automatable):** register the trusted
   publisher on pypi.org for `mrn-dk/openspec-ui` + workflow `release.yml` +
   environment `pypi`. Create the PyPI project if it doesn't exist.
5. **Manual bootstrap tag:** push an initial `v0.1.0` tag (or let the first
   `release.yml` bump run create it from `0.1.0` — confirm during implementation).
6. Merge to main; observe `ci.yml` (build-check) and `release.yml` (bump) run.
   Push of the `v0.1.0`/next tag triggers `release.yml` publish → PyPI.
7. Verify `uvx openspec-ui` works against an unrelated openspec repo.
8. Rollback: revert the commit; PyPI versions are immutable so an already-published
   version stays, but future bumps stop. No data migration needed.

## Open Questions

- **Does the default `GITHUB_TOKEN` trigger the publish workflow on tag push?** If
  tag pushes from the bump job don't fire `release.yml`'s `on: push: tags` trigger,
  switch the bump job's push to a PAT or grant `actions: write`. Resolve during
  implementation (a one-time observation); doesn't change specs or approach.
- **Bootstrap: seed `v0.1.0` manually, or let the first `cz bump` create it from the
  `0.1.0` in pyproject?** Either works; pick the one that produces a clean first
  release. Deferrable to implementation; doesn't change the design.
- **Environment name on PyPI (`pypi` vs `release`).** Pure convention; confirm
  against whatever you set during the trusted-publisher registration. No design impact.
