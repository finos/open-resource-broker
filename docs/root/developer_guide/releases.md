# Release Management Guide

How a release of the Open Resource Broker is prepared, approved, published and checked.

## Overview

A release is a pull request. Nobody tags a commit by hand and nobody publishes from a laptop.

```
commits on main
      |
      v
Release PR workflow  --->  pull request "chore(release): vX.Y.Z" from chore/release-next
 (monthly, scan, manual)    stamps the version files and the changelog
      |
      v
a maintainer other than the requester approves; the merge queue merges it alone
      |
      v
Release Tag workflow  --->  guard checks the merge, the App creates the tags and the GitHub release
      |
      v
Release Pipeline (prod-release.yml, run from main) --->  PyPI, containers, docs, SBOMs, SDKs, assets
      |
      v
Release Verify  --->  checks every published leg of the release
```

The approval of the release pull request is the only human gate. It carries the whole decision: the version, the changelog section and the commit to publish.

## When a release is prepared

| Trigger | Behaviour |
| --- | --- |
| First Monday of each month, 08:00 UTC | Opens or refreshes the release PR when releasable commits exist since the last release. Does nothing otherwise. A major version is never opened this way. |
| Weekly image scan finds fixes that only a new release publishes | Opens or keeps a patch release PR (at least a patch, even when no commit would bump the version). The scan's tracking issue gets a link. |
| Manual dispatch of **Release PR** | Any bump level, a dry run, or a pre-release (see below). A major version is cut only this way. |

There is at most one open release PR, from the branch `chore/release-next`. A later run refreshes it (a new commit, so earlier approvals no longer count) or leaves it alone. A manual run never lowers the version of an open release PR; close the PR first to lower it.

### Version rules

Versions follow the conventional commit types on `main`:

| Commit | Bump |
| --- | --- |
| `feat:` | minor |
| `fix:`, `perf:` | patch |
| `!` after the type, or a `BREAKING CHANGE:` footer | major |
| `chore`, `docs`, `ci`, `test`, `refactor`, `style`, `build` and anything else | no release by themselves |

The changelog section for a release lists features, bug fixes, performance changes and breaking changes. A release made only to ship dependency or image fixes lists them under *Security and Dependency Updates*; a release forced over commits that would not bump lists them under *Maintenance*. A release never has an empty section.

## Reviewing a release PR

The release PR changes exactly six files: `pyproject.toml`, `.project.yml`, `uv.lock` (the `orb-py` version line only), `sdk/go/orb/version.go`, `sdk/spec/openapi.json` and `CHANGELOG.md` (the new section). The commit carries a `Release-Requested-By` trailer naming who or what asked for it: `schedule`, `scan`, or `manual:<login>`.

Checklist for the approving maintainer:

- The version is the one you expect for the commits listed in the changelog section.
- The changelog section reads correctly. It is published as the release notes.
- The **Release Rehearsal** check of the release PR is green. It builds the wheel, the images, the docs, the SBOMs and the SDKs from the tree that would be released, and publishes nothing. It is advisory for now (see *Release rehearsal*); investigate a red one before approving.
- The required checks are green, including **Release PR Gate**.
- You did not request this release yourself. A release started with `manual:<login>` cannot be approved by that person; a different maintainer must.

Who may approve: a user with the maintain or admin role on the repository, other than the requester. Reviews are bound to the current head of the PR; any refresh dismisses them.

### Merging

The release PR must merge **alone**. If another pull request is queued in the same merge group, **Release PR Gate** fails and the entries are ejected. The operator rule is:

1. Hold other merges while the release PR is queued.
2. A pull request queued behind the release PR is ejected once and must be queued again after the release merge lands.
3. A release PR queued behind another entry is ejected; queue it again after that entry lands.

A feature or breaking commit that lands after the release PR was stamped, and would change the version, turns the gate red ("release notes and version are stale"). Re-run **Release PR** to refresh it. Fix and performance commits that land late do not block; they are appended to the release notes under *Merged after the release notes were prepared*.

