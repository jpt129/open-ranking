"""The preregistration's checks (MK-02): hash and token time before scoring; rules text against the appendix.

The listings and rules texts here are made up. The preregistration file and its token are the real ones.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from cfp.common.timestamp import TokenError, token_info
from cfp.markets.prereg import (
    CLARIFICATIONS_SHA256_2026,
    SHA256_2026,
    Capture,
    appendix,
    excluded_at,
    listing_rules,
    rules_at,
    rules_changes,
    rules_readings,
    verify,
)

ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "docs" / "PREREGISTRATION_2026.md"
TOKEN = ROOT / "docs" / "proofs" / "PREREGISTRATION_2026.tsr"
ISSUE_1 = datetime(2026, 11, 29, 7, 0, tzinfo=UTC)


def der(tag: int, body: bytes) -> bytes:
    size = len(body)
    head = (
        bytes([size])
        if size < 0x80
        else bytes([0x80 | len(size.to_bytes(4, "big").lstrip(b"\0"))])
        + (size.to_bytes(4, "big").lstrip(b"\0"))
    )
    return bytes([tag]) + head + body


def made_token(digest: str, at: str, status: int = 0, padding: int = 0) -> bytes:
    """A timestamp response shaped as RFC 3161 gives it, with no signature worth the name."""
    sha256 = der(0x06, bytes.fromhex("608648016503040201"))
    imprint = der(0x30, der(0x30, sha256 + der(0x05, b"")) + der(0x04, bytes.fromhex(digest)))
    info = der(
        0x30,
        der(0x02, b"\x01")
        + der(0x06, bytes.fromhex("2a0304"))
        + imprint
        + der(0x02, b"\x0a\xb9")
        + der(0x18, at.encode())
        + der(0x01, b"\xff"),
    )
    content = der(0x30, der(0x06, bytes.fromhex("2a864886f70d0109100104")) + der(0xA0, der(0x04, info)))
    signed = der(
        0x30,
        der(0x02, b"\x03") + der(0x31, der(0x30, sha256)) + content + der(0x31, b"\0" * padding),
    )
    token = der(0x30, der(0x06, bytes.fromhex("2a864886f70d010702")) + der(0xA0, signed))
    return der(0x30, der(0x30, der(0x02, bytes([status]))) + token)


def test_the_real_file_and_token_are_in_force_before_issue_1() -> None:
    got = verify(PREREG.read_bytes(), TOKEN.read_bytes(), ISSUE_1)
    assert got["in_force"] is True
    assert got["sha256"] == SHA256_2026
    assert got["token_time_utc"] == "2026-11-27T22:00:34+00:00"
    assert "openssl ts -verify" in got["token_check"]
    assert "not checked" in got["token_check"]


def test_the_clarifications_note_is_the_hashed_one_and_precedes_issue_1() -> None:
    note = ROOT / "docs" / "PREREGISTRATION_2026_CLARIFICATIONS.md"
    token = ROOT / "docs" / "proofs" / "PREREGISTRATION_2026_CLARIFICATIONS.tsr"
    assert CLARIFICATIONS_SHA256_2026 == "856e026d386494d491f7f2aa31dfadedbb997143171e17f14c7badf5772229bc"
    got = verify(note.read_bytes(), token.read_bytes(), ISSUE_1, expected=CLARIFICATIONS_SHA256_2026)
    assert got["in_force"] is True
    assert got["sha256"] == CLARIFICATIONS_SHA256_2026
    assert got["token_time_utc"] == "2026-11-28T03:05:48+00:00"
    assert datetime.fromisoformat(got["token_time_utc"]) < ISSUE_1
    # the note leaves the preregistration as it was, and says which file it reads
    assert SHA256_2026 in note.read_text()
    assert (
        verify(note.read_bytes() + b"\n", token.read_bytes(), ISSUE_1, CLARIFICATIONS_SHA256_2026)["in_force"]
        is False
    )


def test_a_made_token_is_read() -> None:
    digest = hashlib.sha256(b"text").hexdigest()
    for padding in (0, 300):  # short and long DER lengths
        assert token_info(made_token(digest, "20261127220034Z", padding=padding)) == (
            digest,
            datetime(2026, 11, 27, 22, 0, 34, tzinfo=UTC),
        )
    assert token_info(made_token(digest, "20261127220034.25Z"))[1].second == 34
    with pytest.raises(TokenError, match="not granted"):
        token_info(made_token(digest, "20261127220034Z", status=2))
    with pytest.raises(TokenError):
        token_info(b"not a token")
    with pytest.raises(TokenError):
        token_info(made_token(digest, "20261127220034Z")[:-40])


@pytest.mark.parametrize(
    ("text", "token", "reason"),
    [
        (b"text, edited", made_token(hashlib.sha256(b"text").hexdigest(), "20261127220034Z"), "not the one"),
        (b"text", None, "no timestamp token"),
        (b"text", b"garbage", "cannot be read"),
        (b"text", made_token(hashlib.sha256(b"other").hexdigest(), "20261127220034Z"), "another hash"),
        (b"text", made_token(hashlib.sha256(b"text").hexdigest(), "20261129070000Z"), "not posted before"),
        (b"text", made_token(hashlib.sha256(b"text").hexdigest(), "20261130120000Z"), "not posted before"),
        (
            b"text",
            made_token(hashlib.sha256(b"text").hexdigest(), "20261127220034Z", status=2),
            "not granted",
        ),
    ],
)
def test_anything_short_of_hash_and_time_is_not_in_force(
    text: bytes, token: bytes | None, reason: str
) -> None:
    got = verify(text, token, ISSUE_1, expected=hashlib.sha256(b"text").hexdigest())
    assert got["in_force"] is False
    assert reason in got["reason"]


def test_a_matching_made_token_is_in_force() -> None:
    digest = hashlib.sha256(b"text").hexdigest()
    got = verify(b"text", made_token(digest, "20261129065959Z"), ISSUE_1, expected=digest)
    assert got["in_force"] is True
    assert got["token_time_utc"] == "2026-11-29T06:59:59+00:00"


def test_the_real_appendix_lists_every_contract() -> None:
    listed = appendix(PREREG.read_text())
    counts: dict[tuple[str, str], int] = {}
    for entry in listed.values():
        counts[(entry.venue, entry.event)] = counts.get((entry.venue, entry.event), 0) + 1
    assert counts == {
        ("kalshi", "make_playoff"): 61,
        ("kalshi", "top4_seed"): 52,
        ("polymarket", "make_playoff"): 50,
        ("polymarket", "top4_seed"): 50,
    }
    alabama = listed[("kalshi", "KXNCAAFPLAYOFF-26-ALA")]
    assert alabama.team == "Alabama"
    assert (
        alabama.sha256
        == hashlib.sha256(
            b"If Alabama is one of the teams to qualify for the College Football Playoffs, "
            b"then the market resolves to Yes."
        ).hexdigest()
    )


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


K_RULES = {"K-A": "If A qualifies, then the market resolves to Yes.", "K-B": "If B qualifies, then Yes."}
P_RULES = 'This market will resolve "Yes" if the listed team is selected.'
MADE_APPENDIX = "\n".join(
    [
        "# A made-up preregistration",
        "| `NOT-A-CONTRACT` | X | `" + "0" * 64 + "` |",
        "## Appendix: contracts and their rules as captured",
        "### Kalshi: Team makes the 12-team field (primary)",
        "| Contract | Team | Rules text as captured | SHA-256 of the rules text |",
        "|---|---|---|---|",
        f"| `K-A` | Team A | {K_RULES['K-A']} | `{sha(K_RULES['K-A'])}` |",
        f"| `K-B` | Team B | {K_RULES['K-B']} | `{sha(K_RULES['K-B'])}` |",
        "### Polymarket: Team is a top-four seed (secondary)",
        "| Contract (market slug) | Team | SHA-256 of the rules text |",
        "|---|---|---|",
        f"| `will-a-be-top-four` | Team A | `{sha(P_RULES)}` |",
    ]
)
START = datetime(2026, 11, 28, 0, 0, tzinfo=UTC)


def kalshi(rules: dict[str, str | None]) -> dict[str, Any]:
    return {"events": [{"markets": [{"ticker": t, "rules_primary": text} for t, text in rules.items()]}]}


def polymarket(text: str | None) -> list[dict[str, Any]]:
    market = {
        "slug": "will-a-be-top-four",
        "outcomes": json.dumps(["No", "Yes"]),
        "clobTokenIds": json.dumps(["111", "222"]),
        "description": text,
    }
    return [{"markets": [market]}]


def capture(venue: str, hours: float, payload: Any) -> Capture:
    return Capture(venue, START + timedelta(hours=hours), sha(f"{venue}{hours}"), payload)


def test_the_made_appendix_and_listings_are_read() -> None:
    listed = appendix(MADE_APPENDIX)
    assert sorted(listed) == [("kalshi", "K-A"), ("kalshi", "K-B"), ("polymarket", "will-a-be-top-four")]
    assert listed[("polymarket", "will-a-be-top-four")].event == "top4_seed"
    assert listing_rules("kalshi", kalshi(dict(K_RULES))) == {
        "K-A": ("K-A", K_RULES["K-A"]),
        "K-B": ("K-B", K_RULES["K-B"]),
    }
    # the store's ticker for a Polymarket contract is its Yes token
    assert listing_rules("polymarket", polymarket(P_RULES)) == {"will-a-be-top-four": ("222", P_RULES)}
    with pytest.raises(ValueError, match="twice"):
        appendix(MADE_APPENDIX + "\n" + MADE_APPENDIX.splitlines()[-1])
    with pytest.raises(ValueError, match="no contract"):
        appendix("# nothing\n## Appendix: empty\n")


def test_unchanged_rules_text_gives_no_change() -> None:
    captures = [capture("kalshi", h, kalshi(dict(K_RULES))) for h in range(5)]
    captures += [capture("polymarket", h, polymarket(P_RULES)) for h in range(5)]
    changes, summary = rules_changes(captures, appendix(MADE_APPENDIX))
    assert changes == []
    assert summary["captures_read"] == 10
    assert summary["contracts_seen"] == 3
    assert summary["contracts_never_seen"] == []
    assert "not compared" in summary["note"]


def test_a_changed_rules_text_is_found_at_its_first_capture_and_excluded_from_then_on() -> None:
    edited = dict(K_RULES) | {"K-B": K_RULES["K-B"] + " Unless the committee changes its mind."}
    captures = [
        capture("kalshi", 3, kalshi(edited)),  # out of order on purpose
        capture("kalshi", 0, kalshi(dict(K_RULES))),
        capture("kalshi", 1, kalshi(dict(K_RULES))),
        capture("kalshi", 2, kalshi(edited)),
        capture("kalshi", 4, kalshi(dict(K_RULES))),  # changed back: still excluded from the change onward
        capture("polymarket", 0, polymarket(P_RULES)),
        capture("polymarket", 1, polymarket(None)),  # the text is gone for one capture: not a change
        capture("polymarket", 2, polymarket(P_RULES)),
    ]
    changes, summary = rules_changes(captures, appendix(MADE_APPENDIX))
    assert [(c.venue, c.key) for c in changes] == [("kalshi", "K-B")]
    (kb,) = changes
    assert kb.last_same == START + timedelta(hours=1)
    assert kb.first_seen == START + timedelta(hours=2)
    assert kb.found_sha256 == sha(edited["K-B"])
    assert kb.raw_hash == sha("kalshi2")
    assert kb.event == "make_playoff"
    assert summary["captures_read"] == 8
    assert summary["readings_with_no_rules_text"] == 1
    # an issue whose cutoff is before the change keeps the contract; one at or after it does not
    assert excluded_at(changes, START + timedelta(hours=1, minutes=30)) == {}
    assert excluded_at(changes, START + timedelta(hours=2)) == {("kalshi", "K-B"): kb}
    assert excluded_at(changes, START + timedelta(hours=30)).keys() == {("kalshi", "K-B")}

    # the text in the same capture as a book: the venue's last listing at or before it, minutes earlier
    read = rules_readings(captures, appendix(MADE_APPENDIX))
    minute = timedelta(minutes=1)
    assert [r.state for r in read[("kalshi", "K-B")]] == ["same", "same", "differs", "differs", "same"]
    assert [r.state for r in read[("polymarket", "222")]] == ["same", "missing", "same"]
    assert rules_at(read, ("polymarket", "222"), START + minute).state == "same"
    gone = rules_at(read, ("polymarket", "222"), START + timedelta(hours=1) + minute)
    assert (gone.state, gone.at, gone.raw_hash) == ("missing", START + timedelta(hours=1), sha("polymarket1"))
    assert rules_at(read, ("polymarket", "222"), START + timedelta(hours=2) + minute).state == "same"
    assert rules_at(read, ("polymarket", "222"), START - minute) is None  # no capture yet
    assert rules_at(read, ("polymarket", "222"), START + timedelta(hours=5)) is None  # not the same capture
    assert rules_at(read, ("kalshi", "K-NEVER"), START + minute) is None


def test_a_contract_a_capture_stops_listing_is_not_a_change() -> None:
    captures = [
        capture("kalshi", 0, kalshi(dict(K_RULES))),
        capture(
            "kalshi", 1, kalshi({"K-A": K_RULES["K-A"], "K-NEW": "a contract the appendix does not list"})
        ),
    ]
    changes, summary = rules_changes(captures, appendix(MADE_APPENDIX))
    assert changes == []
    assert summary["contracts_never_seen"] == ["polymarket:will-a-be-top-four"]
