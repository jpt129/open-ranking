"""The market contest report (MK-01..03; docs/PREREGISTRATION_2026.md). Evaluation only.

Plain data in, one document out. Nothing is scored unless the preregistration is in force. The outcome is
the bracket the committee announced. Issues that are not scored are listed with their reasons and counted
beside those that are; every excluded quote is listed with its reason. One season is a pilot: the report
carries its intervals and makes no claim.
"""

from __future__ import annotations

import statistics
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from typing import Any, Final

import polars as pl

from cfp.markets.contest import Matched, benchmark, contest
from cfp.markets.contest_inputs import (
    EVENTS,
    ISSUES_2026,
    PRIMARY,
    eligibility,
    matched_rows,
    our_probabilities,
    venue_quotes,
)
from cfp.markets.outcomes import Bracket, outcomes
from cfp.markets.prereg import NOT_RUN, Reading, RulesChange, excluded_at, rules_at
from cfp.markets.settlement import compare

PRODUCT: Final = "shadow_committee_weekly"
VENUES: Final = ("kalshi", "polymarket")
HORIZONS: Final = ("issue1", "issue2", "issue3_4")
MISSING: Final = "rules text missing"
BUBBLE_LABEL: Final = (
    "descriptive: the cohort is about ten teams per issue (SPEC VT-12, frozen at issue and recorded in the "
    "edition); no conclusion is drawn from it"
)
OUTCOME_NOTE: Final = (
    "the rules engine is run on the Selection Day release as a cross-check only; a difference is a rules "
    "finding and never changes an outcome"
)


def _contracts(catalogue: pl.DataFrame) -> pl.DataFrame:
    """The latest version of each contest contract that has a team."""
    return (
        catalogue.filter(pl.col("question").is_in(list(EVENTS)) & pl.col("team_id").is_not_null())
        .sort("first_public_time")
        .unique(["venue", "ticker"], keep="last")
    )


def _bubble(edition: Mapping[str, Any], rows: Sequence[Matched], field: Mapping[str, int]) -> dict[str, Any]:
    """Our field probabilities on the edition's own bubble cohort, beside what happened. Descriptive."""
    noise = edition.get("rank_noise") or {}
    cohort = (noise.get("pairwise") or {}).get("teams")
    if not cohort:
        return {
            "edition_id": edition.get("edition_id"),
            "cohort": None,
            "reason": str(noise.get("pairwise_error") or "the edition records no bubble cohort"),
        }
    ours = our_probabilities(edition)
    mine = [(ours[(team, PRIMARY)], team in field) for team in cohort if (team, PRIMARY) in ours]
    medians = {row.team_id: benchmark(row.venues) for row in rows if row.event == PRIMARY}
    theirs = [(p, team in field) for team in cohort if (p := medians.get(team)) is not None]

    def brier(pairs: Sequence[tuple[float, bool]]) -> float | None:
        return statistics.fmean((p - y) ** 2 for p, y in pairs) if pairs else None

    return {
        "edition_id": edition.get("edition_id"),
        "cohort": list(cohort),
        "n": len(mine),
        "in_field": sum(y for _, y in mine),
        "mean_forecast": statistics.fmean(p for p, _ in mine) if mine else None,
        "brier": brier(mine),
        "benchmark": {
            "n": len(theirs),
            "mean": statistics.fmean(p for p, _ in theirs) if theirs else None,
            "brier": brier(theirs),
        },
    }


def _books(
    quotes: pl.DataFrame, key_of: Mapping[tuple[str, str], tuple[str, str, str]], cutoff: datetime
) -> list[dict[str, Any]]:
    """The last archived book of each contract at or before the cutoff, with its depth, as archived."""
    books = quotes.filter((pl.col("kind") == "book") & (pl.col("ts_utc") <= cutoff)).sort("ts_utc")
    out = []
    for row in books.unique(["venue", "ticker"], keep="last").sort("venue", "ticker").iter_rows(named=True):
        key = key_of.get((row["venue"], row["ticker"]))
        if key is None:
            continue
        out.append(
            {
                "venue": row["venue"],
                "ticker": row["ticker"],
                "team_id": key[1],
                "event": key[2],
                "ts": row["ts_utc"].isoformat(),
                "bid": row["bid"],
                "ask": row["ask"],
                "bid_size": row.get("bid_size"),
                "ask_size": row.get("ask_size"),
            }
        )
    return out


