"""The contest report (MK-01..03; docs/PREREGISTRATION_2026.md). Editions, books and outcomes are made up."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from cfp.markets.outcomes import Bracket, announced_bracket
from cfp.markets.prereg import NOT_RUN, Reading, RulesChange
from cfp.markets.report import HORIZONS, build, summary

ISSUE = {
    1: datetime(2026, 11, 29, 7, 0, tzinfo=UTC),
    2: datetime(2026, 12, 1, 23, 0, tzinfo=UTC),
    3: datetime(2026, 12, 6, 7, 0, tzinfo=UTC),
    4: datetime(2026, 12, 6, 16, 0, tzinfo=UTC),
}
SEEN = datetime(2026, 11, 25, 17, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
PREREG = {
    "in_force": True,
    "sha256": "ab" * 32,
    "token_time_utc": "2026-11-27T22:00:34+00:00",
    "reason": "hashed and timestamped before the first scored issue's cutoff",
    "token_check": "not checked by this command",
}
HEADER = "season,team_id,team,seed,in_field,source_url,second_source_url,first_public_utc,notes"
FILLERS = [f"F{n:02d}" for n in range(2, 12)]  # seeds 2 to 11


def bracket(tmp_path: Path) -> Bracket:
    """A is seed 1, B is seed 12, C and D are left out."""
    seeds = {"A": 1, "B": 12} | {team: seed for seed, team in enumerate(FILLERS, start=2)}
    lines = [HEADER]
    for team, seed in seeds.items():
        lines.append(
            f"2026,{team},Team {team},{seed},yes,https://collegefootballplayoff.com/news/x,"
            "https://www.ncaa.com/news/x,2026-12-06T17:30:00+00:00,"
        )
    path = tmp_path / "cfp_brackets.csv"
    path.write_text("\n".join(lines) + "\n")
    return announced_bracket(path, 2026)


def catalogue() -> pl.DataFrame:
    rows = [
        ("kalshi", "K-A", "make_playoff", "A"),
        ("kalshi", "K-B", "make_playoff", "B"),
        ("kalshi", "K-C", "make_playoff", "C"),
        ("kalshi", "K-D", "make_playoff", "D"),
        ("kalshi", "K-A4", "top4_seed", "A"),
        ("polymarket", "P-A", "make_playoff", "A"),
        ("polymarket", "P-C", "make_playoff", "C"),
        ("polymarket", "P-B4", "top4_seed", "B"),
    ]
    return pl.DataFrame(
        [
            {"venue": v, "ticker": t, "question": q, "team_id": team, "first_public_time": SEEN}
            for v, t, q, team in rows
        ]
    )


def book(
    venue: str, ticker: str, issue: int, bid: float | None, ask: float | None, minutes: float = 12
) -> dict:
    return {
        "venue": venue,
        "ticker": ticker,
        "ts_utc": ISSUE[issue] - timedelta(minutes=minutes),
        "kind": "book",
        "bid": bid,
        "ask": ask,
    }


def quotes() -> pl.DataFrame:
    rows = []
    for issue in (1, 2, 3, 4):
        rows += [
            book("kalshi", "K-A", issue, 0.90, 0.92),
            book("polymarket", "P-A", issue, 0.86, 0.88),
            book("kalshi", "K-B", issue, 0.30, 0.34),
            book("kalshi", "K-C", issue, 0.40, 0.44),
            book("polymarket", "P-C", issue, 0.40, 0.60),  # wide
            book("kalshi", "K-D", issue, None, 0.02),  # one-sided
            book("kalshi", "K-A4", issue, 0.50, 0.52, minutes=45),  # stale
            book("polymarket", "P-B4", issue, 0.01, 0.03),
        ]
    return pl.DataFrame(rows, schema_overrides={"bid": pl.Float64, "ask": pl.Float64})


def edition(issue: int, **changes: Any) -> dict[str, Any]:
    teams = [
        {"team_id": "A", "p_field": 0.95, "bye_paths": 6000},
        {"team_id": "B", "p_field": 0.40, "bye_paths": 0},
        {"team_id": "C", "p_field": 0.30, "bye_paths": 100},
        {"team_id": "E", "p_field": 0.20, "bye_paths": 0},  # no contract anywhere
    ]
    doc: dict[str, Any] = {
        "edition_id": f"scw-2026-i{issue}-e1",
        "product": "shadow_committee_weekly",
        "season": 2026,
        "mode": "live",
        "dry_run": False,
        "supersedes": None,
        "cutoff_utc": ISSUE[issue].isoformat(),
        "final_field_error": None,
        "final_field": {
            "market_contest": "eligible",
            "conditional_on_pairings": False,
            "paths": 10000,
            "forecast": {"teams": teams},
        },
        "rank_noise": {"pairwise": {"teams": ["B", "C", "E"], "last_at_large": "B"}},
    }
    return doc | changes


def editions() -> list[dict[str, Any]]:
    undelivered = edition(
        1, final_field=None, final_field_error="FieldError: 48 pairing scenarios are too many"
    )
    conditional = edition(4)
    conditional["final_field"]["market_contest"] = "excluded: the field forecast is conditional on pairings"
    return [
        undelivered,
        edition(2),
        edition(3),
        conditional,
        edition(2, edition_id="scw-2026-i2-e1-replay", mode="replay"),
        edition(3, edition_id="scw-2025-other", season=2025),  # another season: not this contest's
    ]


def made(tmp_path: Path, **over: Any) -> dict[str, Any]:
    given: dict[str, Any] = {
        "editions": editions(),
        "quotes": quotes(),
        "catalogue": catalogue(),
        "bracket": bracket(tmp_path),
        "prereg": PREREG,
    }
    return build(**(given | over))


def test_nothing_is_scored_unless_the_preregistration_is_in_force(tmp_path: Path) -> None:
    late = PREREG | {
        "in_force": False,
        "reason": "the hash was not posted before the first scored issue's cutoff",
    }
    report = made(tmp_path, prereg=late)
    assert report["status"] == NOT_RUN == "market contest not run"
    assert report["reason"] == late["reason"]
    assert report["preregistration"] == late
    assert not {"events", "paired", "ours", "benchmark", "issues", "bubble"} & set(report)
    assert "market contest not run" in summary(report)


def test_issues_scored_and_excluded_are_counted_side_by_side(tmp_path: Path) -> None:
    report = made(tmp_path)
    assert report["status"] == "scored"
    assert report["label"] == "pilot: one season; no claim"
    issues = report["issues"]
    # issues are counted, not editions: four pilot issues, two scored, two not
    assert (issues["scored"], issues["excluded"]) == (2, 2)
    assert [i["edition_id"] for i in issues["scored_editions"]] == ["scw-2026-i2-e1", "scw-2026-i3-e1"]
    reasons = {i["edition_id"]: i["reason"] for i in issues["excluded_issues"]}
    assert reasons == {
        "scw-2026-i1-e1": "FieldError: 48 pairing scenarios are too many",
        "scw-2026-i4-e1": "excluded: the field forecast is conditional on pairings",
    }
    assert [i["horizon"] for i in issues["excluded_issues"]] == ["issue1", "issue3_4"]
    # a replay edition of a scored issue is listed apart and raises no count
    assert issues["other_editions_not_counted"] == [
        {
            "edition_id": "scw-2026-i2-e1-replay",
            "cutoff_utc": ISSUE[2].isoformat(),
            "reason": "not a live issue (mode replay)",
        }
    ]
    assert not {"paired", "ours", "benchmark", "matched", "venues"} & set(report)  # no pooled score
    assert "no season-block interval" in report["intervals"]
    assert report["horizons"] == {"issue1": "no scored issue", "issue2": "scored", "issue3_4": "scored"}
    assert tuple(report["horizons"]) == HORIZONS


def test_a_pilot_issue_with_no_edition_is_listed(tmp_path: Path) -> None:
    report = made(tmp_path, editions=[edition(2)])
    assert (report["issues"]["scored"], report["issues"]["excluded"]) == (1, 3)
    assert [(i["cutoff_utc"], i["edition_id"], i["reason"]) for i in report["issues"]["excluded_issues"]] == [
        (ISSUE[1].isoformat(), None, "no edition on file"),
        (ISSUE[3].isoformat(), None, "no edition on file"),
        (ISSUE[4].isoformat(), None, "no edition on file"),
    ]
    assert report["horizons"]["issue3_4"] == "no scored issue"


def test_the_report_holds_what_the_preregistration_lists(tmp_path: Path) -> None:
    report = made(tmp_path)
    primary, secondary = report["events"]["make_playoff"], report["events"]["top4_seed"]
    # A has both venues; B and C have Kalshi only (Polymarket's C book is wide); D is one-sided: unmatched
    assert primary["venue_coverage"] == {"both": 2, "kalshi only": 4}
    assert (primary["matched"], primary["unmatched"]) == (6, 0)  # D has no probability in the edition
    assert secondary["venue_coverage"] == {"both": 0, "polymarket only": 2}
    assert (secondary["matched"], secondary["unmatched"]) == (2, 2)  # A's top-four book is stale
    assert set(primary["horizons"]) == {"issue2", "issue3_4"}
    assert set(primary["venues"]) == {"kalshi", "polymarket"}
    for block in (primary, secondary):
        assert {"clips", "contested", "interval", "paired", "ours", "benchmark", "raw_total"} <= set(block)
        assert block["ours"]["brier"] is not None
    assert primary["contested"]["n"] == 6
    assert secondary["contested"]["n"] == 0  # the benchmark is 0.02: outside 0.05 to 0.95
    assert primary["interval"]["seed"] == 2026

    by_issue = {i["edition_id"]: i for i in report["issues"]["scored_editions"]}
    two = by_issue["scw-2026-i2-e1"]
    assert two["horizon"] == "issue2"
    found = {(e["venue"], e["team_id"], e["event"]): e["reason"] for e in two["excluded_quotes"]}
    assert found == {
        ("polymarket", "C", "make_playoff"): "wide",
        ("kalshi", "D", "make_playoff"): "one_sided",
        ("kalshi", "A", "top4_seed"): "stale",
    }
    assert two["no_probability"] == [{"team_id": "D", "event": "make_playoff"}]
    # the probabilities as published, summed over every team of the edition, unclipped
    assert two["published_totals"] == {
        "teams": 4,
        "p_field": pytest.approx(0.95 + 0.40 + 0.30 + 0.20),
        "p_top4_seed": pytest.approx(0.6 + 0.00005 + 0.01 + 0.00005),
    }


def test_the_bubble_row_is_descriptive_and_uses_the_edition_s_cohort(tmp_path: Path) -> None:
    report = made(tmp_path)
    bubble = report["bubble"]
    assert bubble["label"].startswith("descriptive")
    assert "no conclusion" in bubble["label"]
    rows = {row["edition_id"]: row for row in bubble["issues"]}
    two = rows["scw-2026-i2-e1"]
    assert two["cohort"] == ["B", "C", "E"]
    assert two["n"] == 3
    assert two["in_field"] == 1  # B is seed 12; C and E are out
    assert two["mean_forecast"] == pytest.approx((0.40 + 0.30 + 0.20) / 3)
    assert two["brier"] == pytest.approx(((0.40 - 1) ** 2 + 0.30**2 + 0.20**2) / 3)
    assert two["benchmark"]["n"] == 2  # E has no contract
    assert two["benchmark"]["brier"] == pytest.approx(((0.32 - 1) ** 2 + 0.42**2) / 2)

    without = editions()
    without[1]["rank_noise"] = {"pairwise": None, "pairwise_error": "FieldError: no field today"}
    rows = {row["edition_id"]: row for row in made(tmp_path, editions=without)["bubble"]["issues"]}
    assert rows["scw-2026-i2-e1"] == {
        "edition_id": "scw-2026-i2-e1",
        "cohort": None,
        "reason": "FieldError: no field today",
    }


def change(first_seen: datetime) -> RulesChange:
    return RulesChange(
        "kalshi",
        "make_playoff",
        "K-A",
        "K-A",
        "Team A",
        first_seen - timedelta(hours=1),
        first_seen,
        "cd" * 32,
        "ef" * 32,
    )


def test_a_contract_whose_rules_text_changed_is_excluded_from_the_next_issue_on(tmp_path: Path) -> None:
    between = ISSUE[2] + timedelta(hours=5)
    report = made(tmp_path, changes=[change(between)], rules_summary={"captures_read": 9})
    by_issue = {i["edition_id"]: i for i in report["issues"]["scored_editions"]}
    kept = {(e["venue"], e["team_id"], e["event"]) for e in by_issue["scw-2026-i2-e1"]["excluded_quotes"]}
    assert ("kalshi", "A", "make_playoff") not in kept
    three = {(e["venue"], e["team_id"], e["event"]): e for e in by_issue["scw-2026-i3-e1"]["excluded_quotes"]}
    assert three[("kalshi", "A", "make_playoff")]["reason"] == "rules_text_changed"
    primary = report["events"]["make_playoff"]
    assert primary["horizons"]["issue2"]["venue_coverage"]["both"] == 1
    assert primary["horizons"]["issue3_4"]["venue_coverage"] == {
        "both": 0,
        "kalshi only": 2,
        "polymarket only": 1,
    }
    listed = report["rules_text"]["changes"]
    assert listed == [
        {
            "venue": "kalshi",
            "event": "make_playoff",
            "contract": "K-A",
            "team": "Team A",
            "last_same_utc": (between - timedelta(hours=1)).isoformat(),
            "first_seen_utc": between.isoformat(),
            "raw_hash": "cd" * 32,
            "found_sha256": "ef" * 32,
            "excluded_from": ["scw-2026-i3-e1"],
        }
    ]
    assert report["rules_text"]["captures_read"] == 9
    assert made(tmp_path)["rules_text"]["changes"] == []


def test_two_first_editions_of_one_issue_are_refused(tmp_path: Path) -> None:
    twice = [*editions(), edition(2, edition_id="scw-2026-i2-other")]
    with pytest.raises(ValueError, match="two first editions"):
        made(tmp_path, editions=twice)


def test_a_settlement_that_differs_is_reported_and_no_score_moves(tmp_path: Path) -> None:
    plain = made(tmp_path)
    assert plain["settlement"]["kalshi"] == {"status": "settlement not captured"}
    assert plain["settlement"]["polymarket"] == {"status": "settlement not captured"}
    settled = {
        ("kalshi", "A", "make_playoff"): "yes",
        ("kalshi", "C", "make_playoff"): "yes",  # the venue paid Yes on a team the committee left out
    }
    report = made(tmp_path, settlements=settled)
    assert report["settlement"]["kalshi"]["differences"] == [
        {"team_id": "C", "event": "make_playoff", "venue_settled": "yes", "announced": "no"}
    ]
    assert report["events"] == plain["events"]


def test_the_cross_check_and_the_sources_are_carried_into_the_report(tmp_path: Path) -> None:
    cross = {"status": "differs", "findings": [{"team_id": "B", "what": "seed"}], "release_id": "cfp-2026-06"}
    report = made(tmp_path, cross=cross)
    assert report["outcomes"]["source"] == "the bracket the committee announced (data/cfp_brackets.csv)"
    assert report["outcomes"]["bracket_sha256"] == bracket(tmp_path).sha256
    assert report["outcomes"]["field"]["A"] == 1
    assert report["outcomes"]["rules_cross_check"] == cross
    assert "never changes an outcome" in report["outcomes"]["note"]
    assert made(tmp_path)["outcomes"]["rules_cross_check"] == {"status": "not run"}


def test_inputs_are_not_changed_and_the_summary_reads_as_a_pilot(tmp_path: Path) -> None:
    given = editions()
    before = copy.deepcopy(given)
    text = summary(made(tmp_path, editions=given))
    assert given == before
    for phrase in (
        "pilot: one season; no claim",
        "issues scored 2; excluded 2",
        "not an issue of the contest: scw-2026-i2-e1-replay",
        "probabilities as published sum to",
        "no season-block interval",
        "with no probability in the edition",
        "paired Brier difference",
        "make_playoff",
        "top4_seed (secondary; reported separately)",
        "kalshi only",
        "contested",
        "clipped",
        "bubble",
        "descriptive",
        "settlement not captured",
        "not checked by this command",
    ):
        assert phrase in text, phrase


def test_unmatched_counts_a_contract_whose_team_has_no_probability(tmp_path: Path) -> None:
    primary = made(tmp_path)["events"]["make_playoff"]
    # D has a Kalshi contract and no probability in either scored edition
    assert (primary["unmatched"], primary["unmatched_no_probability"], primary["unmatched_total"]) == (
        0,
        2,
        2,
    )


def test_every_row_and_every_book_is_in_the_document(tmp_path: Path) -> None:
    two = made(tmp_path)["issues"]["scored_editions"][0]
    rows = {(r["team_id"], r["event"]): r for r in two["rows"]}
    a = rows[("A", "make_playoff")]
    assert a["ours"] == 0.95
    assert a["venues"] == {"kalshi": pytest.approx(0.91), "polymarket": pytest.approx(0.87)}
    assert a["benchmark"] == pytest.approx(0.89)
    assert a["outcome"] is True
    assert rows[("A", "top4_seed")]["venues"] == {}
    assert rows[("A", "top4_seed")]["benchmark"] is None
    books = {(b["venue"], b["ticker"]): b for b in two["books"]}
    assert len(books) == 8  # every contract's last book at or before the cutoff, kept or not
    wide = books[("polymarket", "P-C")]
    assert (wide["bid"], wide["ask"], wide["team_id"], wide["event"]) == (0.40, 0.60, "C", "make_playoff")
    assert wide["ts"] == (ISSUE[2] - timedelta(minutes=12)).isoformat()
    assert {"bid_size", "ask_size"} <= set(wide)


def test_a_contract_the_appendix_does_not_list_is_left_out_and_named(tmp_path: Path) -> None:
    every = {(r["venue"], r["ticker"]) for r in catalogue().iter_rows(named=True)}
    same = made(tmp_path, listed=every)
    assert same["events"] == made(tmp_path)["events"]
    assert same["contracts"] == {"compared": 8, "restricted_to_the_appendix": True, "not_in_the_appendix": []}
    report = made(tmp_path, listed=every - {("polymarket", "P-A")})  # listed by the venue after the hash
    assert report["contracts"]["not_in_the_appendix"] == [
        {"venue": "polymarket", "ticker": "P-A", "team_id": "A", "event": "make_playoff"}
    ]
    assert report["contracts"]["compared"] == 7
    assert report["events"]["make_playoff"]["venue_coverage"] == {"both": 0, "kalshi only": 6}
    assert made(tmp_path)["contracts"]["restricted_to_the_appendix"] is False


def test_the_contested_and_brier_differences_carry_intervals(tmp_path: Path) -> None:
    primary = made(tmp_path)["events"]["make_playoff"]
    assert primary["contested"]["interval"]["seed"] == 2026
    assert primary["contested"]["interval"]["low"] <= primary["contested"]["log_loss_difference"]
    assert primary["brier_interval"]["low"] <= primary["paired"]["brier_difference"]
    assert primary["paired"]["brier_difference"] <= primary["brier_interval"]["high"]


def readings(**states: str) -> dict[tuple[str, str], list[Reading]]:
    """A listing two minutes before every book; `states` names a contract's state as "<ticker>@<issue>"."""
    found: dict[tuple[str, str], list[Reading]] = {}
    for row in quotes().iter_rows(named=True):
        issue = next(n for n, cutoff in ISSUE.items() if timedelta(0) <= cutoff - row["ts_utc"] < HOUR)
        state = states.get(f"{row['ticker'].replace('-', '_')}_at_{issue}", "same")
        at = row["ts_utc"] - timedelta(minutes=2)
        found.setdefault((row["venue"], row["ticker"]), []).append(Reading(at, state, "aa" * 32))
    return found


