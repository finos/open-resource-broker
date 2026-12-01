"""Fuzz the AWS resource-ID value objects.

Targets:
  * AWSSubnetId, AWSSecurityGroupId and AWSImageId

Properties:
  * Only ValueError (pydantic ValidationError is a subclass) escapes.
  * An accepted value is the stripped input and fully matches the documented
    pattern for its class. A trailing newline is stripped, never kept.
  * An accepted value has the expected prefix, lowercase hex of 8-17 digits and
    no whitespace (the AMI SSM parameter branch is only checked against the
    pattern).
  * str() and a round trip through the constructor return the same value.
"""

from __future__ import annotations

import re
import sys

import _common
import atheris

_common.prepare_environment()

with atheris.instrument_imports(include=["orb"]):
    from orb.providers.aws.domain.template.naming_patterns import PATTERNS
    from orb.providers.aws.domain.template.value_objects import (
        AWSImageId,
        AWSSecurityGroupId,
        AWSSubnetId,
    )

# One row per ID class: the class, its key into PATTERNS, and its literal ID prefix.
_CLASSES = (
    (AWSSubnetId, "subnet", "subnet-"),
    (AWSSecurityGroupId, "security_group", "sg-"),
    (AWSImageId, "ami", "ami-"),
)
_SSM_PREFIX = "/aws/service/"
_HEX = frozenset("0123456789abcdef")


def _check_id(value: str, prefix: str, ssm_allowed: bool) -> None:
    if ssm_allowed and value.startswith(_SSM_PREFIX):
        return
    assert value.isascii() and not any(c.isspace() for c in value), repr(value)
    assert value.startswith(prefix), repr(value)
    suffix = value[len(prefix) :]
    assert 8 <= len(suffix) <= 17 and set(suffix) <= _HEX, repr(value)


def test_one_input(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    cls, pattern_key, prefix = _CLASSES[fdp.ConsumeIntInRange(0, len(_CLASSES) - 1)]
    text = fdp.ConsumeBytes(fdp.remaining_bytes()).decode("utf-8", errors="replace")

    try:
        obj = cls(value=text)
    except ValueError:
        return

    value = obj.value
    assert value == text.strip(), repr(value)
    assert re.fullmatch(PATTERNS[pattern_key], value), repr(value)
    _check_id(value, prefix, ssm_allowed=cls is AWSImageId)
    assert str(obj) == value
    assert cls(value=value) == obj


if __name__ == "__main__":
    _common.run(atheris, test_one_input)
    sys.exit(0)
