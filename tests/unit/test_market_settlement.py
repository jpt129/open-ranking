"""Venue settlements set beside the committee's announcement (preregistration, section 2). Made-up payloads.

A venue that settles a contract differently is reported. The outcome scored is still the announcement.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from cfp.ingest.errors import SourceError
from cfp.markets.settlement import compare, kalshi_results, polymarket_results


def kalshi(markets: list[tuple[str, str, str]]) -> dict[str, Any]:
    return {"events": [{"markets": [{"ticker": t, "status": s, "result": r} for t, s, r in markets]}]}


def polymarket(markets: list[tuple[str, bool, list[str] | None]]) -> list[dict[str, Any]]:
    return [
        {
            "markets": [
                {
                    "id": token,
                    "outcomes": json.dumps(["Yes", "No"]),
                    "clobTokenIds": json.dumps([token, f"{token}-no"]),
                    "closed": closed,
                    "outcomePrices": None if prices is None else json.dumps(prices),
                }
                for token, closed, prices in markets
            ]
        }
    ]


def test_kalshi_results_are_read() -> None:
    got = kalshi_results(
        kalshi(
            [
                ("K-A", "finalized", "yes"),
                ("K-B", "settled", "no"),
                ("K-C", "active", ""),
                ("K-D", "closed", ""),  # closed for trading, not settled yet
                ("K-E", "finalized", "void"),
            ]
        )
    )
    assert got == {"K-A": "yes", "K-B": "no", "K-C": None, "K-D": None, "K-E": "other: void"}
    with pytest.raises(SourceError, match="K-F"):
        kalshi_results(kalshi([("K-F", "active", "yes")]))  # a result on a contract still trading


def test_polymarket_results_are_read() -> None:
    got = polymarket_results(
        polymarket(
            [
                ("1", True, ["1", "0"]),
                ("2", True, ["0", "1"]),
                ("3", False, ["0.61", "0.39"]),
                ("4", True, ["0.5", "0.5"]),
            ]
        )
    )
    assert got == {"1": "yes", "2": "no", "3": None, "4": "other: 0.5/0.5"}
    with pytest.raises(SourceError, match="no settlement prices"):
        polymarket_results(polymarket([("5", True, None)]))
    payload = polymarket([("6", True, ["1", "0"])])
    payload[0]["markets"][0]["outcomes"] = json.dumps(["Up", "Down"])
    with pytest.raises(SourceError, match="Yes/No"):
        polymarket_results(payload)


OUTCOMES = {
    ("A", "make_playoff"): True,
    ("A", "top4_seed"): False,
    ("B", "make_playoff"): False,
    ("C", "make_playoff"): True,
}


def test_a_settlement_that_differs_is_reported_and_changes_no_outcome() -> None:
    before = dict(OUTCOMES)
    report = compare(
        {
            ("kalshi", "A", "make_playoff"): "yes",
            ("kalshi", "A", "top4_seed"): "no",
            ("kalshi", "B", "make_playoff"): "yes",  # the venue paid Yes; the committee left B out
            ("kalshi", "C", "make_playoff"): None,  # not settled yet
            ("polymarket", "A", "make_playoff"): "yes",
            ("polymarket", "C", "make_playoff"): "other: 0.5/0.5",
        },
        OUTCOMES,
        venues=("kalshi", "polymarket"),
    )
    assert before == OUTCOMES
    assert report["kalshi"]["status"] == "differs"
    assert report["kalshi"]["contracts"] == 4
    assert report["kalshi"]["settled"] == 3
    assert report["kalshi"]["not_settled"] == 1
    assert report["kalshi"]["agree"] == 2
    assert report["kalshi"]["differences"] == [
        {"team_id": "B", "event": "make_playoff", "venue_settled": "yes", "announced": "no"}
    ]
    assert report["polymarket"]["differences"] == [
        {"team_id": "C", "event": "make_playoff", "venue_settled": "other: 0.5/0.5", "announced": "yes"}
    ]
    assert "the outcome scored is the committee's announcement" in report["note"]


def test_a_venue_with_no_settlement_on_file_says_so() -> None:
    report = compare({("kalshi", "A", "make_playoff"): "yes"}, OUTCOMES, venues=("kalshi", "polymarket"))
    assert report["kalshi"]["status"] == "agrees"
    assert report["polymarket"] == {"status": "settlement not captured"}
    waiting = compare({("kalshi", "A", "make_playoff"): None}, OUTCOMES, venues=("kalshi",))
    assert waiting["kalshi"]["status"] == "nothing settled yet"


def test_a_settled_contract_with_no_outcome_is_an_error() -> None:
    with pytest.raises(ValueError, match="no outcome"):
        compare({("kalshi", "Z", "make_playoff"): "yes"}, OUTCOMES, venues=("kalshi",))
