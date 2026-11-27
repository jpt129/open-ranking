"""Outcomes of the market contest (MK-02; preregistration, section 2). Evaluation only.

The outcome is the bracket the committee announces on Selection Day, kept by hand in
`data/cfp_brackets.csv`: one row per team in the field with its seed, each with the CFP release's address, a
second source on another site, and the time it became public. A team the file lists as left out, or does
not list, is outside the field; a season's rows must therefore be the whole bracket.

The rules engine is run on the Selection Day release as a cross-check. A difference between what the rules
give and what the committee announced is reported as a rules finding. It never changes an outcome.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlsplit

import polars as pl

from cfp.common.hashing import sha256_hex
from cfp.rules.engine import RulesError, SeasonRules, load_rules, select_field

EVENTS: Final = ("make_playoff", "top4_seed")
TOP_SEEDS: Final = 4  # the secondary event: seeded 1 to 4
CFP_SITE: Final = "collegefootballplayoff.com"
RANKED: Final = 25
COLUMNS: Final = (
    "season",
    "team_id",
    "team",
    "seed",
    "in_field",
    "source_url",
    "second_source_url",
    "first_public_utc",
)


class BracketError(ValueError):
    """The bracket file cannot be used."""


class BracketMissing(BracketError):
    """No announced bracket is on file for the season, so no outcome exists."""


class NotSelectionDay(ValueError):
    """The release offered is not the season's Selection Day release."""


@dataclass(frozen=True)
class Announced:
    team_id: str
    team: str
    seed: int | None  # None: listed as left out
    source_url: str
    second_source_url: str
    first_public: datetime


@dataclass(frozen=True)
class Bracket:
    season: int
    rows: tuple[Announced, ...]
    sha256: str  # of the file's bytes

    @property
    def field(self) -> dict[str, int]:
        """Seed by team, for the teams in the field."""
        return {row.team_id: row.seed for row in self.rows if row.seed is not None}

    @property
    def first_public(self) -> datetime:
        """When the whole bracket was public: the latest of its rows' times."""
        return max(row.first_public for row in self.rows)