def build(
    *,
    editions: Sequence[Mapping[str, Any]],
    quotes: pl.DataFrame,
    catalogue: pl.DataFrame,
    bracket: Bracket,
    prereg: Mapping[str, Any],
    changes: Sequence[RulesChange] = (),
    rules_summary: Mapping[str, Any] | None = None,
    settlements: Mapping[tuple[str, str, str], str | None] | None = None,
    cross: Mapping[str, Any] | None = None,
    listed: Collection[tuple[str, str]] | None = None,
    as_of: datetime | None = None,
    readings: Mapping[tuple[str, str], Sequence[Reading]] | None = None,
) -> dict[str, Any]:
    """The contest report for the bracket's season.

    `prereg` is `cfp.markets.prereg.verify`'s answer; unless it is in force the report reads "market
    contest not run" and holds no score. `editions` are edition documents as issued; those of another
    season or product are not this contest's and are left out. `listed` is the appendix's contracts as
    (venue, store ticker): with it, a contract the appendix does not list is left out and named.
    `readings` is what each archived listing showed of each contract's rules text: with it, a book counts
    only if the listing in its own capture carried the appendix's text.
    """
    if not prereg.get("in_force"):
        return {"status": NOT_RUN, "reason": prereg.get("reason"), "preregistration": dict(prereg)}
    contracts = _contracts(catalogue)
    unlisted: list[dict[str, str]] = []
    if listed is not None:
        wanted = set(listed)
        unlisted = [
            {
                "venue": r["venue"],
                "ticker": r["ticker"],
                "team_id": r["team_id"],
                "event": EVENTS[r["question"]],
            }
            for r in contracts.sort("venue", "ticker").iter_rows(named=True)
            if (r["venue"], r["ticker"]) not in wanted
        ]
        contracts = contracts.filter(
            pl.struct("venue", "ticker").is_in([{"venue": v, "ticker": t} for v, t in sorted(wanted)])
        )
    key_of = {
        (r["venue"], r["ticker"]): (r["venue"], r["team_id"], EVENTS[r["question"]])
        for r in contracts.iter_rows(named=True)
    }
    known = outcomes(bracket, sorted({team for _, team, _ in key_of.values()}))
    mine = sorted(
        (e for e in editions if e.get("season") == bracket.season and e.get("product", PRODUCT) == PRODUCT),
        key=lambda e: (e["cutoff_utc"], str(e.get("edition_id"))),
    )
    scored: list[dict[str, Any]] = []
    excluded: dict[datetime, dict[str, Any]] = {}
    others: list[dict[str, Any]] = []
    rows: list[Matched] = []
    bubble: list[dict[str, Any]] = []
    by_cutoff: dict[datetime, str] = {}
    on_file: set[datetime] = set()
    without: dict[str, int] = {}
    missing: dict[str, list[str]] = {}
    for edition in mine:
        cutoff = datetime.fromisoformat(edition["cutoff_utc"])
        entry = {"edition_id": edition.get("edition_id"), "cutoff_utc": cutoff.isoformat()}
        fine, reason = eligibility(edition)
        if cutoff not in ISSUES_2026:
            others.append(entry | {"reason": "not one of the pilot's issues"})
            continue
        first_live = (
            edition.get("mode") == "live" and not edition.get("dry_run") and not edition.get("supersedes")
        )
        if not first_live:
            others.append(entry | {"reason": reason})
            continue
        if cutoff in on_file:
            raise ValueError(f"two first editions are on file for the issue at {cutoff.isoformat()}")
        on_file.add(cutoff)
        if not fine:
            excluded[cutoff] = entry | {"horizon": ISSUES_2026[cutoff], "reason": reason}
            continue
        by_cutoff[cutoff] = str(edition.get("edition_id"))
        barred = excluded_at(changes, cutoff)
        books = _books(quotes, key_of, cutoff)
        blank: dict[tuple[str, str], Reading | None] = {}
        if readings is not None:
            for held in books:
                contract = (held["venue"], held["ticker"])
                reading = rules_at(readings, contract, datetime.fromisoformat(held["ts"]))
                held["rules_text_in_this_capture"] = reading.state if reading else "no listing"
                if contract not in barred and (reading is None or reading.state != "same"):
                    blank[contract] = reading
        out_of_it = [*barred, *blank]
        kept = quotes.filter(
            ~pl.struct("venue", "ticker").is_in([{"venue": v, "ticker": t} for v, t in out_of_it])
            if out_of_it
            else pl.lit(True)
        )
        found, detail = matched_rows(edition, venue_quotes(kept, contracts), known)
        barred_keys = {key_of[k]: change for k, change in barred.items() if k in key_of}
        blank_keys = {key_of[k]: reading for k, reading in blank.items()}
        for out in detail["excluded_quotes"]:
            key = (out["venue"], out["team_id"], out["event"])
            change = barred_keys.get(key)
            if change is not None:
                out["reason"] = "rules_text_changed"
                out["rules_last_same_utc"] = change.last_same.isoformat() if change.last_same else None
                out["rules_first_seen_utc"] = change.first_seen.isoformat()
            elif key in blank_keys:
                seen = blank_keys[key]
                out["reason"] = MISSING
                out["listing_utc"] = seen.at.isoformat() if seen else None
                out["listing_raw_hash"] = seen.raw_hash if seen else None
        missing[str(edition.get("edition_id"))] = sorted(f"{v}:{t}" for v, t in blank)
        with_contract = {(team, event) for _, team, event in key_of.values()}
        alone = {
            name: sorted(team for team, event in our_probabilities(edition) if event == name)
            for name in EVENTS.values()
        }
        alone = {
            name: [team for team in teams if (team, name) not in with_contract]
            for name, teams in alone.items()
        }
        for lacking in detail["no_probability"]:
            without[lacking["event"]] = without.get(lacking["event"], 0) + 1
        ours = our_probabilities(edition)
        totals = {
            "teams": len(edition["final_field"]["forecast"]["teams"]),
            "p_field": sum(p for (_, event), p in ours.items() if event == "make_playoff"),
            "p_top4_seed": sum(p for (_, event), p in ours.items() if event == "top4_seed"),
        }
        table = [
            {
                "team_id": row.team_id,
                "event": row.event,
                "ours": row.ours,
                "venues": dict(sorted(row.venues.items())),
                "benchmark": benchmark(row.venues),
                "outcome": row.outcome,
            }
            for row in found
        ]
        scored.append(
            entry
            | detail
            | {
                "published_totals": totals,
                "teams_with_a_probability_and_no_contract": {
                    name: {"count": len(teams), "teams": teams} for name, teams in sorted(alone.items())
                },
                "label_leaked_with_no_dated_public_source": bool(edition.get("label_leaked")),
                "rows": table,
                "books": books,
            }
        )
        rows.extend(found)
        bubble.append(_bubble(edition, found, bracket.field))
    for cutoff in sorted(ISSUES_2026):
        if cutoff not in on_file:
            excluded[cutoff] = {
                "edition_id": None,
                "cutoff_utc": cutoff.isoformat(),
                "horizon": ISSUES_2026[cutoff],
                "reason": "no edition on file",
            }
    full = contest(rows)
    events = full["events"]
    for name, block in events.items():
        # a contract whose team the edition gives no probability is unmatched too (section 6)
        block["unmatched_no_probability"] = without.get(name, 0)
        block["unmatched_total"] = block["unmatched"] + without.get(name, 0)
    horizons = {
        name: "scored" if any(ISSUES_2026[c] == name for c in by_cutoff) else "no scored issue"
        for name in HORIZONS
    }
    changed = [
        {
            "venue": c.venue,
            "event": c.event,
            "contract": c.key,
            "team": c.team,
            "last_same_utc": c.last_same.isoformat() if c.last_same else None,
            "first_seen_utc": c.first_seen.isoformat(),
            "raw_hash": c.raw_hash,
            "found_sha256": c.found_sha256,
            "excluded_from": [name for cutoff, name in sorted(by_cutoff.items()) if c.first_seen <= cutoff],
        }
        for c in changes
    ]
    return {
        "status": full["status"] if scored else "no issue scored",
        "label": full["label"],
        "season": bracket.season,
        "store_read_as_of_utc": as_of.isoformat() if as_of else None,
        "events": events,
        "intervals": "no season-block interval is reported: there is one season (SPEC MK-03)",
        "preregistration": dict(prereg),
        "issues": {
            "scored": len(scored),
            "excluded": len(excluded),
            "scored_editions": scored,
            "excluded_issues": [excluded[c] for c in sorted(excluded)],
            "other_editions_not_counted": others,
        },
        "horizons": horizons,
        "contracts": {
            "compared": len(key_of),
            "restricted_to_the_appendix": listed is not None,
            "not_in_the_appendix": unlisted,
        },
        "bubble": {"label": BUBBLE_LABEL, "issues": bubble},
        "rules_text": dict(rules_summary or {})
        | {
            "rule": "a book is scored only if the listing in its own capture carries the appendix's rules "
            "text; a contract whose text was seen to differ is excluded from then on; a text that is "
            "missing costs that issue only",
            "checked_per_capture": readings is not None,
            "changes": changed,
            "missing_by_issue": missing,
        },
        "settlement": compare(settlements or {}, known, venues=VENUES),
        "outcomes": {
            "source": "the bracket the committee announced (data/cfp_brackets.csv)",
            "bracket_sha256": bracket.sha256,
            "first_public_utc": bracket.first_public.isoformat(),
            "field": dict(sorted(bracket.field.items(), key=lambda item: item[1])),
            "rules_cross_check": dict(cross) if cross is not None else {"status": "not run"},
            "note": OUTCOME_NOTE,
        },
    }


