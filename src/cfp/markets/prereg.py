"""The preregistration's own checks (MK-02; docs/PREREGISTRATION_2026.md, sections 2 and 9). Evaluation only.

Before anything is scored: the file's SHA-256 is the one that was posted, the RFC 3161 token covers that
hash, and the token's time is before the first scored issue's cutoff. All of that is read offline from the
file and the token by `cfp.common.timestamp`, which says what it does not check.

The appendix gives a hash of each contract's rules text as captured. Every listing the project archives
carries that text, so each capture is hashed again. A book is scored only if the listing in its own capture
carries the appendix's text; the first capture that shows a different text is reported and the contract is
excluded from then on; a text that is missing costs the contract that issue only.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from cfp.common.hashing import sha256_hex
from cfp.common.timestamp import UNCHECKED, TokenError, token_info

SHA256_2026: Final = "6ff0dafbcde6dd571124b30f195a6858e5a00c2d567851330bcefe83971ae412"
# docs/PREREGISTRATION_2026_CLARIFICATIONS.md: five readings of the text, hashed before Issue 1
CLARIFICATIONS_SHA256_2026: Final = "856e026d386494d491f7f2aa31dfadedbb997143171e17f14c7badf5772229bc"
NOT_RUN: Final = "market contest not run"
GONE_AFTER: Final = timedelta(minutes=30)
SAME_CAPTURE: Final = timedelta(minutes=30)


def verify(
    text: bytes, token: bytes | None, first_cutoff: datetime, expected: str = SHA256_2026
) -> dict[str, Any]:
    """Whether the preregistration is in force for a contest whose first scored cutoff is `first_cutoff`."""
    digest = sha256_hex(text)
    out: dict[str, Any] = {
        "in_force": False,
        "sha256": digest,
        "expected_sha256": expected,
        "token_time_utc": None,
        "first_cutoff_utc": first_cutoff.isoformat(),
        "token_check": UNCHECKED,
    }
    if digest != expected:
        return out | {"reason": "the preregistration file is not the one that was hashed"}
    if token is None:
        return out | {"reason": "no timestamp token is on file"}
    try:
        covered, at = token_info(token)
    except TokenError as error:
        return out | {"reason": f"the timestamp token cannot be read: {error}"}
    out["token_time_utc"] = at.isoformat()
    if covered != digest:
        return out | {"reason": "the timestamp token covers another hash"}
    if not at < first_cutoff:
        return out | {"reason": "the hash was not posted before the first issue's cutoff"}
    return out | {"in_force": True, "reason": "hashed and timestamped before the first issue's cutoff"}


# --- the appendix and the rules text ----------------------------------------------------------------

_VENUES: Final = {"Kalshi": "kalshi", "Polymarket": "polymarket"}
_EVENTS: Final = {"(primary)": "make_playoff", "(secondary)": "top4_seed"}
_HEADING: Final = re.compile(r"^### (Kalshi|Polymarket): .* (\(primary\)|\(secondary\))$")
_LINE: Final = re.compile(r"^\| `([^`|]+)` \| ([^|]+) \|(?: .* \|)? `([0-9a-f]{64})` \|$")


@dataclass(frozen=True)
class Listed:
    """One contract of the appendix."""

    venue: str
    event: str
    key: str  # Kalshi: the market ticker. Polymarket: the market slug.
    team: str
    sha256: str  # of the rules text as captured


def appendix(text: str) -> dict[tuple[str, str], Listed]:
    """(venue, key) -> the appendix row, for every contract the preregistration lists."""
    out: dict[tuple[str, str], Listed] = {}
    venue = event = None
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.startswith("## Appendix")
            continue
        if not inside:
            continue
        heading = _HEADING.match(line)
        if heading:
            venue, event = _VENUES[heading.group(1)], _EVENTS[heading.group(2)]
            continue
        if line.startswith("### "):
            raise ValueError(f"an appendix heading this reader does not know: {line}")
        row = _LINE.match(line)
        if row is None:
            continue
        if venue is None or event is None:
            raise ValueError("a contract row comes before its heading")
        key = (venue, row.group(1))
        if key in out:
            raise ValueError(f"{row.group(1)} is listed twice in the appendix")
        out[key] = Listed(venue, event, row.group(1), row.group(2).strip(), row.group(3))
    if not out:
        raise ValueError("the appendix lists no contract")
    return out


def listing_rules(venue: str, payload: Any) -> dict[str, tuple[str, str | None]]:
    """key -> (the store's ticker, the rules text) for every contract in one archived listing.

    Kalshi: the key and the ticker are the market ticker, the text is `rules_primary`. Polymarket: the key
    is the market slug, the ticker is the Yes token, the text is `description`. A Polymarket market with no
    slug is left out: its contract then shows in the report as never seen in a capture.
    """
    import json

    out: dict[str, tuple[str, str | None]] = {}
    if venue == "kalshi":
        for event in payload["events"]:
            for market in event["markets"]:
                out[str(market["ticker"])] = (str(market["ticker"]), market.get("rules_primary") or None)
    elif venue == "polymarket":
        for event in payload:
            for market in event["markets"]:
                if not market.get("slug"):  # cannot be matched to the appendix; it stays "never seen"
                    continue
                names, tokens = json.loads(market["outcomes"]), json.loads(market["clobTokenIds"])
                out[str(market["slug"])] = (
                    str(tokens[names.index("Yes")]),
                    market.get("description") or None,
                )
    else:
        raise ValueError(f"unknown venue {venue!r}")
    return out


@dataclass(frozen=True)
class Capture:
    """One archived listing of one venue's event."""

    venue: str
    fetched_at: datetime
    raw_hash: str
    payload: Any


@dataclass(frozen=True)
class RulesChange:
    venue: str
    event: str
    key: str
    ticker: str
    team: str
    last_same: datetime | None  # the last capture whose text still matched the appendix
    first_seen: datetime  # the first capture whose text differed
    raw_hash: str  # of that capture's archived payload
    found_sha256: str


@dataclass(frozen=True)
class Reading:
    """One capture's rules text for one contract: "same" as the appendix, "differs" or "missing"."""

    at: datetime
    state: str
    raw_hash: str


def rules_changes(
    captures: Iterable[Capture], listed: Mapping[tuple[str, str], Listed]
) -> tuple[list[RulesChange], dict[str, Any]]:
    """The first capture at which each contract's rules text differs from the appendix, and what was read.

    A contract that a capture does not list (a venue stops listing a closed contract) is not a change, and
    neither is a listed contract with no rules text: that costs the contract the issue scored on that
    capture and no other (`rules_at`).
    """
    last_same: dict[tuple[str, str], datetime] = {}
    changed: dict[tuple[str, str], RulesChange] = {}
    seen: dict[tuple[str, str], int] = {}
    tickers: dict[tuple[str, str], tuple[str, str]] = {}  # (venue, store ticker) -> (venue, appendix key)
    last_seen: dict[tuple[str, str], datetime] = {}
    latest: dict[str, datetime] = {}
    count = 0
    blank = 0
    for capture in sorted(captures, key=lambda c: (c.fetched_at, c.venue, c.raw_hash)):
        count += 1
        present = listing_rules(capture.venue, capture.payload)
        latest[capture.venue] = capture.fetched_at
        for key, (ticker, text) in present.items():
            entry = listed.get((capture.venue, key))
            if entry is None:
                continue
            where = (capture.venue, key)
            seen[where] = seen.get(where, 0) + 1
            tickers[(capture.venue, ticker)] = where
            last_seen[where] = capture.fetched_at
            if where in changed:
                continue
            if text is None:
                blank += 1
                continue
            found = sha256_hex(text.encode())
            if found == entry.sha256:
                last_same[where] = capture.fetched_at
                continue
            changed[where] = RulesChange(
                capture.venue,
                entry.event,
                key,
                ticker,
                entry.team,
                last_same.get(where),
                capture.fetched_at,
                capture.raw_hash,
                found,
            )
    summary = {
        "captures_read": count,
        "contracts_listed": len(listed),
        "contracts_seen": len(seen),
        "readings_with_no_rules_text": blank,
        "contracts_never_seen": sorted(f"{v}:{k}" for v, k in set(listed) - set(seen)),
        # a venue's events are listed by separate calls of one capture, minutes apart at most
        "contracts_gone_from_the_latest_listings": sorted(
            f"{v}:{k}" for (v, k), at in last_seen.items() if latest[v] - at > GONE_AFTER
        ),
        "latest_listing_utc": {venue: at.isoformat() for venue, at in sorted(latest.items())},
        "appendix_tickers": sorted([venue, ticker] for venue, ticker in tickers),
        "note": "each contract's own rules text is compared (Kalshi `rules_primary`, Polymarket "
        "`description`); Kalshi's second rules field and a venue's general contract-terms document are "
        "not compared",
    }
    return [changed[key] for key in sorted(changed)], summary


def excluded_at(changes: Sequence[RulesChange], cutoff: datetime) -> dict[tuple[str, str], RulesChange]:
    """(venue, store ticker) -> the change, for contracts excluded from an issue with this cutoff.

    Once a different text is seen the contract is excluded from then on: from every issue whose cutoff is
    at or after the capture that first showed it, whatever later captures show.
    """
    return {(c.venue, c.ticker): c for c in changes if c.first_seen <= cutoff}


def rules_readings(
    captures: Iterable[Capture], listed: Mapping[tuple[str, str], Listed]
) -> dict[tuple[str, str], list[Reading]]:
    """(venue, store ticker) -> what each capture that listed the contract showed, oldest first."""
    found: dict[tuple[str, str], list[Reading]] = {}
    for capture in sorted(captures, key=lambda c: (c.fetched_at, c.venue, c.raw_hash)):
        for key, (ticker, text) in listing_rules(capture.venue, capture.payload).items():
            entry = listed.get((capture.venue, key))
            if entry is None:
                continue
            if text is None:
                state = "missing"
            else:
                state = "same" if sha256_hex(text.encode()) == entry.sha256 else "differs"
            found.setdefault((capture.venue, ticker), []).append(
                Reading(capture.fetched_at, state, capture.raw_hash)
            )
    return found


def rules_at(
    readings: Mapping[tuple[str, str], Sequence[Reading]], contract: tuple[str, str], book: datetime
) -> Reading | None:
    """The reading in the same capture as a book taken at `book`.

    A capture lists a venue's contracts and then fetches each one's book, so the book's listing is the
    venue's last one at or before the book and no more than `SAME_CAPTURE` before it. None when there is no
    such listing: the book's rules text cannot be shown.
    """
    held = None
    for reading in readings.get(contract, ()):
        if reading.at > book:
            break
        held = reading
    if held is None or book - held.at > SAME_CAPTURE:
        return None
    return held
