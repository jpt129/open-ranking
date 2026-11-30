"""Inputs of the preregistered market contest (docs/PREREGISTRATION_2026.md; MK-01..03).

Archived order books and issued editions are turned into the rows `cfp.markets.contest` scores. Evaluation
only: nothing here is imported by a predictor, and nothing here places, prices or advises on a trade.

Which price: the last order book the project archived for a team's Yes contract at or before the issue's
cutoff (rows of kind "book"). Listing quotes, last trades and venue history are never read here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Final

import polars as pl

from cfp.forecast.rank_noise import published_probability
from cfp.markets.contest import Matched, VenueQuote, qualify

# catalogue question -> the contest's event name (the same word, kept explicit so nothing else slips in)
EVENTS: Final = {"make_playoff": "make_playoff", "top4_seed": "top4_seed"}
PRIMARY: Final = "make_playoff"

# The pilot's live issues by cutoff, and the horizon each belongs to (preregistration, sections 3 and 6).
ISSUES_2026: Final[Mapping[datetime, str]] = {
    datetime(2026, 11, 29, 7, 0, tzinfo=UTC): "issue1",
    datetime(2026, 12, 1, 23, 0, tzinfo=UTC): "issue2",
    datetime(2026, 12, 6, 7, 0, tzinfo=UTC): "issue3_4",
    datetime(2026, 12, 6, 16, 0, tzinfo=UTC): "issue3_4",
}


def venue_quotes(quotes: pl.DataFrame, catalogue: pl.DataFrame) -> list[VenueQuote]:
    """Every archived book of a contest contract, plus one empty entry for a contract with no book.

    `catalogue` may hold several versions of a contract; the latest is used. A contract with no team mapped
    is left out (the capture reports unmapped names when it stores them).
    """
    contracts = (
        catalogue.filter(pl.col("question").is_in(list(EVENTS)) & pl.col("team_id").is_not_null())
        .sort("first_public_time")
        .unique(["venue", "ticker"], keep="last")
        .select("venue", "ticker", "question", "team_id")
    )
    books = quotes.filter(pl.col("kind") == "book").select("venue", "ticker", "ts_utc", "bid", "ask")
    joined = contracts.join(books, on=["venue", "ticker"], how="left").sort("venue", "ticker", "ts_utc")
    return [
        VenueQuote(r["venue"], r["team_id"], EVENTS[r["question"]], r["ts_utc"], r["bid"], r["ask"])
        for r in joined.iter_rows(named=True)
    ]


def coverage(quotes: Sequence[VenueQuote], cutoff: datetime) -> dict[tuple[str, str], dict[str, int]]:
    """Per venue and event: contracts, how many qualify, and how many fail each filter. No score."""
    kept, excluded = qualify(quotes, cutoff)
    table: dict[tuple[str, str], dict[str, int]] = {}
    for venue, _, event in kept:
        row = table.setdefault((venue, event), {"contracts": 0, "qualifies": 0})
        row["contracts"] += 1
        row["qualifies"] += 1
    for out in excluded:
        row = table.setdefault((out["venue"], out["event"]), {"contracts": 0, "qualifies": 0})
        row["contracts"] += 1
        row[out["reason"]] = row.get(out["reason"], 0) + 1
    return dict(sorted(table.items()))


def eligibility(edition: Mapping[str, Any]) -> tuple[bool, str]:
    """Whether an edition is scored, and the reason given in the report if it is not."""
    if edition.get("mode") != "live":
        return False, f"not a live issue (mode {edition.get('mode')})"
    if edition.get("dry_run"):
        return False, "a rehearsal edition"
    if edition.get("supersedes"):
        return False, "a corrected edition: only the first edition of an issue counts"
    leak = leak_source(edition)
    if leak is not None:
        return False, f"the release was public before the cutoff: {leak[0]} at {leak[1].isoformat()}"
    section = edition.get("final_field")
    if section is None:
        return False, str(edition.get("final_field_error") or "the field section was not delivered")
    verdict = str(section.get("market_contest"))
    return verdict == "eligible", verdict


def leak_source(edition: Mapping[str, Any]) -> tuple[str, datetime] | None:
    """The public source an edition records for a leak of its release, if dated before its cutoff.

    An edition marked `label_leaked` is excluded only with such a record (`label_leak_source`: `url` and
    `first_public_utc`); the mark alone does not exclude it.
    """
    record = edition.get("label_leak_source")
    if not edition.get("label_leaked") or not isinstance(record, Mapping):
        return None
    url, when = record.get("url"), record.get("first_public_utc")
    if not url or not when:
        return None
    public = datetime.fromisoformat(str(when))
    if public.tzinfo is None:
        raise ValueError(f"{edition.get('edition_id')}: the leak source's time has no UTC offset")
    return (str(url), public) if public < datetime.fromisoformat(edition["cutoff_utc"]) else None


def our_probabilities(edition: Mapping[str, Any]) -> dict[tuple[str, str], float]:
    """Published P(field) and P(top-four seed) per team from an eligible edition's field section.

    P(field) is the published `p_field`. The section publishes the top-four seed as a path count
    (`bye_paths` out of `paths`); the probability is that count under the edition's own publishing rule:
    none and all are half a path short of 0 and 1.
    """
    section = edition["final_field"]
    paths = int(section["paths"])
    found: dict[tuple[str, str], float] = {}
    for team in section["forecast"]["teams"]:
        found[(team["team_id"], "make_playoff")] = float(team["p_field"])
        found[(team["team_id"], "top4_seed")] = published_probability(int(team["bye_paths"]), paths)
    return found


def matched_rows(
    edition: Mapping[str, Any],
    quotes: Sequence[VenueQuote],
    outcomes: Mapping[tuple[str, str], bool],
) -> tuple[list[Matched], dict[str, Any]]:
    """One row per team and event that has a contract at either venue and a probability in the edition.

    A row with no qualifying venue is returned with no venues (the contest counts it as unmatched). A
    contract whose team the edition gives no probability is listed under `no_probability`. `outcomes` maps
    (team, event) to what the committee announced; a missing outcome is an error, never a guess.
    """
    fine, reason = eligibility(edition)
    if not fine:
        raise ValueError(f"{edition.get('edition_id')} is not eligible: {reason}")
    cutoff = datetime.fromisoformat(edition["cutoff_utc"])
    if cutoff not in ISSUES_2026:
        raise ValueError(
            f"{edition.get('edition_id')}: cutoff {cutoff.isoformat()} is not one of the pilot's issues"
        )
    horizon = ISSUES_2026[cutoff]
    ours = our_probabilities(edition)
    kept, excluded = qualify(quotes, cutoff)
    venues: dict[tuple[str, str], dict[str, float]] = {}
    for (venue, team, event), midpoint in kept.items():
        venues.setdefault((team, event), {})[venue] = midpoint
    contracts = sorted({(q.team_id, q.event) for q in quotes})
    rows: list[Matched] = []
    no_probability: list[dict[str, str]] = []
    for team, event in contracts:
        if (team, event) not in ours:
            no_probability.append({"team_id": team, "event": event})
            continue
        if (team, event) not in outcomes:
            raise ValueError(f"no outcome for {team} on {event}")
        rows.append(
            Matched(
                team,
                event,
                horizon,
                ours[(team, event)],
                venues.get((team, event), {}),
                outcomes[(team, event)],
            )
        )
    report = {
        "edition_id": edition.get("edition_id"),
        "cutoff_utc": cutoff.isoformat(),
        "horizon": horizon,
        "no_probability": no_probability,
        "excluded_quotes": excluded,
    }
    return rows, report