def _number(value: float | None, digits: int = 5) -> str:
    """A signed difference."""
    return "none" if value is None else f"{value:+.{digits}f}"


def _level(value: float | None, digits: int = 5) -> str:
    """A score or a probability, which has no sign."""
    return "none" if value is None else f"{value:.{digits}f}"


def _event_lines(name: str, block: Mapping[str, Any]) -> list[str]:
    title = name if name == PRIMARY else f"{name} (secondary; reported separately)"
    coverage = ", ".join(f"{k} {v}" for k, v in block["venue_coverage"].items())
    interval = block["interval"]
    lines = [
        f"{title}",
        f"  rows matched {block['matched']}; unmatched {block['unmatched_total']} "
        f"({block['unmatched']} with no qualifying venue, {block['unmatched_no_probability']} with no "
        f"probability in the edition); units {block['units']}",
        f"  venues qualifying per matched row: {coverage}",
        f"  paired log loss, ours minus benchmark: {_number(block['paired']['log_loss_difference'])} "
        f"(95% interval {_number(interval['low'])} to {_number(interval['high'])}, "
        f"{interval['teams']} teams resampled, seed {interval['seed']})",
        f"  note: {interval['caveat']}",
        f"  Brier, ours {_level(block['ours']['brier'])}; benchmark {_level(block['benchmark']['brier'])}",
        f"  contested rows (benchmark {block['contested']['range'][0]} to {block['contested']['range'][1]}): "
        f"{block['contested']['n']}; paired log loss {_number(block['contested']['log_loss_difference'])} "
        f"(95% interval {_number(block['contested']['interval']['low'])} to "
        f"{_number(block['contested']['interval']['high'])})",
        f"  paired Brier difference: {_number(block['paired']['brier_difference'])} (95% interval "
        f"{_number(block['brier_interval']['low'])} to {_number(block['brier_interval']['high'])})",
        f"  clipped for log loss only: ours {block['clips']['ours']}; "
        f"benchmark {block['clips']['benchmark']}",
    ]
    for venue, score in block["venues"].items():
        lines.append(
            f"  {venue} alone, on its {score['n']} rows: log loss {_level(score['log_loss'])}; "
            f"Brier {_level(score['brier'])}"
        )
    for horizon, part in block["horizons"].items():
        lines.append(
            f"  {horizon}: matched {part['matched']}; paired log loss "
            f"{_number(part['paired']['log_loss_difference'])} (95% interval "
            f"{_number(part['interval']['low'])} to {_number(part['interval']['high'])})"
        )
    return lines


