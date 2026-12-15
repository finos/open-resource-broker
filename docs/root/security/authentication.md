# Authentication Strategies

Authentication is off by default. It turns on with `server.auth.enabled: true` and one
`server.auth.strategy`. Every strategy produces the same result for the rest of ORB: a user
id and a list of roles. See [Authorization Claims](authorization.md) for how roles decide
access.

| Strategy | Section | Use it for |
|----------|---------|------------|
| `bearer_token`, `bearer_token_enhanced` | `bearer_token` | Tokens ORB signs itself (HS256/384/512) |
| `service_account_jwt` | `service_account_jwt` | Machine callers with tokens from an external issuer |
| `oidc` | `oidc` | Tokens from an OpenID Connect provider (discovery) |
| `cognito` | `provider_auth.cognito` | Deprecated; use `oidc` |
| `api_key` | `api_key` | Simple machine callers |
| `client_cert` | `client_cert` | Mutual TLS terminated at a proxy |
| `iam` | `provider_auth.iam` | AWS principals |

## Tokens from an external issuer

`service_account_jwt` and `oidc` verify signatures against the issuer's JWKS document.

- The signing algorithm comes from the key in the JWKS document, never from the token header.
  A token whose header names a different algorithm is rejected, so an attacker cannot switch
  an RS256 key to HS256 or to `none`.
- `jwks_url`, `issuer` and `jwks_uri_override` must use `https`.
- JWKS responses are limited in size (decoded size, not only the declared length), redirects
  are not followed, and concurrent refreshes for one URL share a single request. A failed
  refresh keeps serving the last good keys for up to an hour.
- A token with an unknown `kid` triggers at most one forced refresh per URL per minute.
- `issuer`, `audience` and the expiry are required claims. `roles_claim` names the claim that
  carries roles.
- Revoked tokens are stored in the denylist under `jti:<issuer>:<jti>`, so the same `jti` from
  two issuers never collides.

```json
{
  "server": {
    "auth": {
      "enabled": true,
      "strategy": "oidc",
      "oidc": {
        "issuer": "https://idp.example.com",
        "audience": "orb",
        "roles_claim": "groups"
      }
    }
  }
}
```

ORB validates tokens an identity provider has already issued. It does not redirect browsers
to an identity provider; the OIDC redirect login is not part of ORB.

## API keys

