"""Contest outcomes (MK-02): the bracket the committee announced, read from the hand-verified file.

Every row here is made up. The rules engine is run on the Selection Day release as a cross-check only.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest

from cfp.markets.outcomes import (
    BracketError,
    BracketMissing,
    NotSelectionDay,
    announced_bracket,
    cross_check,
    load_brackets,
    outcomes,
    selection_day_release,
)
from cfp.rules.engine import load_rules

HEADER = "season,team_id,team,seed,in_field,source_url,second_source_url,first_public_utc,notes"
CFP = "https://collegefootballplayoff.com/news/2025/12/7/bracket"
OTHER = "https://www.ncaa.com/news/football/article/2025-12-07/bracket"
SEEN = "2025-12-07T17:30:00+00:00"
TEAMS = [f"T{n:02d}" for n in range(1, 13)]  # T01 is seed 1


def line(season: int, team: str, place: int | None, **change: str) -> str:
    cells = {
        "season": str(season),
        "team_id": team,
        "team": f"Team {team}",
        "seed": "" if place is None else str(place),
        "in_field": "no" if place is None else "yes",
        "source_url": CFP,
        "second_source_url": OTHER,
        "first_public_utc": SEEN,
        "notes": "",
    } | change
    return ",".join(cells[name] for name in HEADER.split(","))


def bracket_lines(season: int = 2025, out: tuple[str, ...] = ()) -> list[str]:
    return [line(season, team, seed) for seed, team in enumerate(TEAMS, start=1)] + [
        line(season, team, None) for team in out
    ]


def write(tmp_path: Path, lines: list[str]) -> Path:
    path = tmp_path / "cfp_brackets.csv"
    path.write_text("\n".join([HEADER, *lines]) + "\n")
    return path


def test_outcomes_come_from_the_announced_bracket(tmp_path: Path) -> None:
    bracket = announced_bracket(write(tmp_path, bracket_lines()), 2025)
    assert bracket.field == {team: seed for seed, team in enumerate(TEAMS, start=1)}
    assert bracket.first_public == datetime(2025, 12, 7, 17, 30, tzinfo=UTC)
    assert len(bracket.sha256) == 64
    got = outcomes(bracket, ["T01", "T04", "T05", "T12", "T13", "T99"])
    assert got[("T01", "make_playoff")]
    assert got[("T01", "top4_seed")]
    assert got[("T04", "top4_seed")]
    assert not got[("T05", "top4_seed")]
    assert got[("T12", "make_playoff")]
    assert not got[("T12", "top4_seed")]
    # the file holds the twelve and nobody else: every other team is outside the field
    assert not got[("T13", "make_playoff")]
    assert not got[("T13", "top4_seed")]
    assert not got[("T99", "make_playoff")]
    assert not got[("T99", "top4_seed")]
    assert len(got) == 12


def test_a_missing_file_or_season_is_refused(tmp_path: Path) -> None:
    with pytest.raises(BracketMissing, match="no bracket file"):
        announced_bracket(tmp_path / "cfp_brackets.csv", 2026)
    path = write(tmp_path, bracket_lines(2025))
    with pytest.raises(BracketMissing, match="2026"):
        announced_bracket(path, 2026)
    assert sorted(load_brackets(path)) == [2025]


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (bracket_lines()[:11], "12 teams"),
        ([*bracket_lines()[:11], line(2025, "T12", 11)], "seed 11 is given twice"),
        ([*bracket_lines()[:11], line(2025, "T01", 12)], "T01 is listed twice"),
        ([*bracket_lines(), line(2025, "T14", 13)], "seed 13"),
        ([*bracket_lines(), line(2025, "T14", None)], "holds the field only"),
        ([*bracket_lines()[:11], line(2025, "T12", None)], "holds the field only"),
        ([*bracket_lines()[:11], line(2025, "T12", 12, in_field="no")], "holds the field only"),
        ([*bracket_lines()[:11], line(2025, "T12", 12, in_field="maybe")], "holds the field only"),
        ([*bracket_lines()[:11], line(2025, "T12", None, in_field="yes")], "no seed"),
        (
            [*bracket_lines()[:11], line(2025, "T12", 12, source_url="http://collegefootballplayoff.com/x")],
            "https",
        ),
        ([*bracket_lines()[:11], line(2025, "T12", 12, source_url="https://example.com/x")], "CFP"),
        ([*bracket_lines()[:11], line(2025, "T12", 12, second_source_url=CFP + "?again")], "second source"),
        ([*bracket_lines()[:11], line(2025, "T12", 12, first_public_utc="2025-12-07T12:30:00")], "UTC"),
        ([*bracket_lines()[:11], line(2025, "T12", 12, first_public_utc="2025-12-07T12:30:00-05:00")], "UTC"),
        ([*bracket_lines()[:11], line(2025, "", 12)], "team_id"),
    ],
)
def test_a_bracket_file_that_is_not_complete_and_sourced_is_refused(
    tmp_path: Path, lines: list[str], message: str
) -> None:
    with pytest.raises(BracketError, match=message):
        load_brackets(write(tmp_path, lines))


def releases() -> pl.DataFrame:
    def rows(release_id: str, reveal: datetime, order: list[str]) -> list[dict[str, object]]:
        return [
            {"release_id": release_id, "rank": rank, "season": 2025, "reveal_utc": reveal, "team_id": team}
            for rank, team in enumerate(order, start=1)
        ]

    order = [f"T{n:02d}" for n in range(1, 26)]
    return pl.DataFrame(
        rows("cfp-2025-05", SHOWS[0], list(reversed(order))) + rows("cfp-2025-06", SHOWS[1], order)
    )


SHOWS = [datetime(2025, 12, 3, 0, 0, tzinfo=UTC), datetime(2025, 12, 7, 17, 0, tzinfo=UTC)]


def test_only_the_selection_day_release_is_read() -> None:
    release_id, order = selection_day_release(releases(), SHOWS)
    assert release_id == "cfp-2025-06"
    assert order[0] == "T01"
    assert len(order) == 25
    assert selection_day_release(releases(), SHOWS, release_id="cfp-2025-06")[0] == "cfp-2025-06"
    with pytest.raises(NotSelectionDay, match="cfp-2025-05"):
        selection_day_release(releases(), SHOWS, release_id="cfp-2025-05")
    with pytest.raises(NotSelectionDay, match="no release"):
        selection_day_release(releases().filter(pl.col("release_id") == "cfp-2025-05"), SHOWS)
    short = releases().filter((pl.col("release_id") == "cfp-2025-05") | (pl.col("rank") <= 20))
    with pytest.raises(NotSelectionDay, match="20 ranked teams"):
        selection_day_release(short, SHOWS)
    with pytest.raises(NotSelectionDay, match="reveal"):
        selection_day_release(releases(), [])


def champions() -> dict[str, str]:
    # five champions: three in the top four, one ranked 20th, one ranked 24th
    return {"a": "T01", "b": "T03", "c": "T04", "d": "T20", "e": "T24"}


def test_the_rules_agree_with_a_bracket_that_follows_them(tmp_path: Path) -> None:
    order = [f"T{n:02d}" for n in range(1, 26)]
    field = [*order[:10], "T20", "T24"]  # straight seeding: the two low champions take seeds 11 and 12
    lines = [line(2025, team, seed) for seed, team in enumerate(field, start=1)]
    bracket = announced_bracket(write(tmp_path, lines), 2025)
    report = cross_check(bracket, load_rules(2025), order, champions())
    assert report["status"] == "agrees"
    assert report["findings"] == []
    assert report["rules_field"]["T20"] == 11
    assert report["rules_field"]["T24"] == 12
    assert "T11" not in report["rules_field"]


def test_a_difference_is_a_rules_finding_and_changes_no_outcome(tmp_path: Path) -> None:
    order = [f"T{n:02d}" for n in range(1, 26)]
    # the announced bracket (made up) keeps T11 at seed 11 and leaves the 24th-ranked champion out
    field = [*order[:10], "T11", "T20"]
    lines = [line(2025, team, seed) for seed, team in enumerate(field, start=1)]
    bracket = announced_bracket(write(tmp_path, lines), 2025)
    before = outcomes(bracket, order)
    report = cross_check(bracket, load_rules(2025), order, champions())
    assert report["status"] == "differs"
    found = {(f["team_id"], f["what"]): f for f in report["findings"]}
    assert found[("T11", "field")] == {
        "team_id": "T11",
        "what": "field",
        "announced": "in, seed 11",
        "rules": "out",
    }
    assert found[("T24", "field")]["announced"] == "out"
    assert found[("T24", "field")]["rules"] == "in, seed 12"
    assert found[("T20", "seed")]["announced"] == "in, seed 12"
    assert found[("T20", "seed")]["rules"] == "in, seed 11"
    assert outcomes(bracket, order) == before
    assert before[("T11", "make_playoff")]
    assert not before[("T24", "make_playoff")]


def test_rules_that_cannot_be_applied_are_a_finding_too(tmp_path: Path) -> None:
    order = [f"T{n:02d}" for n in range(1, 26)]
    bracket = announced_bracket(write(tmp_path, bracket_lines()), 2025)
    report = cross_check(bracket, load_rules(2025), order, {"a": "T01"})  # four champions short
    assert report["status"] == "rules not applied"
    assert "champions" in report["reason"]
    assert report["findings"] == []
    assert outcomes(bracket, ["T01"])[("T01", "make_playoff")]


def test_the_brackets_on_file_are_the_announced_twelve() -> None:
    brackets = load_brackets(Path(__file__).resolve().parents[2] / "data" / "cfp_brackets.csv")
    assert {season: len(b.field) for season, b in brackets.items() if season < 2026} == {2024: 12, 2025: 12}
    seeds = {season: {seed: team for team, seed in b.field.items()} for season, b in brackets.items()}
    assert (seeds[2024][1], seeds[2024][11], seeds[2024][12]) == ("cfbd-2483", "cfbd-2567", "cfbd-228")
    # Tulane 11, James Madison 12, Notre Dame outside
    assert (seeds[2025][11], seeds[2025][12]) == ("cfbd-2655", "cfbd-256")
    assert "cfbd-87" not in brackets[2025].field
