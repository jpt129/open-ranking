"""Market contest core (MK-01..03): filters, the median-venue benchmark, clipped paired log loss."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import pytest

from cfp.markets.contest import (
    CLIP,
    ContestError,
    Matched,
    VenueQuote,
    benchmark,
    contest,
    prereg_in_force,
    qualify,
)

CUT = datetime(2026, 12, 1, 23, 0, tzinfo=UTC)


def quote(venue: str, minutes: float, bid: float | None, ask: float | None, team: str = "A") -> VenueQuote:
    return VenueQuote(venue, team, "make_playoff", CUT - timedelta(minutes=minutes), bid, ask)


def test_quote_filters() -> None:
    quotes = [
        quote("kalshi", 40, 0.50, 0.52),  # older book of the same contract: superseded, not an exclusion
        quote("kalshi", 5, 0.60, 0.64),
        quote("polymarket", 31, 0.60, 0.62),  # stale
        quote("wide", 1, 0.60, 0.66),  # spread above five points
        quote("onesided", 1, None, 0.66),
        quote("late", -1, 0.60, 0.62),  # after the cutoff: never read
        quote("edge", 30, 0.10, 0.15),  # exactly 30 minutes and exactly five points both qualify
    ]
    kept, excluded = qualify(quotes, CUT)
    assert kept == {
        ("kalshi", "A", "make_playoff"): pytest.approx(0.62),
        ("edge", "A", "make_playoff"): pytest.approx(0.125),
    }
    assert {(e["venue"], e["reason"]) for e in excluded} == {
        ("polymarket", "stale"),
        ("wide", "wide"),
        ("onesided", "one_sided"),
        ("late", "no_quote_by_cutoff"),
    }
    with pytest.raises(ContestError, match="bid above ask"):
        qualify([quote("x", 1, 0.7, 0.6)], CUT)


def test_benchmark_is_the_median_qualifying_venue() -> None:
    assert benchmark({"a": 0.2}) == 0.2
    assert benchmark({"a": 0.2, "b": 0.4}) == pytest.approx(0.3)
    assert benchmark({"a": 0.2, "b": 0.9, "c": 0.4}) == 0.4
    assert benchmark({}) is None


def test_clip_counts() -> None:
    rows = [
        Matched("A", "make_playoff", "issue2", 1.0, {"kalshi": 0.99}, True),  # ours clipped high
        Matched("B", "make_playoff", "issue2", 0.0, {"kalshi": 0.0000001}, False),  # both clipped low
        Matched("C", "make_playoff", "issue2", 0.5, {"kalshi": 0.5}, True),
    ]
    out = contest(rows)
    assert out["clips"] == {"ours": 2, "benchmark": 1}
    assert out["raw_total"]["ours"] == pytest.approx(1.5)  # raw probabilities are kept as published
    assert out["ours"]["log_loss"] == pytest.approx((2 * -math.log(1 - CLIP[0]) + math.log(2)) / 3)
    assert math.isfinite(out["paired"]["log_loss_difference"])


def test_paired_ll_vs_median_venue() -> None:
    rows = [
        Matched("A", "make_playoff", "issue2", 0.8, {"kalshi": 0.6, "polymarket": 0.7}, True),
        Matched("B", "make_playoff", "issue2", 0.3, {"kalshi": 0.2}, False),
        Matched("C", "make_playoff", "issue2", 0.5, {}, True),  # no qualifying venue: unmatched, counted
    ]
    out = contest(rows)
    ours = (-math.log(0.8) - math.log(0.7)) / 2
    market = (-math.log(0.65) - math.log(0.8)) / 2
    assert out["matched"] == 2
    assert out["unmatched"] == 1
    assert out["ours"]["log_loss"] == pytest.approx(ours)
    assert out["benchmark"]["log_loss"] == pytest.approx(market)
    assert out["paired"]["log_loss_difference"] == pytest.approx(ours - market)  # negative: ours better
    assert out["ours"]["brier"] == pytest.approx((0.04 + 0.09) / 2)
    assert out["venues"]["polymarket"]["n"] == 1
    assert out["venues"]["kalshi"]["log_loss"] == pytest.approx((-math.log(0.6) - math.log(0.8)) / 2)
    assert out["label"] == "pilot: one season; no claim"


def test_repeated_issues_are_averaged_within_team_event_and_horizon() -> None:
    twice = [
        Matched("A", "make_playoff", "selection_day", 0.9, {"kalshi": 0.5}, True),
        Matched("A", "make_playoff", "selection_day", 0.5, {"kalshi": 0.5}, True),
        Matched("B", "make_playoff", "selection_day", 0.5, {"kalshi": 0.5}, False),
    ]
    out = contest(twice)
    team_a = (-math.log(0.9) - math.log(0.5)) / 2
    assert out["matched"] == 3
    assert out["units"] == 2  # two team-event-horizon units, each weighing the same
    assert out["ours"]["log_loss"] == pytest.approx((team_a + math.log(2)) / 2)


def test_prereg_hash_precedes_first_issue() -> None:
    first = datetime(2026, 11, 29, 7, 0, tzinfo=UTC)
    assert prereg_in_force(first - timedelta(hours=1), first) is True
    assert prereg_in_force(first, first) is False  # it must be public before the cutoff, not at it
    assert prereg_in_force(None, first) is False  # never hashed: the contest is not run
    assert contest([], prereg_posted=None, first_cutoff=first) == {
        "status": "market contest not run",
        "reason": "the preregistration was not hashed before the first scored issue",
    }


def test_report_is_split_by_event_and_horizon_with_venue_coverage() -> None:
    rows = [
        Matched("A", "make_playoff", "issue2", 0.8, {"kalshi": 0.6, "polymarket": 0.7}, True),
        Matched("B", "make_playoff", "issue2", 0.3, {"kalshi": 0.2}, False),
        Matched("C", "make_playoff", "issue34", 0.5, {"polymarket": 0.4}, True),
        Matched("A", "top4_seed", "issue2", 0.4, {"polymarket": 0.5}, False),
        Matched("D", "make_playoff", "issue2", 0.5, {}, True),
    ]
    out = contest(rows)
    field = out["events"]["make_playoff"]
    assert (field["matched"], field["unmatched"], field["units"]) == (3, 1, 3)
    # the report states how many rows rest on one venue, and which, and how many on both
    assert field["venue_coverage"] == {"both": 1, "kalshi only": 1, "polymarket only": 1}
    assert set(field["horizons"]) == {"issue2", "issue34"}
    assert field["horizons"]["issue34"]["matched"] == 1
    assert out["events"]["top4_seed"]["venue_coverage"] == {"both": 0, "polymarket only": 1}
    # the secondary event never enters the primary event's numbers
    only_field = contest([r for r in rows if r.event == "make_playoff"])
    assert field["paired"] == only_field["paired"]


def test_contested_rows_are_those_with_the_benchmark_between_5_and_95_percent() -> None:
    rows = [
        Matched("A", "make_playoff", "issue2", 0.8, {"kalshi": 0.65}, True),
        Matched("B", "make_playoff", "issue2", 0.02, {"kalshi": 0.04}, False),  # benchmark below 0.05
        Matched("C", "make_playoff", "issue2", 0.9, {"kalshi": 0.95}, True),  # 0.95 is inside
        Matched("D", "make_playoff", "issue2", 0.99, {"kalshi": 0.97}, True),
    ]
    contested = contest(rows)["events"]["make_playoff"]["contested"]
    assert contested["n"] == 2
    expected = ((-math.log(0.8) + math.log(0.65)) + (-math.log(0.9) + math.log(0.95))) / 2
    assert contested["log_loss_difference"] == pytest.approx(expected)


def test_interval_resamples_teams_with_a_recorded_seed() -> None:
    rows = [
        Matched(f"T{i}", "make_playoff", "issue2", 0.5 + i / 40, {"kalshi": 0.5}, i % 2 == 0)
        for i in range(12)
    ]
    first = contest(rows)["events"]["make_playoff"]["interval"]
    again = contest(rows)["events"]["make_playoff"]["interval"]
    assert first == again  # the same seed gives the same interval
    assert (first["seed"], first["resamples"], first["level"]) == (2026, 10000, 0.95)
    point = contest(rows)["events"]["make_playoff"]["paired"]["log_loss_difference"]
    assert first["low"] < point < first["high"]
    assert "understates" in first["caveat"]
    one = contest(rows[:1])["events"]["make_playoff"]["interval"]
    assert one["low"] is None  # one team cannot be resampled