## What happens after the merge

1. **Release Tag** runs on the push to `main`. Its guard checks that the merge is a release PR opened by the release App, from this repository, with exactly the six files, matching versions, a valid changelog section, passing `CI Passed` and `SDK CI Passed` checks, an independent approval and no stale version. Anything else ends the run without creating anything.
2. The **tag** job uses the release App to create the annotated tag `vX.Y.Z`, the tag `sdk/go/vX.Y.Z` (both on the merge commit) and the GitHub release, whose body is the changelog section plus the late-commit appendix.
3. **start-publish** dispatches **Release Pipeline** from `main` with the version and the release commit.
4. **Release Pipeline** verifies the release (see below), builds the wheel once, smoke-tests it, then publishes: PyPI, container images and manifests, docs, release assets with SBOMs and attestations, and the SDKs. **Release Complete** is the single signal that the whole train succeeded. A skipped leg is a failure except for the bootstrap jobs, and for the docs jobs of a pre-release.
5. **Release Verify** starts when the pipeline completes and checks each published leg against the registries.

### What the pipeline refuses

The pipeline runs from `main` only, because the credentialed environments accept `main` only. The release commit is an input and is verified before anything runs from it. The run fails unless all of these hold:

- the tag `vX.Y.Z` exists and points at the release commit (annotated or not);
- `X.Y.Z` is the highest version tag;
- the GitHub release exists, is not a draft, was created by the release App, and its pre-release flag matches the version;
- the release commit is on `main`;
- the release commit came from a release PR: its author is the release App and it carries exactly one `Release-Requested-By` trailer;
- no earlier run for the same version has already succeeded.

Releases made before this flow carry no trailer, so an old release cannot be republished through the pipeline.

A run started with no release commit (a rehearsal) publishes nothing.

## Manual runs and recovery

| Need | Run |
| --- | --- |
| See what the next release would contain | **Release PR** with `dry_run`. It stamps the files and uploads the diff; nothing is pushed. |
| Cut a specific level | **Release PR** with `force_level` (`patch`, `minor`, `major`). |
| Cut a pre-release | **Release PR** with `force_level=prerelease` and a `prerelease_token` (`rc`, `beta`, `alpha`). |
| Finish a release whose merge landed but whose tag, release or pipeline run is missing | **Release Tag**, dispatched from `main` with `sha` set to the release merge commit and `dry_run` off. |
| Re-check a published release | **Release Watch**, with `version` set. |

The recovery dispatch is the only fallback. It runs the same guard as the push path and can only complete what a merged, approved release PR already is: it creates a missing tag leg, a missing release, or a missing pipeline run, and nothing else. The maintainer who dispatches it counts as the independent approver when they are not the requester; the release notes record it.

A run of **Release PR** reads live `main` at its first step. If `main` moved after the run was queued, the run stops; dispatch a new one. Re-running an old run does not work for the same reason.

### Finishing a release that stopped part-way

Once the tag exists, every release ships every artifact, and a re-run finishes whatever is missing. Vulnerability findings never block a release: container images are published and signed first, then scanned. The scan result is attached to the release as a report and raised as an issue, and it is never a gate. Pull requests keep their lint and scan gates.

When a run fails after publishing started, the **Verify the release** job prints the exact command to finish it, and the failure alert repeats it:

```
gh workflow run prod-release.yml --ref main -f version=X.Y.Z -f sha=<release commit>
```

Dispatch it from `main`. Each leg first checks what is already published and does only what is missing:

- **PyPI** skips files that exist. A file published by an earlier attempt is adopted for the GitHub release only when its provenance verifies against this workflow on `main` and names a run of the same release whose provenance check passed. Anything else is not adopted and the run fails.
- **Container images** are adopted the same way, by digest. An image that carries an attestation and the expected revision label is not rebuilt. One that is pushed but unattested is signed and attested. One that is missing is built.
- **Manifests** are created from the recorded digests, which are verified again before use.
- **Docs** skip the deploy when the site already serves the version.
- **SDK registries** (npm, NuGet, Maven Central and GitHub Packages) are probed first and skipped when the version is present. Only a 404 means absent. Any other answer (401, 403, a network error) is unclear: the publish runs, and if it fails the leg is checked again and counts as done only when the version is now served or the registry reports it already exists. Maven Central is polled after hand-off and reports without failing the leg.
- **Release assets** are uploaded when absent and never replaced. A published asset is immutable.

