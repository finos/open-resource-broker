# Authorization Claims

ORB decides access from the caller's role. The role is resolved from the
`roles` claim (`_resolve_role` in `src/orb/api/dependencies.py`) and enforced
by `require_role`. Every authentication strategy populates two fields on its
authentication result, `user_roles` and `permissions`; only `user_roles`
affects access decisions.

See [Authentication Strategies](authentication.md) for the strategies that produce these claims.

## Canonical claim names

For token-based strategies (bearer JWT, enhanced bearer JWT), authorization
claims are read from two canonical, optional claims in the token payload:

| Claim | Type | Meaning |
|-------|------|---------|
| `roles` | array of strings | The principal's role names (e.g. `["operator"]`). Decides access. |
| `permissions` | array of strings | Parsed and carried on the authentication result, but ignored for access decisions. |

Both claims are optional. A missing claim is treated as an empty list.

A JWT that carries `roles=["operator"]` yields `user_roles = ["operator"]`. A
JWT that additionally carries `permissions=["templates.read"]` has that list
stored on the authentication result and on the request state; it is not
consulted for authorization. A token without a `roles` claim resolves to the
lowest role (viewer), and the `permissions` claim does not change this.

## How the role is resolved

`_resolve_role` recognises four values, compared case-insensitively:

| Claim value | Role |
|-------------|------|
| `admin`, `orb-admin` | admin |
| `operator`, `orb-operator` | operator |
| any other value, or no `roles` claim | viewer |

The highest matching role wins. A value that is not recognised logs a warning
and resolves to viewer.

## Current behaviour

- Endpoints that need a minimum role are gated by `require_role` in
  `src/orb/api/dependencies.py`.
- The `permissions` list returned by the `/me` route is
  informational and derived from the role. Authorization is decided by the
  role (`require_role`), not by this list. It is not taken from the token
  claim. The UI (`src/orb/ui/state.py`) uses it to show or hide actions; that
  is not server-side enforcement.
- The loopback admin token (`src/orb/api/loopback_admin.py`) resolves to the
  admin role and sets `permissions` to `["*"]` on the request state. Nothing
  reads that value for access decisions.
- The `/me` response also carries `permissions_advisory: true`, which marks the
  `permissions` list as advisory.

### Claim normalisation

Token payloads are untrusted input, so both claims are normalised before use:

- a scalar string (`"roles": "operator"`) is coerced to a single-element list;
- non-string and empty entries are dropped;
- surrounding whitespace is stripped and duplicates removed;
- any other type (object, number) yields an empty list (fail-closed).

This prevents a scalar claim from being stored as a bare string, which would
otherwise make role/permission membership checks perform substring matching
(for example `"adm" in "admin"`) — a fail-open authorization bypass.

## Provider strategy claim sources

Provider-native strategies map their own identity model onto the same
`user_roles` / `permissions` fields:

- **AWS Cognito** (`src/orb/providers/aws/auth/cognito_strategy.py`) maps
  `cognito:groups` to ORB roles and builds a role-derived permission list that
  is for display only.
- **AWS IAM** (`src/orb/providers/aws/auth/iam_strategy.py`) derives roles
  from the server principal's ARN. Admin access is
  granted only via an explicit, exact-match ARN allowlist
  (`provider_auth.iam.admin_arns`); no substring or name-pattern match is used
  when an allowlist is configured.
- **Kubernetes** (`src/orb/providers/k8s/auth/kube_auth_strategy.py`) maps the
  authenticated ServiceAccount principal to ORB roles via the operator-supplied
  `sa_role_mapping`.
