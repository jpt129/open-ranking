"""VT-09: the cross-conference section of the Open Ranking's sensitivity file and page. A diagnostic only."""

from __future__ import annotations

import hashlib
import json
from html import escape
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from cfp.open_ranking import cross_conference as cross
from cfp.open_ranking.ordering import rank_teams
from cfp.open_ranking.sensitivity import fitted_games, weighted_totals
from cfp.open_ranking.strength import INDEPENDENT, Engine
from cfp.release import page
from cfp.release import sensitivity as report

from .test_ledger import frame
from .test_sensitivity import CONF, DRAW, LEAGUES, PARAMS, TEAMS, T, built, published, season

ROOT = Path(__file__).resolve().parents[2]
MONDAY_FORMULA = "a6ea4877bde0c2893f78ac24e7511b5c9fe0cbd32330c83b0d8f92e80eedc61a"


def games() -> pl.DataFrame:
    return frame(season())


def test_no_league_fit() -> None:
    """Variant A pins league effects at zero; variant B also gives each team its whole prior variance."""
    a, b = cross.variant_params(PARAMS, "a"), cross.variant_params(PARAMS, "b")
    assert (a.lambda_c, a.lambda_u) == (cross.PINNED, 4.0)
    assert (b.lambda_c, b.lambda_u) == (cross.PINNED, 2.0)  # 1 / (1/4 + 1/4)
    assert (
        (a.cap, a.independent_penalty)
        == (PARAMS.cap, PARAMS.independent_penalty)
        == (b.cap, b.independent_penalty)
    )
    for params in (a, b):
        fit = Engine(games(), params).fit()
        assert max(abs(value) for value in fit.conference.values()) < 1e-6
    ranks = cross.no_league_ranks(games(), PARAMS, T, 2026, DRAW)
    assert set(ranks) == {"a", "b"}
    for key, params in (("a", a), ("b", b)):
        ones = dict.fromkeys(fitted_games(games(), Engine(games(), params)), 1.0)
        totals = weighted_totals(games(), params, T, 2026, ones)
        want = {r.team_id: r.open_rank for r in rank_teams(totals, games(), DRAW)}
        assert ranks[key] == want
        assert set(ranks[key]) == set(TEAMS)


def test_league_effects_and_the_games_they_rest_on() -> None:
    found = cross.league_effects(games(), PARAMS)
    fit = Engine(games(), PARAMS).fit()
    assert [row.league for row in found] == sorted(LEAGUES, key=lambda league: -fit.conference[league])
    rows = season()
    for row in found:
        assert row.effect == fit.conference[row.league]
        outside = [
            g for g in rows if (g["home_conf"] == row.league) != (g["away_conf"] == row.league)
        ]  # exactly one side in the league; an independent opponent counts
        assert row.games == len(outside) > 0
    assert INDEPENDENT not in {row.league for row in found}


def test_leave_one_interconference_game_out() -> None:
    """Each game between leagues is left out of the fit in turn; a league's range is over all of them."""
    table = games()
    found = {row.league: row for row in cross.league_effects(table, PARAMS)}
    rows = season()
    between = [
        g["game_id"] for g in rows if g["home_conf"] != g["away_conf"] or g["home_conf"] == INDEPENDENT
    ]
    assert cross.interconference_games(table, Engine(table, PARAMS)) == sorted(between)
    seen: dict[str, list[tuple[float, str]]] = {league: [] for league in LEAGUES}
    for game_id in between:
        fit = Engine(table.filter(pl.col("game_id") != game_id), PARAMS).fit()
        for league in LEAGUES:
            seen[league].append((fit.conference[league], game_id))
    for league, row in found.items():
        low, high = min(seen[league]), max(seen[league])
        assert row.low == pytest.approx(low[0], abs=1e-9)
        assert row.high == pytest.approx(high[0], abs=1e-9)
        assert (row.low_game, row.high_game) == (low[1], high[1])
        assert row.low <= row.effect <= row.high
        assert row.left_out == len(between)


def test_the_section_is_whole_numbers_and_says_what_it_is() -> None:
    table = games()
    edition = published(table)
    section = cross.section(edition, table, PARAMS, T, DRAW)
    assert section["label"] == cross.LABEL
    assert "never a setting" in section["label"]
    assert section["summary"] == cross.SUMMARY
    assert "Neither order is" in section["summary"]
    assert (
        section["caveat"]
        == cross.CAVEAT
        == (
            "Leaving out one game at a time moves no league's effect by much. That shows no single game "
            "drives it. It does not show that the estimate is certain: each rests on a few dozen games, "
            "and the model gives every member of a league the same lift."
        )
    )
    assert any("Variant A" in note for note in section["notes"])
    assert section["variants"] == {
        "a": {"lambda_c": "league effects pinned at zero", "lambda_u": "as frozen"},
        "b": {
            "lambda_c": "league effects pinned at zero",
            "lambda_u": "1/(1/lambda_c + 1/lambda_u) of the frozen values",
        },
    }
    ranks = cross.no_league_ranks(table, PARAMS, T, 2026, DRAW)
    assert [row["team_id"] for row in section["teams"]] == [t["team_id"] for t in edition["teams"]]
    for row, team in zip(section["teams"], edition["teams"], strict=True):
        assert row == {
            "team_id": team["team_id"],
            "open_rank": team["open_rank"],
            "rank_no_league_a": ranks["a"][team["team_id"]],
            "rank_no_league_b": ranks["b"][team["team_id"]],
        }
    found = cross.league_effects(table, PARAMS)
    assert [row["league"] for row in section["leagues"]] == [row.league for row in found]
    for row, one in zip(section["leagues"], found, strict=True):
        assert row["effect_points_x100"] == round(one.effect * 100)
        assert row["effect_range_points_x100"] == [round(one.low * 100), round(one.high * 100)]
        assert row["games_against_other_leagues"] == one.games
        assert (row["lowest_without"], row["highest_without"]) == (one.low_game, one.high_game)
    assert section["games_left_out_in_turn"] == found[0].left_out

    def whole(value: Any) -> bool:
        if isinstance(value, dict):
            return all(whole(v) for v in value.values())
        if isinstance(value, list):
            return all(whole(v) for v in value)
        return not isinstance(value, float)

    assert whole(section)
    assert cross.section(edition, table, PARAMS, T, DRAW) == section  # no random draw, nothing to seed