A resumed run can ship an image built from a different wheel build, from the same commit, than the one on PyPI.

The check that the pipeline itself succeeded now lives only in the **Release Watch** verification that follows each run.

### Rolling back

Revert the release merge commit with `git revert -m 1 <merge commit>` in a pull request. The tags and the registry versions stay: published versions are immutable. Publish a corrected release after the revert.

### A wedged release

A release PR that merged without a tag shows up as an *unreleased merge* finding on the tracking issue. Run the recovery dispatch with the sha named in the finding. If the pipeline run failed part-way, fix the cause and dispatch **Release Tag** with the same sha: every leg is skipped when it already exists, and the pipeline is started again because a failed run does not count.

## Release rehearsal

**Release Rehearsal** runs the build side of every release leg without credentials, environments or write permissions and publishes nothing. It runs weekly, on demand, and on the release PR branch. It builds the wheel, the images (a single platform, built with `--load`, not pushed), the docs, the SBOMs and the SDKs, and runs the release checks that need no registry. A weekly failure is raised by **Release Watch**. A separate weekly **Release Canary** checks the credentialed settings, and that the latest release is served by every registry. It reports and never blocks a release.

The rehearsal is advisory. It becomes a required check on the release PR when all of these hold, with the dates recorded:

- at least 4 consecutive weekly runs and 2 release PR runs are green, or green after a retry of an infrastructure failure;
- its measured p95 duration is under 70% of the merge queue status check timeout;
- infrastructure failures are under 5% of its runs.

## Pre-releases

`X.Y.Z-rc.N`, `X.Y.Z-beta.N` and `X.Y.Z-alpha.N` go through the same release PR, started by hand. The monthly schedule and the weekly scan never create one.

- Container images get the version tags (`X.Y.Z-rc.N` and `X.Y.Z-rc.N-python3.x`) and never `latest` or a floating `pythonX.Y` tag.
- PyPI publishes the PEP 440 form (`X.Y.ZrcN`); npm publishes under the dist-tag `next`.
- The docs site and its `latest` alias stay on the last stable release, and old dev images are not pruned.
- The GitHub release is marked as a pre-release and is not `latest`.
- A later stable release covers everything since the last stable tag, and its changelog section replaces the pre-release sections of the same version.

The branch-based pre-release lines (alpha from `fix/*` and `feature/*`, rc from `release/*`) no longer exist: a release from a branch cannot publish to a credentialed registry.

## Release notes and the changelog

`CHANGELOG.md` is generated. The release PR writes each section directly under the `<!-- insertion marker -->` line, above the previous release. Everything from the marker to the end of the file belongs to the release PR: a pull request that edits it fails **Changelog Validation**. The release body is the stamped section, and it is truncated with a link to the file if it would exceed GitHub's limit.

The allowed headings in a release section are a closed list: Breaking Changes, Features, Bug Fixes, Performance Improvements, Security and Dependency Updates, Maintenance and Additional Release Information. A commit type that renders under another heading turns the release PR red at validation. The fix is to add the heading to the list and its test in one change.

## Monitoring

**Release Watch** runs daily and after each release workflow. It keeps one tracking issue, *Release automation needs attention*, with one comment per finding:

- a failed Release PR, Release Tag or Release Pipeline run (cancelled runs are listed separately and never alert);
- a release PR open for more than seven days, or whose version is not above the latest tag;
- a first Monday with no scheduled run;
- a release PR merged more than two hours ago with no tag;
- drift in the repository settings below;
- container images, the Helm chart, GitHub Packages and the live docs site that differ from the release;
- release objects (release metadata and asset digests) that differ from what the pipeline published;
- a successful release run with no verification run.

