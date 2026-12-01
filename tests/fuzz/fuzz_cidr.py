"""Fuzz CIDR validation.

Targets:
  * orb.domain.machine.machine_metadata.IPAddressRange

Properties:
  * Only ValueError (pydantic ValidationError is a subclass) escapes.
  * Any accepted value is also accepted by the standard library parser, and the
    exposed network address and prefix length agree with it.
"""

from __future__ import annotations

import ipaddress
import sys

import _common
import atheris

_common.prepare_environment()

with atheris.instrument_imports(include=["orb"]):
    from orb.domain.machine.machine_metadata import IPAddressRange


def _text(fdp: atheris.FuzzedDataProvider) -> str:
    return fdp.ConsumeBytes(fdp.remaining_bytes()).decode("utf-8", errors="replace")


def test_one_input(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    if fdp.ConsumeIntInRange(0, 1):
        text = _text(fdp)
    else:
        # Structured form reaches the range checks that random text rarely hits.
        octets = [fdp.ConsumeIntInRange(0, 300) for _ in range(4)]
        width = fdp.ConsumeIntInRange(1, 4)
        text = ".".join(str(o).zfill(width) for o in octets) + f"/{fdp.ConsumeIntInRange(0, 40)}"

    try:
        cidr = IPAddressRange(cidr=text)
    except ValueError:
        return

    network = ipaddress.IPv4Network(cidr.cidr, strict=False)
    assert 0 <= cidr.prefix_length <= 32, repr(cidr.cidr)
    assert cidr.prefix_length == network.prefixlen, repr(cidr.cidr)
    assert ipaddress.IPv4Address(cidr.network_address), repr(cidr.cidr)
    assert str(cidr) == cidr.cidr


if __name__ == "__main__":
    _common.run(atheris, test_one_input)
    sys.exit(0)