`api_key` accepts an `X-API-Key` header. ORB stores only the SHA-256 digest of each key.

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"      # the key you give the caller
printf '%s' "<key>" | sha256sum                                  # the digest you put in the config
```

```json
{ "api_key": { "keys": [ { "id": "ci", "sha256": "<digest>", "roles": ["operator"] } ] } }
```

Generate keys with `secrets.token_urlsafe(32)`: a plain digest is only safe for high-entropy
keys. A configuration that holds a pasted plaintext key is refused at load time, and the
value is not echoed. The list may be empty only when `local_login` is enabled.

## Client certificates

`client_cert` trusts the `X-Forwarded-Client-Cert` header (XFCC) that a TLS-terminating
proxy sets after verifying the client certificate.

- `client_cert.trusted_proxies` lists the direct peers allowed to send the header. A request
  from any other peer is rejected.
- The proxy must **set** the header, replacing whatever the client sent, not append to it. A
  proxy that forwards a client-supplied XFCC lets the client choose its own identity. In
  Envoy this is `forward_client_cert_details: SANITIZE_SET`.
- The header must hold exactly one element. Several elements, unknown keys, or a value of
  1000 characters or more are rejected.
- `identity_roles` maps the certificate identity (URI SAN, else the subject common name) to
  roles; other identities get `default_roles`.

## Roles and permissions

Roles come from the credential and are expanded into a permission list once, when the caller
authenticates. The list is advisory: `/api/v1/me` returns `permissions_advisory: true`, and
access is decided by the role.

## Failed bearer attempts

The bearer strategies count invalid tokens per client address. After
`bearer_token.failed_attempts_per_minute` failures (default 20, `0` turns it off) further
invalid tokens are refused without being checked. A valid token is always accepted, even
from an address that is currently blocked, so a client with a good token is never locked out.
Expired tokens are not counted.

Behind a proxy every client shares the proxy's address unless `server.trusted_proxies`
lists it. ORB logs a warning at startup when it cannot tell clients apart.

## Token rotation and logout

With `bearer_token_enhanced` and `bearer_token.rotation_window_fraction` above zero, a
token in the last part of its life is answered with a replacement in the
`X-ORB-Replacement-Token` response header (the response is `Cache-Control: no-store`). The
old token keeps working for a 10 second grace period, then is denylisted.
`max_session_seconds` (default eight times `token_expiry`) caps the total life of a chain of
rotated tokens. A logout during the 10 second grace period still lets the rotated-out token
through once, because the grace check runs before the denylist.

- A client that does not store the replacement in time is locked out when the old token
  expires. Clients must adopt the header on every response that carries it.
- With `server.workers` above 1, rotation is tracked per process: one token can be replaced
  more than once, and a rotated-out token is only denied where the denylist is shared. Use
  one worker, or a shared denylist.
- The default denylist is in memory. It is empty after a restart and not shared between
  workers; a revoked token works again until it expires. The Redis denylist is shared, but
  it does not provide an atomic add-if-absent, so two workers rotating the same token at the
  same moment can both succeed.

`POST /api/v1/auth/logout` revokes the bearer token that made the call and answers 204.
Strategies that cannot revoke (`api_key`, `client_cert`) also answer 204 and revoke nothing.
Logout works in read-only mode.

## Local admin login

`server.auth.local_login` adds a password login for one local admin account, for browsers
and for the dashboard. It sits next to the configured strategy: a request with a session is
authenticated as the admin, any other request goes to the configured strategy. It needs
`auth.enabled: true` and a real strategy (`none` is rejected).

```json
{
  "server": {
    "auth": {
      "enabled": true,
      "strategy": "api_key",
      "api_key": { "keys": [] },
      "local_login": { "enabled": true }
    }
  }
}
```

Settings: `session_ttl_seconds` (default 3600), `cookie_name` (default `orb_session`),
`login_attempts_per_minute` (default 10), `persist_credential` (default true),
`max_body_bytes` (default 2048).

### The admin password

On first start with `local_login` enabled, ORB generates a random password, stores its scrypt
hash and the session signing key in `admin_credential.json` in the configuration directory
(mode 0600). The password itself is never printed or logged: ORB writes it to
`admin_password.txt` (mode 0600) in the same directory, or in the work directory when the
configuration directory cannot be written, and shows only that path. Read the password, set
your own and delete the file:

```bash
orb auth set-password             # prompts twice, needs a terminal
orb auth set-password --generate  # writes a new random password to admin_password.txt
```

Setting the password replaces the signing key, so every existing session ends. A running
server notices the new file and rejects old sessions. Starting the server with `local_login`
enabled and no credential stops with an error that names this command.

With `persist_credential: false`, or a configuration directory that cannot be written, the
hash is kept in memory and handed to the processes the server starts through the
`ORB_ADMIN_CREDENTIAL_HANDOFF` environment variable. It holds the hash and the signing key,
never the password. Any process of the same user can read the environment of a running
process, and every child process inherits the variable, so treat the signing key as readable
by that user. A persisted credential file has the same exposure through file access.

### Logging in

`POST /api/v1/auth/login` with `{"password": "..."}` answers 200 with:

- a `Set-Cookie` header for `orb_session`: `HttpOnly`, `SameSite=Strict`, `Path=/`,
  `Max-Age` equal to the session lifetime, and `Secure` when `server.require_https` is on;
- a JSON body with `token`, `csrf_token` and `expires_at`.

**The login response body contains the session token.** It is meant for server-side callers
and for the dashboard backend. Browser code must not read, log or store it; the cookie is
the browser's credential. The response is `Cache-Control: no-store`.

Every failure answers `401 {"detail": "Invalid credentials"}`: a wrong password, a missing or
non-string password, a password over 1024 characters or a body that is not JSON. A body over
`max_body_bytes` answers 413. None of these responses echo the input. When too many password
checks are already running the answer is 503.

### Sessions and CSRF

A session is a short-lived signed token. A request authenticated by cookie must send the
matching `X-CSRF-Token` header on `POST`, `PUT`, `PATCH` and `DELETE`; without it the answer
is 403. `/api/v1/me` returns the token for a cookie session, and the login body returns it
too. A request that sends the session as `Authorization: Bearer` needs no CSRF header,
because the browser never attaches that header by itself.

- Logging in while presenting a session ends that session, so a session id planted before
  login cannot survive it.
- `POST /api/v1/auth/logout` ends the session and clears the cookie.
- Ended sessions are denied through the denylist. With the default in-memory denylist this
  holds in one process only: with `server.workers` above 1 a logged-out cookie can still work
  on another worker until it expires. ORB logs a warning at startup. Use one worker or a
  shared denylist.

### Login throttling

Login attempts are limited per client address to `login_attempts_per_minute`, in a bucket of
that size, whether or not `server.rate_limiting` is enabled. Other paths are not limited
unless general rate limiting is on. Behind a proxy, list it in `server.trusted_proxies`;
otherwise every client shares one address and one user can block the others. ORB warns about
this at startup. Password checks use scrypt, run off the event loop and at most four at a
time.

### Dashboard

With `local_login` enabled the dashboard shows a login page. The dashboard backend posts the
password to the API, keeps the session token in backend-only state and sends it as a bearer
credential on every call and on the live event stream, so actions run under the logged-in
role. Dashboard logins come from the dashboard backend, so all dashboard users share one
login bucket for that address; a caller on the login page can use it up. Direct API logins
use their own address. The stream is reopened when the session ends, and a rejected session returns to the
login page. When `local_login` is off, the dashboard behaves as before.

## Upgrading

Configurations that use none of `server.auth.local_login`, `service_account_jwt`, `oidc`,
`api_key` or `client_cert` keep working. The changes below can still affect them.

- **https only.** `jwks_url` (`service_account_jwt` and `provider_auth.cognito`), the `oidc`
  `issuer` and `jwks_uri_override` must use `https://`. Config validation rejects any other
  scheme. A `provider_auth.cognito.jwks_url` that points at a local `http://` mock endpoint
  fails with `jwks_url must use https://` on `server.auth.provider_auth.cognito.jwks_url`.
- **Cognito is deprecated.** The `cognito` strategy still works and logs a warning at
  startup. Use `oidc` instead, with the user pool's issuer URL as the `oidc` issuer.
- **`GET /api/v1/me`.** `permissions` now also lists permissions carried by the token when
  authentication is enabled, and the response has `permissions_advisory: true`. Access is still decided by the role. A
  cookie session also gets `csrf_token`.
- **Failed bearer attempts.** `bearer_token` now throttles rejected tokens per client
  address, 20 per minute by default. Set `bearer_token.failed_attempts_per_minute: 0` to turn
  it off. See [Failed bearer attempts](#failed-bearer-attempts).
- **`/metrics`.** With authentication enabled, `/metrics` requires credentials, as in
  earlier releases. Configure Prometheus scrapes with a credential the enabled strategy
  accepts.
