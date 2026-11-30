"""Reading the project's own archive for the contest, and the contest commands. Fixture payloads only."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from cfp import cli
from cfp.markets.archive import (
    capture_settlements,
    coverage_report,
    listing_captures,
    settlement_results,
)
from cfp.markets.snapshot import load_events, snapshot
from cfp.store.lake import Lake

from .store_helpers import Clock, frame
from .test_issue import prov, release_rows
from .test_markets import NOW, world


def test_every_archived_listing_of_a_contest_event_is_read_back(tmp_path: Path) -> None:
    clock = Clock(NOW)
    lake, venues, data, _ = world(tmp_path, clock)
    events = load_events(data / "market_events.csv")
    snapshot(lake, venues, events, data)
    clock.now = NOW + timedelta(hours=1)
    snapshot(lake, venues, events, data, depth=False)
    captures = listing_captures(lake, events)
    assert sorted((c.venue, c.fetched_at) for c in captures) == [
        ("kalshi", NOW),
        ("kalshi", NOW + timedelta(hours=1)),
        ("polymarket", NOW),
        ("polymarket", NOW + timedelta(hours=1)),
    ]
    kalshi = next(c for c in captures if c.venue == "kalshi")
    assert "events" in kalshi.payload
    assert lake.has_raw(kalshi.raw_hash)
    # order books and other calls in the log are not listings
    assert all(isinstance(c.payload, dict | list) for c in captures)
    assert listing_captures(lake, events, kalshi_status="settled") == [
        c for c in captures if c.venue == "polymarket"
    ]


def test_a_listing_whose_archived_payload_is_gone_fails_loudly(tmp_path: Path) -> None:
    clock = Clock(NOW)
    lake, venues, data, _ = world(tmp_path, clock)
    events = load_events(data / "market_events.csv")
    snapshot(lake, venues, events, data, depth=False)
    victim = listing_captures(lake, events)[0].raw_hash
    (lake.root / "raw" / victim[:2] / victim).unlink()
    with pytest.raises(LookupError):
        listing_captures(lake, events)


def test_the_settlement_capture_asks_for_settled_contracts_and_archives_the_answer(tmp_path: Path) -> None:
    clock = Clock(NOW)
    lake, venues, data, urls = world(tmp_path, clock)
    events = load_events(data / "market_events.csv")
    snapshot(lake, venues, events, data, depth=False)
    before = len(urls)
    assert capture_settlements(venues, events) == 1  # one Kalshi contest event in this world
    asked = urls[before:]
    assert len(asked) == 1
    assert "status=settled" in asked[0]
    assert "series_ticker=KXNCAAFPLAYOFF" in asked[0]
    assert len(listing_captures(lake, events, kalshi_status="settled")) == 2  # that, and Polymarket's listing

    # the fixture's contracts are still trading: Kalshi has nothing settled, Polymarket's are open
    catalogue = lake.scan("market_catalogue").collect()
    results = settlement_results(lake, events, catalogue)
    assert results
    assert {venue for venue, _, _ in results} == {"kalshi", "polymarket"}
    assert set(results.values()) == {None}


def test_no_settlement_capture_means_no_kalshi_entry(tmp_path: Path) -> None:
    clock = Clock(NOW)
    lake, venues, data, _ = world(tmp_path, clock)
    events = load_events(data / "market_events.csv")
    snapshot(lake, venues, events, data, depth=False)
    results = settlement_results(lake, events, lake.scan("market_catalogue").collect())
    assert {venue for venue, _, _ in results} == {"polymarket"}


def run(tmp_path: Path, *args: str) -> int:
    return cli.main(["--lake", str(tmp_path / "lake"), "--data", str(tmp_path / "data"), "markets", *args])


def test_coverage_prints_counts_and_no_score(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    clock = Clock(NOW)
    lake, venues, data, _ = world(tmp_path, clock)
    snapshot(lake, venues, load_events(data / "market_events.csv"), data)
    cutoff = (NOW + timedelta(minutes=10)).isoformat()
    assert run(tmp_path, "coverage", "--cutoff", cutoff) == 0
    out = capsys.readouterr().out
    assert "kalshi make_playoff" in out
    # this fixture's Polymarket listing has no slugs, so none of its contracts is in the appendix
    assert "polymarket make_playoff" not in out
    assert "listed by a venue but not in the appendix, left out: 3 (polymarket:" in out
    assert "contracts" in out
    assert "qualifies" in out
    assert "no score is computed" in out
    for word in ("log loss", "Brier", "paired"):
        assert word not in out
    assert run(tmp_path, "coverage", "--cutoff", "2026-11-25T18:10:00") == 1  # no UTC offset
    assert "must carry a timezone" in capsys.readouterr().err


def test_the_contest_is_refused_without_an_announced_bracket(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = Clock(NOW)
    lake, venues, data, _ = world(tmp_path, clock)
    snapshot(lake, venues, load_events(data / "market_events.csv"), data, depth=False)
    root = Path(__file__).resolve().parents[2]
    out = tmp_path / "report"
    code = run(
        tmp_path,
        "contest",
        "--season",
        "2026",
        "--out",
        str(out),
        "--prereg",
        str(root / "docs" / "PREREGISTRATION_2026.md"),
        "--token",
        str(root / "docs" / "proofs" / "PREREGISTRATION_2026.tsr"),
    )
    assert code == 1
    assert "refused: no bracket file" in capsys.readouterr().err
    assert not out.exists()


def test_an_edited_preregistration_gives_market_contest_not_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = Clock(NOW)
    lake, venues, data, _ = world(tmp_path, clock)
    snapshot(lake, venues, load_events(data / "market_events.csv"), data, depth=False)
    root = Path(__file__).resolve().parents[2]
    edited = tmp_path / "prereg.md"
    edited.write_bytes((root / "docs" / "PREREGISTRATION_2026.md").read_bytes() + b"\nOne more venue.\n")
    out = tmp_path / "report"
    code = run(
        tmp_path,
        "contest",
        "--season",
        "2026",
        "--out",
        str(out),
        "--prereg",
        str(edited),
        "--token",
        str(root / "docs" / "proofs" / "PREREGISTRATION_2026.tsr"),
    )
    assert code == 1
    assert "market contest not run" in capsys.readouterr().out
    report = json.loads((out / "contest_report.json").read_text())
    assert report["status"] == "market contest not run"
    assert "events" not in report


def test_the_report_is_never_written_inside_the_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = Clock(NOW)
    world(tmp_path, clock)
    code = run(tmp_path, "contest", "--season", "2026", "--out", str(tmp_path / "lake" / "report"))
    assert code == 1
    assert "outside the store" in capsys.readouterr().err


ISSUE_2 = datetime(2026, 12, 1, 23, 0, tzinfo=UTC)
SELECTION = datetime(2026, 12, 6, 17, 0, tzinfo=UTC)  # noon Eastern
SEEN_TEAMS = datetime(2026, 8, 20, 0, 0, tzinfo=UTC)
ND, OSU, MIAMI, TEXAS = "cfbd-87", "cfbd-194", "cfbd-2390", "cfbd-251"
FIELD = [ND, MIAMI, TEXAS, *[f"made-{n:02d}" for n in range(4, 13)]]  # Ohio State is left out


SLUGS = {
    "Notre Dame": "will-notre-dame-make-the-2026-27-cfb-playoffs-20260803190340032",
    "Ohio St.": "will-ohio-stpt-make-the-2026-27-cfb-playoffs-20260803190340033",
    "Miami (FL)": "will-miami-fl-make-the-2026-27-cfb-playoffs-20260803190340035",
}
RULES = (
    'This market will resolve "Yes" if the listed team is selected to participate in the 2026 College '
    'Football Playoff. Otherwise, this market will resolve "No".\n\nIf the selected team does not '
    'participate in the College Football Playoffs for any reason, this market will resolve "No".\n\nIf '
    "the College Football Playoff for the 2026 season is canceled or the participating teams cannot be "
    'determined by December 20, 2026 11:59 PM ET, this market will resolve "No".\n\nThe primary '
    "resolution source will be official information from the College Football Playoff "
    "(https://collegefootballplayoff.com); however, a consensus of credible reporting may also be used."
)


def name_the_polymarket_contracts(lake: Lake) -> None:
    """The fixture listing is trimmed of slugs and rules text; archive it again with the venue's own.

    The Kalshi fixture is left as it is: no rules text, which the contest must treat as a change.
    """
    log = lake.root / "fetch_log.jsonl"
    lines = []
    for line in log.read_text().splitlines():
        entry = json.loads(line)
        if entry["source"] == "polymarket_gamma":
            payload = json.loads(lake.get_raw(entry["raw_hash"]))
            for market in payload[0]["markets"]:
                market["slug"] = SLUGS[market["groupItemTitle"]]
                market["description"] = RULES
            entry["raw_hash"] = lake.put_raw(json.dumps(payload).encode())
        lines.append(json.dumps(entry))
    log.write_text("\n".join(lines) + "\n")


def made_store(tmp_path: Path) -> Path:
    """A whole made-up store: books 12 minutes before Issue 2, one edition, a bracket, a final release."""
    clock = Clock(ISSUE_2 - timedelta(minutes=12))
    lake, venues, data, _ = world(tmp_path, clock)
    snapshot(lake, venues, load_events(data / "market_events.csv"), data)
    name_the_polymarket_contracts(lake)
    clock.now = SELECTION + timedelta(hours=1)
    ranked = [*FIELD, OSU, *[f"made-{n:02d}" for n in range(14, 26)]]
    lake.append("committee_releases", frame("committee_releases", release_rows(lake, 6, SELECTION, ranked)))
    teams = [
        {"team_id": team, "name": f"Team {team}", "cfbd_id": None, "espn_id": None, "kalshi_code": None}
        | prov(lake, f"team {team}", SEEN_TEAMS)
        for team in ranked
    ]
    lake.append("teams", frame("teams", teams))
    (data / "cfp_reveals.csv").write_text(
        "season,release_date,show_date,show_start_et,basis,source_url,quote,notes\n"
        "2026,2026-12-06,2026-12-06,12:00,primary,https://collegefootballplayoff.com/x,made up,\n"
    )
    (data / "title_games.csv").write_text(
        "season,conference,game_date,team_a,team_b,site,site_type,basis,source_url,notes,"
        "first_public_utc,result_url\n"
    )
    lines = ["season,team_id,team,seed,in_field,source_url,second_source_url,first_public_utc,notes"]
    lines += [
        f"2026,{team},Team {team},{seed},yes,https://collegefootballplayoff.com/news/x,"
        "https://www.ncaa.com/news/x,2026-12-06T17:30:00+00:00,made up"
        for seed, team in enumerate(FIELD, start=1)
    ]
    (data / "cfp_brackets.csv").write_text("\n".join(lines) + "\n")
    teams = [
        {"team_id": ND, "p_field": 0.90, "bye_paths": 5000},
        {"team_id": OSU, "p_field": 0.10, "bye_paths": 0},
        {"team_id": MIAMI, "p_field": 0.99, "bye_paths": 9000},
        {"team_id": TEXAS, "p_field": 0.97, "bye_paths": 2000},
    ]
    edition = {
        "edition_id": "scw-2026-r05-tminus60-e1",
        "product": "shadow_committee_weekly",
        "season": 2026,
        "mode": "live",
        "dry_run": False,
        "supersedes": None,
        "cutoff_utc": ISSUE_2.isoformat(),
        "final_field_error": None,
        "final_field": {
            "market_contest": "eligible",
            "conditional_on_pairings": False,
            "paths": 10000,
            "forecast": {"teams": teams},
        },
        "rank_noise": {"pairwise": {"teams": [OSU, TEXAS]}},
    }
    folder = lake.root / "editions" / edition["edition_id"]
    folder.mkdir(parents=True)
    (folder / "edition.json").write_text(json.dumps(edition))
    return tmp_path


def test_the_contest_command_end_to_end_on_a_made_up_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made_store(tmp_path)
    root = Path(__file__).resolve().parents[2]
    out = tmp_path / "report"
    code = run(
        tmp_path,
        "contest",
        "--season",
        "2026",
        "--out",
        str(out),
        "--prereg",
        str(root / "docs" / "PREREGISTRATION_2026.md"),
        "--token",
        str(root / "docs" / "proofs" / "PREREGISTRATION_2026.tsr"),
        "--as-of",
        (SELECTION + timedelta(days=1)).isoformat(),
    )
    text = capsys.readouterr()
    assert code == 0, text.err
    report = json.loads((out / "contest_report.json").read_text())
    assert (out / "contest_summary.txt").read_text() in text.out
    assert report["status"] == "scored"
    assert report["preregistration"]["in_force"] is True
    assert (report["issues"]["scored"], report["issues"]["excluded"]) == (1, 3)
    assert {i["reason"] for i in report["issues"]["excluded_issues"]} == {"no edition on file"}
    assert report["store_read_as_of_utc"] == (SELECTION + timedelta(days=1)).isoformat()
    assert report["contracts"]["restricted_to_the_appendix"] is True
    assert report["horizons"] == {
        "issue1": "no scored issue",
        "issue2": "scored",
        "issue3_4": "no scored issue",
    }
    primary = report["events"]["make_playoff"]
    # the Kalshi fixture listing carries no rules text, so its books cannot be shown to carry the
    # appendix's text and are out of this issue; the three Polymarket books qualify
    assert primary["venue_coverage"] == {"both": 0, "polymarket only": 3}
    assert (primary["matched"], primary["unmatched"]) == (3, 1)  # Texas has a Kalshi contract only
    assert report["rules_text"]["changes"] == []
    scored = report["issues"]["scored_editions"][0]
    assert "kalshi:KXNCAAFPLAYOFF-26-ND" in report["rules_text"]["missing_by_issue"][scored["edition_id"]]
    assert {e["reason"] for e in scored["excluded_quotes"] if e["venue"] == "kalshi"} == {
        "rules text missing"
    }
    assert report["outcomes"]["field"][ND] == 1
    assert OSU not in report["outcomes"]["field"]
    assert report["outcomes"]["rules_cross_check"]["release_id"] == "cfp-2026-06"
    assert report["outcomes"]["rules_cross_check"]["status"] == "rules not applied"  # no title game on file
    assert report["settlement"]["kalshi"] == {"status": "settlement not captured"}
    assert report["settlement"]["polymarket"]["status"] == "nothing settled yet"
    assert report["bubble"]["issues"][0]["n"] == 2

    # the same store read as it stood before the books were captured holds nothing to score
    early = tmp_path / "early"
    code = run(
        tmp_path,
        "contest",
        "--season",
        "2026",
        "--out",
        str(early),
        "--prereg",
        str(root / "docs" / "PREREGISTRATION_2026.md"),
        "--token",
        str(root / "docs" / "proofs" / "PREREGISTRATION_2026.tsr"),
        "--as-of",
        (ISSUE_2 - timedelta(hours=1)).isoformat(),
    )
    assert code == 1
    assert "refused" in capsys.readouterr().err


def test_a_store_without_the_selection_day_release_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made_store(tmp_path)
    root = Path(__file__).resolve().parents[2]
    (tmp_path / "data" / "cfp_reveals.csv").write_text(
        "season,release_date,show_date,show_start_et,basis,source_url,quote,notes\n"
        "2026,2026-12-06,2026-12-06,12:00,primary,https://collegefootballplayoff.com/x,made up,\n"
        "2026,2026-12-13,2026-12-13,12:00,primary,https://collegefootballplayoff.com/x,made up,\n"
    )
    code = run(
        tmp_path,
        "contest",
        "--season",
        "2026",
        "--out",
        str(tmp_path / "report"),
        "--prereg",
        str(root / "docs" / "PREREGISTRATION_2026.md"),
        "--token",
        str(root / "docs" / "proofs" / "PREREGISTRATION_2026.tsr"),
        "--as-of",
        (SELECTION + timedelta(days=1)).isoformat(),
    )
    assert code == 1
    assert "refused: no release revealed at 2026-12-13" in capsys.readouterr().err
    assert not (tmp_path / "report").exists()


def contest(tmp_path: Path, out: str, as_of: datetime) -> int:
    root = Path(__file__).resolve().parents[2]
    return run(
        tmp_path,
        "contest",
        "--season",
        "2026",
        "--out",
        str(tmp_path / out),
        "--prereg",
        str(root / "docs" / "PREREGISTRATION_2026.md"),
        "--token",
        str(root / "docs" / "proofs" / "PREREGISTRATION_2026.tsr"),
        "--as-of",
        as_of.isoformat(),
    )


def test_a_bracket_team_the_store_does_not_have_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made_store(tmp_path)
    path = tmp_path / "data" / "cfp_brackets.csv"
    path.write_text(path.read_text().replace(f"2026,{ND},", "2026,cfbd-78,"))  # a slip of the finger
    assert contest(tmp_path, "report", SELECTION + timedelta(days=1)) == 1
    assert "names teams the store does not have: cfbd-78" in capsys.readouterr().err
    assert not (tmp_path / "report").exists()


def test_a_bracket_is_no_outcome_before_it_was_public(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made_store(tmp_path)
    # the release is in the store at the show; the bracket file says 17:30
    assert contest(tmp_path, "early", SELECTION + timedelta(minutes=10)) == 1
    assert "no outcome exists yet" in capsys.readouterr().err
    path = tmp_path / "data" / "cfp_brackets.csv"
    path.write_text(path.read_text().replace("2026-12-06T17:30:00+00:00", "2026-12-05T17:30:00+00:00"))
    assert contest(tmp_path, "wrong", SELECTION + timedelta(days=1)) == 1
    assert "before the Selection Day show" in capsys.readouterr().err
    assert not (tmp_path / "early").exists()
    assert not (tmp_path / "wrong").exists()


def test_listings_fetched_after_the_as_of_time_are_not_read(tmp_path: Path) -> None:
    clock = Clock(NOW)
    lake, venues, data, _ = world(tmp_path, clock)
    events = load_events(data / "market_events.csv")
    snapshot(lake, venues, events, data, depth=False)
    clock.now = NOW + timedelta(hours=1)
    snapshot(lake, venues, events, data, depth=False)
    assert len(listing_captures(lake, events)) == 4
    assert len(listing_captures(lake, events, until=NOW + timedelta(minutes=30))) == 2
    assert listing_captures(lake, events, until=NOW - timedelta(minutes=1)) == []


def test_the_settlement_capture_waits_for_john(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    world(tmp_path, Clock(NOW))
    assert run(tmp_path, "settlement") == 1
    assert "runs only on John's word" in capsys.readouterr().err


def test_coverage_follows_the_appendix_and_splits_rows_by_venue(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made_store(tmp_path)  # books 12 minutes before Issue 2; Polymarket carries the appendix's text
    cutoff = datetime(2026, 12, 1, 23, 0, tzinfo=UTC)
    root = Path(__file__).resolve().parents[2]
    lake = Lake(tmp_path / "lake")
    events = load_events(tmp_path / "data" / "market_events.csv")
    text = (root / "docs" / "PREREGISTRATION_2026.md").read_text()
    got = coverage_report(lake, cutoff, events, text, season=2026)
    assert got["cutoff_utc"] == cutoff.isoformat()
    assert got["coverage"]["polymarket make_playoff"] == {"contracts": 3, "qualifies": 3}
    kalshi = got["coverage"]["kalshi make_playoff"]
    assert kalshi["contracts"] == sum(v for k, v in kalshi.items() if k != "contracts")
    # rows: a team and event with an appendix contract at either venue, by which venues qualify
    assert got["rows_by_qualifying_venue"]["make_playoff"]["rows"] == sum(
        v for k, v in got["rows_by_qualifying_venue"]["make_playoff"].items() if k != "rows"
    )
    assert got["rows_by_qualifying_venue"]["make_playoff"]["both"] >= 1
    # the Kalshi fixture carries no rules text: its books would be "rules text missing" at this cutoff
    assert got["rules_text_in_the_book_s_capture"]["polymarket"] == {"same": 3}
    assert set(got["rules_text_in_the_book_s_capture"]["kalshi"]) == {"missing"}
    assert got["rules_text_seen_to_differ"] == []
    last = got["last_books"]["polymarket"]
    assert last["minutes_before_cutoff"] == [12.0, 12.0]
    assert last["listing_utc"] is not None
    assert got["contracts_not_in_the_appendix"] == []
    for word in ("log_loss", "brier", "ours", "paired", "benchmark", "midpoint"):
        assert word not in json.dumps(got).lower()

    assert run(tmp_path, "coverage", "--cutoff", cutoff.isoformat()) == 0
    out = capsys.readouterr().out
    assert "rows by qualifying venue" in out
    assert "polymarket only" in out or "both" in out
    assert "listed by a venue but not in the appendix" in out
    assert "no score is computed" in out
    for word in ("log loss", "Brier", "paired"):
        assert word not in out


def test_both_hashes_are_checked_when_the_report_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made_store(tmp_path)
    root = Path(__file__).resolve().parents[2]
    assert contest(tmp_path, "good", SELECTION + timedelta(days=1)) == 0
    report = json.loads((tmp_path / "good" / "contest_report.json").read_text())
    note = report["clarifications"]
    assert note["in_force"] is True
    assert note["sha256"] == "856e026d386494d491f7f2aa31dfadedbb997143171e17f14c7badf5772229bc"
    assert note["token_time_utc"] == "2026-11-28T03:05:48+00:00"
    assert report["preregistration"]["in_force"] is True
    assert "clarifications note: hashed and timestamped before the first issue's cutoff" in (
        capsys.readouterr().out
    )

    edited = tmp_path / "note.md"
    hashed = (root / "docs" / "PREREGISTRATION_2026_CLARIFICATIONS.md").read_bytes()
    edited.write_bytes(hashed + b"\n**6.** One more reading.\n")
    code = run(
        tmp_path,
        "contest",
        "--season",
        "2026",
        "--out",
        str(tmp_path / "bad"),
        "--as-of",
        (SELECTION + timedelta(days=1)).isoformat(),
        "--clarifications",
        str(edited),
    )
    assert code == 1
    assert "market contest not run: the clarifications note" in capsys.readouterr().out
    report = json.loads((tmp_path / "bad" / "contest_report.json").read_text())
    assert report["status"] == "market contest not run"
    assert report["preregistration"]["in_force"] is True
    assert report["clarifications"]["in_force"] is False
    assert "events" not in report

    # a missing token is the same: the note cannot be shown to precede Issue 1
    code = run(
        tmp_path,
        "contest",
        "--season",
        "2026",
        "--out",
        str(tmp_path / "bare"),
        "--clarifications-token",
        str(tmp_path / "no-such-file.tsr"),
    )
    assert code == 1
    assert "no timestamp token is on file" in capsys.readouterr().out