def summary(report: Mapping[str, Any]) -> str:
    """The report in words, for a reader. The JSON document is the record."""
    if report["status"] == NOT_RUN:
        return f"{NOT_RUN}: {report['reason']}\n"
    issues = report["issues"]
    lines = [
        f"Market contest, {report['season']}. {report['label']}.",
        "Against Kalshi and Polymarket only. No statement is made about sportsbooks.",
        f"preregistration: {report['preregistration']['reason']} "
        f"(token time {report['preregistration']['token_time_utc']})",
        f"  {report['preregistration']['token_check']}",
        *(
            [
                f"clarifications note: {report['clarifications']['reason']} "
                f"(token time {report['clarifications']['token_time_utc']})"
            ]
            if report.get("clarifications")
            else []
        ),
        f"issues scored {issues['scored']}; excluded {issues['excluded']}",
    ]
    for i in issues["scored_editions"]:
        totals = i["published_totals"]
        lines.append(
            f"  scored: {i['edition_id']} ({i['horizon']}); probabilities as published sum to "
            f"{_level(totals['p_field'], 4)} (field) and {_level(totals['p_top4_seed'], 4)} (top-four seed) "
            f"over {totals['teams']} teams"
        )
        for name, lone in i["teams_with_a_probability_and_no_contract"].items():
            lines.append(
                f"    {name}: {lone['count']} team(s) with a probability and no contract at either venue "
                f"(not rows)"
            )
        if i["label_leaked_with_no_dated_public_source"]:
            lines.append(
                "    this edition is marked as leaked, with no public source dated before its cutoff on "
                "record: scored"
            )
    lines += [
        f"  excluded: the issue at {i['cutoff_utc']} ({i['edition_id'] or 'no edition'}): {i['reason']}"
        for i in issues["excluded_issues"]
    ]
    lines += [
        f"  not an issue of the contest: {i['edition_id']}: {i['reason']}"
        for i in issues["other_editions_not_counted"]
    ]
    lines.append(f"  {report['intervals']}")
    extra = report["contracts"]["not_in_the_appendix"]
    lines.append(
        f"contracts compared {report['contracts']['compared']}; listed by a venue but not in the "
        f"appendix, left out: {len(extra)}"
    )
    lines += [f"  horizon {name}: {state}" for name, state in report["horizons"].items()]
    for name, block in report["events"].items():
        lines += _event_lines(name, block)
    lines.append(f"bubble ({report['bubble']['label']})")
    for row in report["bubble"]["issues"]:
        if row["cohort"] is None:
            lines.append(f"  {row['edition_id']}: {row['reason']}")
        else:
            lines.append(
                f"  {row['edition_id']}: {row['n']} teams, {row['in_field']} in the field; mean forecast "
                f"{_level(row['mean_forecast'], 3)}; Brier {_level(row['brier'])}; benchmark Brier "
                f"{_level(row['benchmark']['brier'])} on {row['benchmark']['n']}"
            )
    quotes = sum(len(i["excluded_quotes"]) for i in issues["scored_editions"])
    lines.append(f"excluded quotes, each listed with its reason in the document: {quotes}")
    changes = report["rules_text"]["changes"]
    lines.append(f"rules text changed since the hash: {len(changes)} contract(s)")
    unseen = report["rules_text"].get("contracts_never_seen") or []
    if unseen:
        lines.append(f"  listed in the appendix and never seen in an archived listing: {len(unseen)}")
    lines += [
        f"  {c['venue']} {c['contract']}: last the same {c['last_same_utc']}; first seen to differ "
        f"{c['first_seen_utc']}; excluded from {c['excluded_from']}"
        for c in changes
    ]
    for name, gone in report["rules_text"]["missing_by_issue"].items():
        lines.append(f"  {name}: {MISSING}: {len(gone)}{' (' + ', '.join(gone) + ')' if gone else ''}")
    gone = report["rules_text"].get("contracts_gone_from_the_latest_listings") or []
    if gone:
        lines.append(f"  no longer in a venue's latest listing: {len(gone)}")
    for venue in VENUES:
        state = report["settlement"][venue]
        lines.append(f"settlement, {venue}: {state['status']}")
        lines += [
            f"  {d['team_id']} {d['event']}: venue {d['venue_settled']}, announced {d['announced']}"
            for d in state.get("differences", [])
        ]
    cross = report["outcomes"]["rules_cross_check"]
    lines.append(f"outcomes: {report['outcomes']['source']}; rules cross-check: {cross['status']}")
    if cross.get("reason"):
        lines.append(f"  {cross['reason']}")
    lines += [f"  rules finding: {finding}" for finding in cross.get("findings") or []]
    return "\n".join(lines) + "\n"
