"""Reading an RFC 3161 timestamp response offline: the hash it covers and its time.

Nothing here checks the token's signature. That needs the timestamp authority's certificates and is done
with `openssl ts -verify`; `UNCHECKED` is the sentence a report prints so that a reader knows.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Final

UNCHECKED: Final = (
    "the token's signature is not checked by this command; check it with "
    "`openssl ts -verify -data docs/PREREGISTRATION_2026.md -in docs/proofs/PREREGISTRATION_2026.tsr "
    "-CAfile cacert.pem -untrusted tsa.crt` and the authority's certificates; the signed tag and the "
    "public post that carry the same hash are not read either"
)

_GRANTED: Final = (0, 1)  # granted, grantedWithMods
_OID_SHA256: Final = bytes.fromhex("608648016503040201")
_OID_TST_INFO: Final = bytes.fromhex("2a864886f70d0109100104")
_SEQUENCE, _SET, _INTEGER, _OCTETS, _OID, _TIME, _EXPLICIT0 = 0x30, 0x31, 0x02, 0x04, 0x06, 0x18, 0xA0


class TokenError(ValueError):
    """The bytes are not a timestamp response this reader understands."""


def _element(data: bytes, at: int) -> tuple[int, int, int]:
    """(tag, first content byte, one past the last) of the DER element at `at`."""
    try:
        tag, first = data[at], data[at + 1]
        if first < 0x80:
            start, length = at + 2, first
        else:
            count = first & 0x7F
            if not 1 <= count <= 4:
                raise TokenError("a length this reader does not accept")
            start = at + 2 + count
            length = int.from_bytes(data[at + 2 : start], "big")
    except IndexError as error:
        raise TokenError("the token ends early") from error
    if start + length > len(data):
        raise TokenError("the token ends early")
    return tag, start, start + length


def _children(data: bytes, start: int, end: int) -> list[tuple[int, int, int]]:
    out, at = [], start
    while at < end:
        tag, first, last = _element(data, at)
        out.append((tag, first, last))
        at = last
    return out


def _expect(found: tuple[int, int, int], tag: int, what: str) -> tuple[int, int]:
    if found[0] != tag:
        raise TokenError(f"{what}: tag {found[0]:#x}, not {tag:#x}")
    return found[1], found[2]


def token_info(token: bytes) -> tuple[str, datetime]:
    """(SHA-256 the token covers, the token's time) from an RFC 3161 response with status granted."""
    try:
        response = _children(token, *_expect(_element(token, 0), _SEQUENCE, "response"))
        status = _children(token, *_expect(response[0], _SEQUENCE, "status"))
        at, end = _expect(status[0], _INTEGER, "status value")
        if int.from_bytes(token[at:end], "big") not in _GRANTED:
            raise TokenError("the timestamp request was not granted")
        content = _children(token, *_expect(response[1], _SEQUENCE, "token"))
        signed = _children(token, *_expect(content[1], _EXPLICIT0, "signed data"))
        parts = _children(token, *_expect(signed[0], _SEQUENCE, "signed data"))
        _expect(parts[1], _SET, "digest algorithms")
        encapsulated = _children(token, *_expect(parts[2], _SEQUENCE, "content"))
        at, end = _expect(encapsulated[0], _OID, "content type")
        if token[at:end] != _OID_TST_INFO:
            raise TokenError("the signed content is not a timestamp")
        wrapped = _children(token, *_expect(encapsulated[1], _EXPLICIT0, "content"))
        at, end = _expect(wrapped[0], _OCTETS, "content")
        info = _children(token, *_expect(_element(token, at), _SEQUENCE, "timestamp"))
        imprint = _children(token, *_expect(info[2], _SEQUENCE, "imprint"))
        algorithm = _children(token, *_expect(imprint[0], _SEQUENCE, "imprint algorithm"))
        at, end = _expect(algorithm[0], _OID, "imprint algorithm")
        if token[at:end] != _OID_SHA256:
            raise TokenError("the imprint is not a SHA-256")
        at, end = _expect(imprint[1], _OCTETS, "imprint")
        digest = token[at:end].hex()
        at, end = _expect(info[4], _TIME, "time")
        stamp = token[at:end].decode("ascii")
    except (IndexError, UnicodeDecodeError) as error:
        raise TokenError("the token is not a timestamp response") from error
    found = re.fullmatch(r"(\d{14})(\.\d+)?Z", stamp)
    if len(digest) != 64 or not found:
        raise TokenError("the token's hash or time cannot be read")
    return digest, datetime.strptime(found.group(1), "%Y%m%d%H%M%S").replace(tzinfo=UTC)