def _site(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host.removeprefix("www.")


def _row(row: Mapping[str, str], where: str) -> tuple[int, Announced]:
    team_id = (row["team_id"] or "").strip()
    if not team_id:
        raise BracketError(f"{where}: a row needs a team_id")
    listed = (row["in_field"] or "").strip().lower()
    if listed not in ("yes", "no"):
        raise BracketError(f"{where}: in_field must be yes or no; got {row['in_field']!r}")
    seed_text = (row["seed"] or "").strip()
    if listed == "no" and seed_text:
        raise BracketError(f"{where}: {team_id} is outside the field with a seed")
    if listed == "yes" and not seed_text.isdigit():
        raise BracketError(f"{where}: {team_id} is in the field and needs a seed")
    first, second = row["source_url"].strip(), row["second_source_url"].strip()
    if not first.startswith("https://") or not second.startswith("https://"):
        raise BracketError(f"{where}: both sources must be https addresses")
    if not (_site(first) == CFP_SITE or _site(first).endswith("." + CFP_SITE)):
        raise BracketError(f"{where}: source_url must be the CFP release ({CFP_SITE})")
    if _site(second) == _site(first):
        raise BracketError(f"{where}: the second source must be on another site than the first")
    try:
        public = datetime.fromisoformat(row["first_public_utc"].strip())
    except ValueError as error:
        raise BracketError(f"{where}: first_public_utc is not a time") from error
    offset = public.utcoffset()
    if offset is None or offset.total_seconds() != 0:
        raise BracketError(f"{where}: first_public_utc must be in UTC")
    try:
        season = int(row["season"])
    except ValueError as error:
        raise BracketError(f"{where}: season is not a year") from error
    seed = int(seed_text) if seed_text else None
    return season, Announced(team_id, row["team"].strip(), seed, first, second, public)


def load_brackets(path: Path | str) -> dict[int, Bracket]:
    """Every season's announced bracket. A season on file must be complete, seeded and sourced."""
    path = Path(path)
    if not path.is_file():
        raise BracketMissing(f"no bracket file at {path}")
    body = path.read_bytes()
    digest = sha256_hex(body)
    reader = csv.DictReader(body.decode().splitlines())
    lacking = [name for name in COLUMNS if name not in (reader.fieldnames or ())]
    if lacking:
        raise BracketError(f"{path}: no column {lacking[0]!r}")
    seasons: dict[int, list[Announced]] = {}
    for number, row in enumerate(reader, start=2):
        if None in row or any(row[name] is None for name in COLUMNS):
            raise BracketError(f"{path} line {number}: the row's width differs from the header's")
        season, entry = _row(row, f"{path} line {number}")
        held = seasons.setdefault(season, [])
        if any(other.team_id == entry.team_id for other in held):
            raise BracketError(f"{path} line {number}: {entry.team_id} is listed twice for {season}")
        size = load_rules(season).field_size
        if entry.seed is not None:
            if not 1 <= entry.seed <= size:
                raise BracketError(f"{path} line {number}: seed {entry.seed} is outside 1 to {size}")
            if any(other.seed == entry.seed for other in held):
                raise BracketError(f"{path} line {number}: seed {entry.seed} is given twice for {season}")
        held.append(entry)
    out: dict[int, Bracket] = {}
    for season, rows in sorted(seasons.items()):
        size = load_rules(season).field_size
        seeded = sum(row.seed is not None for row in rows)
        if seeded != size:
            raise BracketError(
                f"{path}: {season} has {seeded} teams in the field; the rules give {size} teams"
            )
        out[season] = Bracket(season, tuple(rows), digest)
    return out


def announced_bracket(path: Path | str, season: int) -> Bracket:
    """The season's announced bracket, or `BracketMissing`: without it there is no outcome."""
    brackets = load_brackets(path)
    if season not in brackets:
        raise BracketMissing(f"no announced bracket for {season} in {path}")
    return brackets[season]


def outcomes(bracket: Bracket, teams: Iterable[str]) -> dict[tuple[str, str], bool]:
    """(team, event) -> what the committee announced, for each team asked about."""
    field = bracket.field
    found: dict[tuple[str, str], bool] = {}
    for team in teams:
        seed = field.get(team)
        found[(team, "make_playoff")] = seed is not None
        found[(team, "top4_seed")] = seed is not None and seed <= TOP_SEEDS
    return found


def selection_day_release(
    releases: pl.DataFrame, shows: Sequence[datetime], release_id: str | None = None
) -> tuple[str, list[str]]:
    """(release id, the committee's order) of the release revealed at the season's last sourced show.

    `shows` is the season's sourced reveal times. Any other release is refused, as is a Selection Day
    release that is not in the store or is not a full 25.
    """
    if not shows:
        raise NotSelectionDay("no sourced reveal time is on file for the season")
    last = max(shows)
    rows = releases.filter(pl.col("reveal_utc") == last).sort("rank")
    if not rows.height:
        raise NotSelectionDay(f"no release revealed at {last.isoformat()} is in the store")
    ids = rows["release_id"].unique().to_list()
    if len(ids) != 1:
        raise NotSelectionDay(f"{len(ids)} releases are stored for the reveal at {last.isoformat()}")
    if release_id is not None and release_id != ids[0]:
        raise NotSelectionDay(f"{release_id} is not the Selection Day release ({ids[0]})")
    order = [str(team) for team in rows["team_id"].to_list()]
    if len(order) != RANKED or rows["rank"].to_list() != list(range(1, RANKED + 1)):
        raise NotSelectionDay(f"{ids[0]}: {len(order)} ranked teams in the store, not {RANKED}")
    return str(ids[0]), order


def _state(seed: int | None) -> str:
    return "out" if seed is None else f"in, seed {seed}"


def cross_check(
    bracket: Bracket,
    rules: SeasonRules,
    order: Sequence[str],
    champions: Mapping[str, str],
    *,
    conference_of: Mapping[str, str] | None = None,
    extra_order: Sequence[str] = (),
) -> dict[str, Any]:
    """What the season's rules give for the Selection Day order, set beside the announced bracket.

    Reported only. `findings` lists each team whose place differs: "field" when one has it in and the other
    out, "seed" when both have it in at different seeds.
    """
    announced = bracket.field
    try:
        entries = select_field(
            rules, list(order), dict(champions), conference_of=conference_of, extra_order=extra_order
        )
    except RulesError as error:
        return {"status": "rules not applied", "reason": str(error), "findings": [], "rules_field": None}
    by_rules = {e.team_id: e.seed for e in entries if e.qualifier and e.seed is not None}
    findings: list[dict[str, str]] = []
    for team in sorted(set(announced) | set(by_rules)):
        ours, theirs = by_rules.get(team), announced.get(team)
        if ours == theirs:
            continue
        what = "seed" if ours is not None and theirs is not None else "field"
        findings.append({"team_id": team, "what": what, "announced": _state(theirs), "rules": _state(ours)})
    return {
        "status": "differs" if findings else "agrees",
        "findings": findings,
        "rules_field": dict(sorted(by_rules.items(), key=lambda item: item[1])),
    }