def test_the_sensitivity_file_carries_the_section_and_verify_checks_it() -> None:
    table = games()
    made = built(table)
    section = made.doc["cross_conference"]
    assert section == cross.section(published(table), table, PARAMS, T, DRAW)
    args = (published(table), "e" * 64, table, PARAMS, T, DRAW)
    report.verify(made.doc, *args, required=20)
    changed = json.loads(made.body)
    changed["cross_conference"]["teams"][0]["rank_no_league_b"] += 1
    with pytest.raises(report.SensitivityRefused, match="cross-conference"):
        report.verify(changed, *args, required=20)
    changed = json.loads(made.body)
    changed["cross_conference"]["leagues"][0]["effect_points_x100"] += 1
    with pytest.raises(report.SensitivityRefused, match="cross-conference"):
        report.verify(changed, *args, required=20)
    # a file written before the section existed still verifies, and is not given one
    older = json.loads(made.body)
    del older["cross_conference"]
    report.verify(older, *args, required=20)


def test_the_page_shows_the_section_or_lists_it_as_not_delivered() -> None:
    table = games()
    made = built(table)
    names = {team: f"School {team}" for team in TEAMS}
    text = page._cross_conference(made.doc["cross_conference"], names)
    assert "<h2>How much the order rests on league strength</h2>" in text
    assert escape(cross.SUMMARY) in text
    assert "Variant A" in text
    caveat = f"<p>{escape(cross.CAVEAT)}</p>"
    assert text.index("Range with one game left out") < text.index(caveat) < text.index("<ul")
    top = made.doc["cross_conference"]["teams"][0]
    assert f"<td>{top['open_rank']}</td><td>School {top['team_id']}</td>" in text
    assert f"<td class=n>{top['rank_no_league_b']}</td>" in text
    for row in made.doc["cross_conference"]["leagues"]:
        assert f"<td>{row['league']}</td>" in text
        assert f"<td class=n>{row['games_against_other_leagues']}</td>" in text
    assert page._cross_conference(None, names) == ""
    assert any(name == page.CROSS for name, _ in page.NOT_DELIVERED)


def test_the_edition_is_unchanged_byte_for_byte(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The section is written beside the edition, never into it, and no formula-hashed file reads it."""
    from cfp import cli
    from cfp.open_ranking.frozen import load_frozen
    from cfp.open_ranking.release import formula_hash

    from . import sensitivity_world as world

    monkeypatch.setattr(cli, "_code_hash", lambda: "abc1234")
    monkeypatch.setattr(report, "REQUIRED_REFITS", 12)
    world.setup(tmp_path)
    assert world.build(tmp_path) == 0
    folder = tmp_path / "lake" / "editions" / world.EDITION
    before = {path.name: path.read_bytes() for path in sorted(folder.iterdir())}
    assert world.sensitivity(tmp_path, world.EDITION) == 0
    written = json.loads(
        (tmp_path / "lake" / "sensitivity" / world.EDITION / "sensitivity.json").read_bytes()
    )
    assert written["cross_conference"]["teams"]
    assert {path.name: path.read_bytes() for path in sorted(folder.iterdir())} == before
    assert world.run(tmp_path, "gate", world.EDITION) == 0
    site = tmp_path / "site"
    assert world.run(tmp_path, "publish", "--edition", world.EDITION, "--site", str(site)) == 0
    assert {path.name: path.read_bytes() for path in sorted(folder.iterdir())} == before
    public = site / "open-ranking" / world.EDITION
    assert (public / "edition.json").read_bytes() == before["edition.json"]
    text = (public / "index.html").read_text()
    assert "How much the order rests on league strength" in text
    assert "Cross-conference dependence" not in text  # no longer listed as not delivered
    # a second build of the same edition from the same store gives the same bytes
    again = tmp_path / "again"
    world.setup(again)
    assert world.build(again) == 0
    assert (again / "lake" / "editions" / world.EDITION / "edition.json").read_bytes() == before[
        "edition.json"
    ]
    # the formula of Monday's edition (or-2026-20261130t1100z-e1) is the formula of this tree
    assert formula_hash(load_frozen(ROOT / "frozen", 2026), 2026) == MONDAY_FORMULA
    for name in ("strength", "band", "link", "ledger", "ordering", "release"):
        source = (ROOT / "src" / "cfp" / "open_ranking" / f"{name}.py").read_text()
        assert "cross_conference" not in source
    assert hashlib.sha256(before["edition.json"]).hexdigest() == written["edition_sha256"]
    assert CONF  # the unit world's leagues are the command world's