## What is enforced, and what is only detected

New tags, and so releases for new versions, are App-only: the release tag ruleset lets only the release App create `v*` and `sdk/go/v*` tags, and only the guarded tag job uses it. The four existing tags that have no GitHub release, `v0.2.0`, `v0.2.1`, `v0.2.2` and `v0.2.3`, stay as they are.

PyPI, npm, Maven Central, NuGet, the docs branch and the Go tags need the main-ref pipeline: the credentialed environments admit the `main` branch only, the registries' trusted publishers name the environment, and the docs branch accepts pushes from the release App only.

GHCR images, the Helm chart, GitHub Packages and release assets are detective only. A user with write access to the repository can push those with the workflow token, can recreate a release object on an existing tag and can upload release assets over existing ones. Release Watch compares them with what the pipeline published and reports a difference.

Attestations from the pipeline record the workflow `prod-release.yml` at `refs/heads/main` and the main commit at dispatch, not the release tag. Verify them against that identity and take the release commit from the tag and the GitHub release:

```bash
gh attestation verify oci://ghcr.io/finos/open-resource-broker:X.Y.Z \
  --repo finos/open-resource-broker \
  --signer-workflow finos/open-resource-broker/.github/workflows/prod-release.yml \
  --source-ref refs/heads/main
```

The Helm chart is attested by `helm-chart-publish.yml`, which runs from the release event, so its attestation records the release tag.

Pipeline runs with an empty release commit and bootstrap runs are never counted as releases. During a release run, hold other merges until **Release Complete** is green: the workflow file runs from `main` while local actions are read from the release commit, so workflow changes landing in between are reported as a warning.

## Repository settings

The release flow depends on repository settings that only an administrator can change. **Release Watch** reports drift from them.

| Id | Setting |
| --- | --- |
| S1 | Ruleset `release-branch`: branch `refs/heads/chore/release-next`, active, rules `creation`, `update` and `non_fast_forward`, bypass actor: the release App (always). |
| S2 | Delete the legacy approval environment named in *Removed paths*, once a release has been verified. |
| S3 | Remove the release App from the bypass list of the `main-merge-requirements` ruleset, once a release has been verified. |
| S4 | Ruleset `release-tags`: tags `refs/tags/v*` and `refs/tags/sdk/go/v*`, active, rules `creation`, `update`, `deletion` and `non_fast_forward`, bypass actor: the release App (always). |
| S5 | Environment `sdk-bootstrap`: required reviewers (the maintainers team), prevent self-review, deployments from `main` only. |
| S6 | Deployment policies of `pypi`, `npmjs`, `nuget`, `maven-central`, `github-pages`, `testpypi` and `orb-cicd` (which holds the release App key): branch `main` only, no tag policy, no reviewers. |
| S7 | Registry trusted publishers keep the workflow file name each entry already names (`prod-release.yml` for PyPI; `reusable-sdk-publish.yml` for npm and NuGet), name the environment (`pypi`, `npmjs`, `nuget`) and name no tag ref. |
| S8 | Ruleset `docs-branch`: branch `refs/heads/gh-pages`, active, rules `creation`, `update`, `deletion` and `non_fast_forward`, bypass actor: the release App (always). |
| S9 | The release App installation holds `contents: write`, `pull_requests: write` and `metadata: read`, and nothing else. |
| S10 | Only where the workflow token cannot read collaborator permissions: the repository variable `RELEASE_APPROVERS`, listing the maintainers' logins. |

Check a ruleset or the environments with:

```bash
python3 dev-tools/release/release_decision.py settings-check --ruleset release-tags
python3 dev-tools/release/release_decision.py settings-check --environments
```

## Artifact locations

### Development artifacts (every push to `main`)

- **PyPI**: `test.pypi.org/project/orb-py` (versions like `X.Y.Z.devNNNNN`)
- **Containers**: `ghcr.io/finos/open-resource-broker:main`, `:dev`
- **Documentation**: the `dev` version of the docs site

