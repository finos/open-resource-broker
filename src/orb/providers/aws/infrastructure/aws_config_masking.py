"""Masking of sensitive values in AWS configuration dictionaries."""

# Exact-match keys whose values are always sensitive, regardless of surrounding
# characters.  Also used as suffix patterns ("ends with").
_SECRET_EXACT_KEYS = frozenset({"access_key_id", "secret_access_key", "session_token"})

# Substring fragments that indicate a sensitive key when found anywhere in the
# lowercased field name.  Deliberately excludes bare "key" to avoid hiding
# legitimate debug fields such as key_file, public_key, region_key, etc.
_SECRET_FRAGMENTS = ("secret", "password", "token", "credential")


def _is_sensitive_key(key: str) -> bool:
    """Return True when *key* (case-insensitive) refers to a sensitive value.

    Rules (applied in order, first match wins):
    1. Exact match against the known-secret set (access_key_id, etc.).
    2. The lowercased key ends with one of the exact-match suffixes.
    3. The lowercased key contains one of the sensitive fragments
       (secret, password, token, credential) — NOT bare "key".
    """
    lower = key.lower()
    if lower in _SECRET_EXACT_KEYS:
        return True
    for exact in _SECRET_EXACT_KEYS:
        if lower.endswith(exact):
            return True
    return any(frag in lower for frag in _SECRET_FRAGMENTS)


def _mask_config_dict(config: dict) -> dict:
    """Return a deep copy of *config* with sensitive values replaced by '***'.

    Recursion rules:
    - dict values: recurse (so nested secrets such as {"auth": {"secret_access_key": "..."}}
      are masked regardless of depth).
    - list values: iterate elements, recursing into any dict elements.
    - scalar values: replaced with '***' only when the key is deemed sensitive
      by ``_is_sensitive_key``; otherwise passed through unchanged.
    """
    masked: dict = {}
    for k, v in config.items():
        if isinstance(v, dict):
            # Recurse unconditionally: the child dict may contain sensitive keys
            # even when the parent key itself is not sensitive.
            masked[k] = _mask_config_dict(v)
        elif isinstance(v, list):
            masked[k] = [_mask_config_dict(item) if isinstance(item, dict) else item for item in v]
        elif _is_sensitive_key(k):
            masked[k] = "***"
        else:
            masked[k] = v
    return masked