def test_a_book_is_scored_only_with_matching_rules_text_in_its_own_capture(tmp_path: Path) -> None:
    same = made(tmp_path, readings=readings())
    assert same["events"] == made(tmp_path)["events"]
    assert same["rules_text"]["missing_by_issue"] == {"scw-2026-i2-e1": [], "scw-2026-i3-e1": []}

    # K-A's text is missing in the capture before Issue 2 and back before Issue 3: out of Issue 2 only
    report = made(tmp_path, readings=readings(K_A_at_2="missing"))
    by_issue = {i["edition_id"]: i for i in report["issues"]["scored_editions"]}
    two = {(e["venue"], e["team_id"], e["event"]): e for e in by_issue["scw-2026-i2-e1"]["excluded_quotes"]}
    assert two[("kalshi", "A", "make_playoff")]["reason"] == "rules text missing"
    three = {(e["venue"], e["team_id"], e["event"]) for e in by_issue["scw-2026-i3-e1"]["excluded_quotes"]}
    assert ("kalshi", "A", "make_playoff") not in three
    assert report["rules_text"]["missing_by_issue"] == {
        "scw-2026-i2-e1": ["kalshi:K-A"],
        "scw-2026-i3-e1": [],
    }
    assert report["rules_text"]["changes"] == []
    primary = report["events"]["make_playoff"]["horizons"]
    assert primary["issue2"]["venue_coverage"] == {"both": 0, "kalshi only": 2, "polymarket only": 1}
    assert primary["issue3_4"]["venue_coverage"]["both"] == 1
    assert "rules text missing: 1" in summary(report)

    # a book with no listing in its own capture cannot be shown to carry the same text
    bare = readings()
    bare[("polymarket", "P-A")] = [r for r in bare[("polymarket", "P-A")] if r.at > ISSUE[2]]
    alone = made(tmp_path, readings=bare)
    assert alone["rules_text"]["missing_by_issue"]["scw-2026-i2-e1"] == ["polymarket:P-A"]