### Production artifacts (a release)

- **PyPI**: `pypi.org/project/orb-py`
- **Containers**: `ghcr.io/finos/open-resource-broker:latest`, `:X.Y.Z`, `:X.Y.Z-python3.x`, `:python3.x`
- **Documentation**: the docs site, `latest` alias
- **Release assets**: wheel, source archive, OpenAPI spec, SBOMs, attestation bundle, SDK archives with checksums
- **SDKs**: npm, Maven Central, NuGet and the Go module `sdk/go`

## Version formats

- Stable: `1.0.1`
- Pre-release: `1.0.1-rc.1`, `1.0.1-beta.1`, `1.0.1-alpha.1` (PyPI spells them `1.0.1rc1`, `1.0.1b1`, `1.0.1a1`)
- Development: `1.0.1.dev123456`

## Troubleshooting

### No release PR was opened

Run **Release PR** with `dry_run` and read the **Release decision** in the run summary. It names the reason: no releasable commits, an open PR that already covers the target, a major version that needs a manual dispatch, or a settings precondition that failed.

### Release PR Gate is red

The step summary names the rule: a stale version, an approval from the requester or from someone who is not a maintainer, an approval on an older commit, or other entries in the same merge group.

### The pipeline did not start

Check the **Release Tag** run: the guard says why a merge was not treated as a release. If the merge was a release PR and the tag job did not run, use the recovery dispatch.

### Quality gates failing

Release artifacts build only after the pull request's required checks passed on `main`. Check the test, quality and security workflows.

### The release PR run cannot find a tool

The release PR job installs only the `test` dependency group (`uv sync --frozen --no-default-groups --group test`), which carries python-semantic-release and not mkdocs. The documentation tools are in the `docs` group, so a step that builds or deploys documentation must sync that group itself. A lock change that moves python-semantic-release out of the `test` group stops the release PR from running.

The lock file is written by the uv that the container images pin and is read back by uv 0.9.6 in **Ruff (Code Quality)**.

### Check the current state

```bash
make version-show
git tag -l "v*" --sort=-version:refname | head -5
git describe --tags --abbrev=0 --match 'v[0-9]*'
```

## Removed paths

The commands and files below no longer exist. Use the release PR flow above instead.

<!-- legacy-references:start -->

| Removed | Replacement |
| --- | --- |
| `make release-patch`, `release-minor`, `release-major` and their `-alpha`, `-beta`, `-rc` forms | Run **Release PR** with a `force_level`; for a pre-release use `force_level=prerelease` and a `prerelease_token` |
| `release-version`, `release-dry-run`, `release-historical`, `release-analysis` | **Release PR** with `dry_run` |
| `release-alpha-if-needed`, `release-beta-if-needed`, `release-rc-if-needed`, `promote-alpha`, `promote-beta`, `promote-rc`, `promote-stable` | Pre-releases are started by hand through **Release PR** |
| `version-bump`, `version-bump-patch`, `version-bump-minor`, `version-bump-major` | The release PR stamps the version |
| `semantic-release-build` | The release PR stamps the Go SDK version and the spec |
| `changelog-generate`, `changelog-update`, `changelog-preview`, `changelog-validate`, `changelog-regenerate`, `changelog-delete`, `changelog-backfill`, `changelog-sync-check`, `release-notes-preview`, `release-notes-generate`, `release-backfill`, `git-changelog-since`, `git-unreleased-commits`, `git-last-release` | `CHANGELOG.md` is generated by the release PR; `python3 dev-tools/release/release_changelog.py validate` checks it |
| `sdk-go-tag` | **Release Tag** creates the Go module tag |
| `semantic-release.yml` | **Release PR** and **Release Tag** |
| the `release-approval` environment | A code owner's approval of the release PR |
| `orb-cicd-app-token` | The App token is minted in the workflow that needs it |
| a `release:` commit message that starts a release | Not used; no workflow reads commit messages for that |

<!-- legacy-references:end -->
