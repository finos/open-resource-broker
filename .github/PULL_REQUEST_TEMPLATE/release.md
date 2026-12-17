<!-- Used by the Release PR workflow (dev-tools/release/render_release_pr.py), which fills every double-brace placeholder. Not offered for pull requests opened by hand. -->
## Description
Release v{{version}} of ORB. Previous release: v{{previous}}.

- **Bump level:** {{level_reason}}
- **Requested by:** {{requester}}

## Type of Change
- [x] Release (version bump and changelog)

## What's in this release
The `v{{version}}` section of `CHANGELOG.md`. The release notes start from this section.

{{changelog}}

## Files changed
The release changes exactly these files:
- `pyproject.toml`
- `.project.yml`
- `CHANGELOG.md`
- `uv.lock` (the `orb-py` version line only)
- `sdk/go/orb/version.go`
- `sdk/spec/openapi.json`

## What merging does
Merging through the merge queue releases v{{version}}:
- tags `v{{version}}` and `sdk/go/v{{version}}` and creates the GitHub release with the changelog section as its notes
- publishes the `orb-py` package to PyPI
- builds and publishes the container images and manifests to ghcr.io
- publishes the production documentation
- uploads the release assets, including the OpenAPI spec
- publishes the SDK packages to the registries listed in `.project.yml`

Published versions are immutable. A bad release is corrected with a new release.

## Approval
This pull request needs an approval from a user with the maintain or admin role on the repository, on its current head commit. {{requester_note}} Any new push to this branch makes earlier approvals stop counting.

## Checklist
For the approving maintainer:
- [ ] The required checks are green, including Release PR Gate and SBOM readiness
- [ ] The changelog section above reads correctly
- [ ] The version is the one expected for the changes listed
- [ ] The version is the same in `pyproject.toml`, `.project.yml`, `sdk/go/orb/version.go` and `uv.lock`
- [ ] The publish targets above are ready (registry credentials and trusted publishing configured)
- [ ] Nothing else is queued in the merge queue: the release must merge alone

## Reviewers
@finos/open-resource-broker-maintainers