def test_a_leaked_edition_is_excluded_only_with_a_dated_public_source(tmp_path: Path) -> None:
    source = {"url": "https://example.com/leak", "first_public_utc": (ISSUE[2] - HOUR).isoformat()}
    leaked = editions()
    leaked[1] |= {"label_leaked": True, "label_leak_source": source}
    report = made(tmp_path, editions=leaked)
    assert (report["issues"]["scored"], report["issues"]["excluded"]) == (1, 3)
    reasons = {i["edition_id"]: i["reason"] for i in report["issues"]["excluded_issues"]}
    assert reasons["scw-2026-i2-e1"] == (
        f"the release was public before the cutoff: https://example.com/leak at {source['first_public_utc']}"
    )
    # the flag alone, or a source dated at or after the cutoff, does not exclude; the flag is printed
    for record in (None, source | {"first_public_utc": ISSUE[2].isoformat()}, {"url": "https://example.com"}):
        unproven = editions()
        unproven[1] |= {"label_leaked": True, "label_leak_source": record}
        report = made(tmp_path, editions=unproven)
        assert report["issues"]["scored"] == 2
        assert report["issues"]["scored_editions"][0]["label_leaked_with_no_dated_public_source"] is True
        assert "marked as leaked, with no public source dated before its cutoff" in summary(report)
    assert made(tmp_path)["issues"]["scored_editions"][0]["label_leaked_with_no_dated_public_source"] is False
    # the mark set to false: scored and not flagged, whatever record sits beside it
    clean = editions()
    clean[1] |= {"label_leaked": False, "label_leak_source": source}
    report = made(tmp_path, editions=clean)
    assert report["issues"]["scored"] == 2
    assert report["issues"]["scored_editions"][0]["label_leaked_with_no_dated_public_source"] is False
    assert "marked as leaked" not in summary(report)


def test_teams_with_a_probability_and_no_contract_are_counted(tmp_path: Path) -> None:
    report = made(tmp_path)
    two = report["issues"]["scored_editions"][0]
    # the edition gives A, B, C and E a probability; E has no contract at either venue
    assert two["teams_with_a_probability_and_no_contract"] == {
        "make_playoff": {"count": 1, "teams": ["E"]},
        "top4_seed": {"count": 2, "teams": ["C", "E"]},
    }
    assert "with a probability and no contract at either venue" in summary(report)
