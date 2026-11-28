"""The project's own archive, read back for the market contest. Evaluation only.

Every capture archives the venue's listing as it came and logs the address. Those listings carry each
contract's rules text and, once a venue settles, its result. This module finds them again and assembles the
contest report from the store. The one function that reaches a venue is `capture_settlements`, which asks
Kalshi for its settled contracts; it is read-only and is run only on John's word.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Final
from urllib.parse import parse_qs, urlsplit

import polars as pl

from cfp.markets import prereg as preregistration
from cfp.markets.contest_inputs import EVENTS, ISSUES_2026
from cfp.markets.outcomes import (
    Bracket,
    BracketError,
    announced_bracket,
    cross_check,
    selection_day_release,
)
from cfp.markets.prereg import Capture
from cfp.markets.report import build
from cfp.markets.settlement import kalshi_results, polymarket_results
from cfp.markets.snapshot import EventRef, Venues
from cfp.store.lake import Lake

SOURCES: Final = {"kalshi": "kalshi", "polymarket_gamma": "polymarket"}
BRACKETS: Final = "cfp_brackets.csv"


def _contest_events(events: Sequence[EventRef]) -> dict[tuple[str, str], EventRef]:
    return {(e.venue, e.ref): e for e in events if e.question in EVENTS}


def listing_captures(
    lake: Lake, events: Sequence[EventRef], *, kalshi_status: str = "open", until: datetime | None = None
) -> list[Capture]:
    """Every archived listing of the contest's events, oldest first; none fetched after `until`.

    Kalshi lists by status: `kalshi_status` picks the hourly listing of open contracts, or the listing of
    settled ones. A logged listing whose archived payload is missing or corrupt is an error.
    """
    wanted = _contest_events(events)
    log = lake.root / "fetch_log.jsonl"
    found: list[Capture] = []
    payloads: dict[str, Any] = {}
    if not log.is_file():
        return found
    with log.open() as handle:
        for line in handle:
            entry = json.loads(line)
            venue = SOURCES.get(entry.get("source"))
            if venue is None:
                continue
            url = urlsplit(entry["url"])
            if not url.path.endswith("/events"):
                continue
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if venue == "kalshi":
                ref = query.get("series_ticker")
                if query.get("status") != kalshi_status:
                    continue
            else:
                ref = query.get("id")
            if ref is None or (venue, ref) not in wanted:
                continue
            fetched_at = datetime.fromisoformat(entry["fetched_at"])
            if until is not None and fetched_at > until:
                continue
            digest = entry["raw_hash"]
            if digest not in payloads:
                payloads[digest] = json.loads(lake.get_raw(digest))
            found.append(Capture(venue, fetched_at, digest, payloads[digest]))
    return sorted(found, key=lambda c: (c.fetched_at, c.venue, c.raw_hash))


def capture_settlements(venues: Venues, events: Sequence[EventRef]) -> int:
    """Ask Kalshi for the settled contracts of each contest event and archive the answers. Read-only.

    Polymarket keeps closed contracts in the listing the hourly capture already archives, so it needs no
    call here. Returns the number of listings fetched.
    """
    fetched = 0
    for (venue, ref), _ in sorted(_contest_events(events).items()):
        if venue != "kalshi":
            continue
        params = {"series_ticker": ref, "status": "settled", "with_nested_markets": "true", "limit": 200}
        got = venues.kalshi.get("/events", params)
        if got.json().get("cursor"):
            raise ValueError(f"kalshi {ref}: the settled listing has more pages than were fetched")
        fetched += 1
    return fetched


def settlement_results(
    lake: Lake, events: Sequence[EventRef], catalogue: pl.DataFrame, until: datetime | None = None
) -> dict[tuple[str, str, str], str | None]:
    """(venue, team, event) -> the venue's latest archived result; None while it is not settled.

    Kalshi's come only from settled listings (`capture_settlements`): with none on file the venue has no
    entry at all, which the report prints as "settlement not captured".
    """
    contracts = (
        catalogue.filter(pl.col("question").is_in(list(EVENTS)) & pl.col("team_id").is_not_null())
        .sort("first_public_time")
        .unique(["venue", "ticker"], keep="last")
    )
    key_of = {
        (r["venue"], r["ticker"]): (r["venue"], r["team_id"], EVENTS[r["question"]])
        for r in contracts.iter_rows(named=True)
    }
    out: dict[tuple[str, str, str], str | None] = {}
    for capture in listing_captures(lake, events, kalshi_status="settled", until=until):
        read = kalshi_results if capture.venue == "kalshi" else polymarket_results
        for ticker, result in read(capture.payload).items():
            key = key_of.get((capture.venue, ticker))
            if key is not None:
                out[key] = result
    return out


def _editions(lake: Lake, until: datetime) -> list[dict[str, Any]]:
    """Edition documents in the store whose cutoff is not after `until`."""
    folder = lake.root / "editions"
    found = []
    for path in sorted(folder.glob("*/edition.json")) if folder.is_dir() else []:
        doc = json.loads(path.read_bytes())
        if "cutoff_utc" in doc and datetime.fromisoformat(doc["cutoff_utc"]) <= until:
            found.append(doc)
    return found


def _cross_check(
    lake: Lake, data: Path, season: int, now: datetime, bracket: Bracket
) -> tuple[dict[str, Any], datetime]:
    """(the rules engine on the Selection Day release, that release's reveal time).

    Refuses any other release; never an outcome.
    """
    from cfp.ingest.cfp_releases import load_schedule
    from cfp.release.history import past_champions
    from cfp.rules.engine import load_rules

    schedule = load_schedule(data / "cfp_reveals.csv")
    shows = [reveal.show_start for day, reveal in schedule.items() if day.year == season]
    releases = lake.as_of("committee_releases", now, "replay", season=season).frame
    release_id, order = selection_day_release(releases, shows)
    champions, leagues, problems = past_champions(lake, data, [season], now)
    if problems:
        return {
            "status": "rules not applied",
            "reason": "; ".join(problems),
            "findings": [],
            "release_id": release_id,
        }, max(shows)
    rules = load_rules(season)
    grouped = leagues[season] if rules.group_of == "team" and rules.group else None
    found = cross_check(bracket, rules, order, champions[season], conference_of=grouped)
    return found | {"release_id": release_id}, max(shows)


def contest_report(
    lake: Lake,
    data: Path,
    *,
    season: int,
    prereg_text: bytes,
    token: bytes | None,
    events: Sequence[EventRef],
    now: datetime,
) -> dict[str, Any]:
    """The contest report from the store. Raises `BracketMissing` or `NotSelectionDay` rather than score."""
    proof = preregistration.verify(prereg_text, token, min(ISSUES_2026))
    if not proof["in_force"]:
        return {"status": preregistration.NOT_RUN, "reason": proof["reason"], "preregistration": proof}
    bracket = announced_bracket(data / BRACKETS, season)
    cross, reveal = _cross_check(lake, data, season, now, bracket)
    teams = set(lake.as_of("teams", now, "replay").frame["team_id"].to_list())
    strangers = sorted(row.team_id for row in bracket.rows if row.team_id not in teams)
    if strangers:  # a mistyped id would keep the count at twelve and score the real team as left out
        raise BracketError(
            f"the {season} bracket names teams the store does not have: {', '.join(strangers)}"
        )
    if bracket.first_public < reveal:
        raise BracketError(
            f"the {season} bracket's first-public time {bracket.first_public.isoformat()} is before the "
            f"Selection Day show at {reveal.isoformat()}"
        )
    if bracket.first_public > now:
        raise BracketError(
            f"the {season} bracket became public at {bracket.first_public.isoformat()}, after the time "
            f"the store is read ({now.isoformat()}): no outcome exists yet"
        )
    catalogue = lake.as_of("market_catalogue", now, "live", season=season).frame
    quotes = lake.as_of("market_quotes", now, "live", season=season).frame
    captures = listing_captures(lake, events, until=now)
    appendix = preregistration.appendix(prereg_text.decode())
    changes, read = preregistration.rules_changes(captures, appendix)
    listed = {(venue, ticker) for venue, ticker in read.pop("appendix_tickers")}
    return build(
        editions=_editions(lake, now),
        quotes=quotes,
        catalogue=catalogue,
        bracket=bracket,
        prereg=proof,
        changes=changes,
        rules_summary=read,
        settlements=settlement_results(lake, events, catalogue, until=now),
        cross=cross,
        listed=listed,
        as_of=now,
        readings=preregistration.rules_readings(captures, appendix),
    )


def coverage_table(
    lake: Lake, cutoff: datetime, season: int | None = None
) -> Mapping[tuple[str, str], dict[str, int]]:
    """Counts of contracts that qualify and that fail each filter at `cutoff`. No probability, no score."""
    from cfp.markets.contest_inputs import coverage, venue_quotes

    catalogue = lake.as_of("market_catalogue", cutoff, "live", season=season).frame
    quotes = lake.as_of("market_quotes", cutoff, "live", season=season).frame
    return coverage(venue_quotes(quotes, catalogue), cutoff)
