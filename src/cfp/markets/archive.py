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
    clarifications_text: bytes,
    clarifications_token: bytes | None,
) -> dict[str, Any]:
    """The contest report from the store. Raises `BracketMissing` or `NotSelectionDay` rather than score.

    Both hashed texts are checked first, the preregistration and its clarifications note: each must be the
    file that was hashed, with a token dated before Issue 1's cutoff. If either fails nothing is scored.
    """
    proof = preregistration.verify(prereg_text, token, min(ISSUES_2026))
    note = preregistration.verify(
        clarifications_text,
        clarifications_token,
        min(ISSUES_2026),
        expected=preregistration.CLARIFICATIONS_SHA256_2026,
    )
    note["reason"] = str(note["reason"]).replace("the preregistration file", "the file")
    if not proof["in_force"] or not note["in_force"]:
        reason = proof["reason"] if not proof["in_force"] else f"the clarifications note: {note['reason']}"
        return {
            "status": preregistration.NOT_RUN,
            "reason": reason,
            "preregistration": proof,
            "clarifications": note,
        }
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
    ) | {"clarifications": note}


def coverage_table(
    lake: Lake, cutoff: datetime, season: int | None = None
) -> Mapping[tuple[str, str], dict[str, int]]:
    """Counts of contracts that qualify and that fail each filter at `cutoff`. No probability, no score."""
    from cfp.markets.contest_inputs import coverage, venue_quotes

    catalogue = lake.as_of("market_catalogue", cutoff, "live", season=season).frame
    quotes = lake.as_of("market_quotes", cutoff, "live", season=season).frame
    return coverage(venue_quotes(quotes, catalogue), cutoff)


def coverage_report(
    lake: Lake, cutoff: datetime, events: Sequence[EventRef], prereg_text: str, season: int | None = None
) -> dict[str, Any]:
    """What the archive holds for an issue with this cutoff: counts and times only.

    The appendix's contracts, how many qualify and how many fail each filter; rows by which venues
    qualify; the capture that supplied the last books; whether each book's own capture carries the
    appendix's rules text. No probability of ours is read, no midpoint is returned and nothing is scored.
    """
    from cfp.markets.contest import qualify
    from cfp.markets.contest_inputs import venue_quotes

    captures = listing_captures(lake, events, until=cutoff)
    appendix = preregistration.appendix(prereg_text)
    changes, read = preregistration.rules_changes(captures, appendix)
    readings = preregistration.rules_readings(captures, appendix)
    listed = {(venue, ticker) for venue, ticker in read["appendix_tickers"]}
    catalogue = lake.as_of("market_catalogue", cutoff, "live", season=season).frame
    quotes = lake.as_of("market_quotes", cutoff, "live", season=season).frame
    contracts = (
        catalogue.filter(pl.col("question").is_in(list(EVENTS)) & pl.col("team_id").is_not_null())
        .sort("first_public_time")
        .unique(["venue", "ticker"], keep="last")
    )
    mine = [r for r in contracts.iter_rows(named=True) if (r["venue"], r["ticker"]) in listed]
    extra = sorted(
        f"{r['venue']}:{r['ticker']}"
        for r in contracts.iter_rows(named=True)
        if (r["venue"], r["ticker"]) not in listed
    )
    kept_contracts = contracts.filter(
        pl.struct("venue", "ticker").is_in([{"venue": r["venue"], "ticker": r["ticker"]} for r in mine])
    )
    found = venue_quotes(quotes, kept_contracts)
    kept, excluded = qualify(found, cutoff)
    table: dict[str, dict[str, int]] = {}
    for venue, _, event in kept:
        row = table.setdefault(f"{venue} {event}", {"contracts": 0})
        row["contracts"] += 1
        row["qualifies"] = row.get("qualifies", 0) + 1
    for out in excluded:
        row = table.setdefault(f"{out['venue']} {out['event']}", {"contracts": 0})
        row["contracts"] += 1
        row[out["reason"]] = row.get(out["reason"], 0) + 1
    venues_of: dict[tuple[str, str], set[str]] = {(q.team_id, q.event): set() for q in found}
    for venue, team, event in kept:
        venues_of[(team, event)].add(venue)
    split: dict[str, dict[str, int]] = {}
    for (_, event), which in sorted(venues_of.items()):
        name = "both" if len(which) > 1 else f"{next(iter(which))} only" if which else "no qualifying venue"
        row = split.setdefault(event, {"rows": 0})
        row["rows"] += 1
        row[name] = row.get(name, 0) + 1
    books = (
        quotes.filter((pl.col("kind") == "book") & (pl.col("ts_utc") <= cutoff))
        .sort("ts_utc")
        .unique(["venue", "ticker"], keep="last")
    )
    last: dict[str, dict[str, Any]] = {}
    states: dict[str, dict[str, int]] = {}
    odd: list[dict[str, Any]] = []
    for book in books.sort("venue", "ticker").iter_rows(named=True):
        contract = (book["venue"], book["ticker"])
        if contract not in listed:
            continue
        reading = preregistration.rules_at(readings, contract, book["ts_utc"])
        state = reading.state if reading else "no listing in the capture"
        per = states.setdefault(book["venue"], {})
        per[state] = per.get(state, 0) + 1
        if state != "same":
            odd.append({"venue": book["venue"], "ticker": book["ticker"], "state": state})
        held = last.setdefault(
            book["venue"], {"contracts_with_a_book": 0, "first": book["ts_utc"], "last": book["ts_utc"]}
        )
        held["contracts_with_a_book"] += 1
        held["first"], held["last"] = min(held["first"], book["ts_utc"]), max(held["last"], book["ts_utc"])
        if reading is not None:
            held["listing_utc"] = max(held.get("listing_utc", reading.at), reading.at)
    for held in last.values():
        first, final = held.pop("first"), held.pop("last")
        held["books_utc"] = [first.isoformat(), final.isoformat()]
        held["minutes_before_cutoff"] = [
            round((cutoff - final).total_seconds() / 60, 1),
            round((cutoff - first).total_seconds() / 60, 1),
        ]
        at = held.get("listing_utc")
        held["listing_utc"] = at.isoformat() if at else None
    return {
        "cutoff_utc": cutoff.isoformat(),
        "listings_archived_by_the_cutoff": len(captures),
        "appendix_contracts": len(appendix),
        "appendix_contracts_never_listed": read["contracts_never_seen"],
        "contracts_not_in_the_appendix": extra,
        "coverage": dict(sorted(table.items())),
        "rows_by_qualifying_venue": split,
        "last_books": dict(sorted(last.items())),
        "rules_text_in_the_book_s_capture": {v: dict(sorted(s.items())) for v, s in sorted(states.items())},
        "rules_text_not_matching": odd,
        "rules_text_seen_to_differ": [
            {
                "venue": c.venue,
                "contract": c.key,
                "last_same_utc": c.last_same.isoformat() if c.last_same else None,
                "first_seen_utc": c.first_seen.isoformat(),
            }
            for c in changes
        ],
    }
