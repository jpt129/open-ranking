"""Market contest inputs (MK-01..03): archived books and editions turned into contest rows."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import polars as pl
import pytest

from cfp.forecast.rank_noise import published_probability
from cfp.markets.contest_inputs import (
    ISSUES_2026,
    coverage,
    eligibility,
    matched_rows,
    our_probabilities,
    venue_quotes,
)

CUT = datetime(2026, 12, 1, 23, 0, tzinfo=UTC)
SEEN = datetime(2026, 11, 25, 17, 0, tzinfo=UTC)


def catalogue() -> pl.DataFrame:
    rows = [
        ("kalshi", "K-A", "make_playoff", "A"),
        ("kalshi", "K-B", "make_playoff", "B"),
        ("kalshi", "K-A4", "top4_seed", "A"),
        ("kalshi", "K-X", "champion", "A"),  # not a contest event
        ("kalshi", "K-U", "make_playoff", None),  # no team mapped
        ("polymarket", "P-A", "make_playoff", "A"),
        ("polymarket", "P-C", "make_playoff", "C"),
    ]
    return pl.DataFrame(
        [
            {"venue": v, "ticker": t, "question": q, "team_id": team, "first_public_time": SEEN}
            for v, t, q, team in rows
        ],
        schema_overrides={"team_id": pl.String},
    )


def quotes() -> pl.DataFrame:
    def row(
        venue: str, ticker: str, minutes: float, bid: float | None, ask: float | None, kind: str = "book"
    ):
        return {
            "venue": venue,
            "ticker": ticker,
            "ts_utc": CUT - timedelta(minutes=minutes),
            "kind": kind,
            "bid": bid,
            "ask": ask,
        }

    return pl.DataFrame(
        [
            row("kalshi", "K-A", 12, 0.60, 0.62),
            row("kalshi", "K-A", 70, 0.10, 0.12),  # an older book: the last one before the cutoff counts
            row("kalshi", "K-A", -5, 0.90, 0.92),  # after the cutoff: never used
            row("kalshi", "K-A", 3, 0.01, 0.99, kind="top"),  # listing quotes are not order books
            row("kalshi", "K-B", 12, None, 0.01),
            row("kalshi", "K-A4", 45, 0.30, 0.32),
            row("kalshi", "K-X", 12, 0.20, 0.22),
            row("kalshi", "K-U", 12, 0.20, 0.22),
            row("polymarket", "P-A", 12, 0.60, 0.70),
            # P-C has no book at all
        ],
        schema_overrides={"bid": pl.Float64, "ask": pl.Float64},
    )


def edition(**changes: Any) -> dict[str, Any]:
    teams = [
        {"team_id": "A", "p_field": 0.7, "bye_paths": 2500},
        {"team_id": "B", "p_field": 0.00005, "bye_paths": 0},
    ]
    doc: dict[str, Any] = {
        "edition_id": "scw-2026-r05-tminus60-e1",
        "mode": "live",
        "dry_run": False,
        "supersedes": None,
        "cutoff_utc": CUT.isoformat(),
        "final_field_error": None,
        "final_field": {
            "market_contest": "eligible",
            "conditional_on_pairings": False,
            "paths": 10000,
            "forecast": {"teams": teams},
        },
    }
    return doc | changes


def test_only_archived_books_of_the_two_events_with_a_team_become_quotes() -> None:
    found = venue_quotes(quotes(), catalogue())
    assert {(q.venue, q.team_id, q.event) for q in found} == {
        ("kalshi", "A", "make_playoff"),
        ("kalshi", "B", "make_playoff"),
        ("kalshi", "A", "top4_seed"),
        ("polymarket", "A", "make_playoff"),
        ("polymarket", "C", "make_playoff"),  # a contract with no book is still a contract
    }
    assert sum(q.ts is None for q in found) == 1
    assert all(q.bid != 0.01 for q in found)  # the listing row was not read


def test_coverage_counts_each_filter_and_computes_no_score() -> None:
    table = coverage(venue_quotes(quotes(), catalogue()), CUT)
    assert table[("kalshi", "make_playoff")] == {"contracts": 2, "qualifies": 1, "one_sided": 1}
    assert table[("kalshi", "top4_seed")] == {"contracts": 1, "qualifies": 0, "stale": 1}
    assert table[("polymarket", "make_playoff")] == {
        "contracts": 2,
        "qualifies": 0,
        "wide": 1,
        "no_quote_by_cutoff": 1,
    }


def test_an_edition_counts_only_if_first_live_delivered_and_unconditional() -> None:
    assert eligibility(edition()) == (True, "eligible")
    assert eligibility(edition(mode="replay"))[0] is False
    assert eligibility(edition(dry_run=True))[0] is False
    assert eligibility(edition(supersedes="scw-2026-r05-tminus60-e1"))[0] is False
    undelivered = edition(final_field=None, final_field_error="FieldError: 48 pairing scenarios are too many")
    assert eligibility(undelivered) == (False, "FieldError: 48 pairing scenarios are too many")
    conditional = edition()
    conditional["final_field"]["market_contest"] = "excluded: the field forecast is conditional on pairings"
    assert eligibility(conditional) == (False, "excluded: the field forecast is conditional on pairings")


def test_our_probabilities_are_the_published_ones() -> None:
    ours = our_probabilities(edition())
    assert ours[("A", "make_playoff")] == 0.7
    assert ours[("A", "top4_seed")] == published_probability(2500, 10000)
    assert ours[("B", "top4_seed")] == published_probability(0, 10000)  # never printed as 0


def test_rows_for_the_contest() -> None:
    outcomes = {("A", "make_playoff"): True, ("A", "top4_seed"): False, ("B", "make_playoff"): False}
    rows, report = matched_rows(edition(), venue_quotes(quotes(), catalogue()), outcomes)
    by_key = {(r.team_id, r.event): r for r in rows}
    a = by_key[("A", "make_playoff")]
    assert (a.horizon, a.ours, a.outcome) == ("issue2", 0.7, True)
    assert a.venues == {"kalshi": pytest.approx(0.61)}  # Polymarket's book is ten points wide
    assert by_key[("B", "make_playoff")].venues == {}  # one-sided: unmatched, counted by the contest
    assert by_key[("A", "top4_seed")].venues == {}
    # Polymarket lists C, but the edition gives C no probability: counted, never guessed
    assert report["no_probability"] == [{"team_id": "C", "event": "make_playoff"}]
    assert {e["reason"] for e in report["excluded_quotes"]} == {
        "one_sided",
        "stale",
        "wide",
        "no_quote_by_cutoff",
    }


def test_rows_need_an_eligible_edition_a_known_cutoff_and_every_outcome() -> None:
    found = venue_quotes(quotes(), catalogue())
    with pytest.raises(ValueError, match="not eligible"):
        matched_rows(edition(mode="replay"), found, {})
    with pytest.raises(ValueError, match="not one of the pilot's issues"):
        matched_rows(edition(cutoff_utc="2026-12-02T23:00:00+00:00"), found, {})
    with pytest.raises(ValueError, match="no outcome"):
        matched_rows(edition(), found, {})
    assert (
        ISSUES_2026[datetime(2026, 12, 6, 7, 0, tzinfo=UTC)]
        == ISSUES_2026[datetime(2026, 12, 6, 16, 0, tzinfo=UTC)]
    )


def test_the_top_four_probability_is_the_edition_s_own_publishing_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Clarification 5: bye paths over paths, none and all half a path short; no second copy of the rule."""
    import inspect

    from cfp.markets import contest_inputs

    doc = edition()
    doc["final_field"]["paths"] = 10000
    doc["final_field"]["forecast"]["teams"] = [
        {"team_id": "none", "p_field": 0.5, "bye_paths": 0},
        {"team_id": "some", "p_field": 0.5, "bye_paths": 2500},
        {"team_id": "all", "p_field": 0.5, "bye_paths": 10000},
    ]
    ours = our_probabilities(doc)
    assert ours[("none", "top4_seed")] == 0.5 / 10000
    assert ours[("some", "top4_seed")] == 0.25
    assert ours[("all", "top4_seed")] == 1 - 0.5 / 10000

    asked: list[tuple[int, int]] = []

    def spy(count: int, n: int) -> float:
        asked.append((count, n))
        return 0.123

    monkeypatch.setattr(contest_inputs, "published_probability", spy)
    again = our_probabilities(doc)
    assert asked == [(0, 10000), (2500, 10000), (10000, 10000)]
    assert {again[(team, "top4_seed")] for team in ("none", "some", "all")} == {0.123}
    assert contest_inputs.published_probability is spy
    source = inspect.getsource(contest_inputs.our_probabilities)
    assert "0.5" not in source  # the rule is written once, in cfp.forecast.rank_noise
    assert "min(" not in source
