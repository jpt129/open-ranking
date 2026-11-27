"""The market contest report (MK-01..03; docs/PREREGISTRATION_2026.md). Evaluation only.

Plain data in, one document out. Nothing is scored unless the preregistration is in force. The outcome is
the bracket the committee announced. Issues that are not scored are listed with their reasons and counted
beside those that are; every excluded quote is listed with its reason. One season is a pilot: the report
carries its intervals and makes no claim.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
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
from cfp.markets.prereg import NOT_RUN, RulesChange, excluded_at
from cfp.markets.settlement import compare

PRODUCT: Final = "shadow_committee_weekly"
VENUES: Final = ("kalshi", "polymarket")
HORIZONS: Final = ("issue1", "issue2", "issue3_4")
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
            "reason": "the edition records no bubble cohort",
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
) -> dict[str, Any]:
    """The contest report for the bracket's season.

    `prereg` is `cfp.markets.prereg.verify`'s answer; unless it is in force the report reads "market
    contest not run" and holds no score. `editions` are edition documents as issued; those of another
    season or product are not this contest's and are left out.
    """
    if not prereg.get("in_force"):
        return {"status": NOT_RUN, "reason": prereg.get("reason"), "preregistration": dict(prereg)}
    contracts = _contracts(catalogue)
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
    excluded: list[dict[str, Any]] = []
    rows: list[Matched] = []
    bubble: list[dict[str, Any]] = []
    by_cutoff: dict[datetime, str] = {}
    on_file: set[datetime] = set()
    for edition in mine:
        cutoff = datetime.fromisoformat(edition["cutoff_utc"])
        entry = {"edition_id": edition.get("edition_id"), "cutoff_utc": cutoff.isoformat()}
        fine, reason = eligibility(edition)
        if cutoff not in ISSUES_2026:
            excluded.append(entry | {"reason": "not one of the pilot's issues"})
            continue
        first_live = (
            edition.get("mode") == "live" and not edition.get("dry_run") and not edition.get("supersedes")
        )
        if first_live:
            if cutoff in on_file:
                raise ValueError(f"two first editions are on file for the issue at {cutoff.isoformat()}")
            on_file.add(cutoff)
        if not fine:
            excluded.append(entry | {"reason": reason})
            continue
        by_cutoff[cutoff] = str(edition.get("edition_id"))
        barred = excluded_at(changes, cutoff)
        kept = quotes.filter(
            ~pl.struct("venue", "ticker").is_in([{"venue": v, "ticker": t} for v, t in barred])
            if barred
            else pl.lit(True)
        )
        found, detail = matched_rows(edition, venue_quotes(kept, contracts), known)
        barred_keys = {key_of[k]: change for k, change in barred.items() if k in key_of}
        for out in detail["excluded_quotes"]:
            change = barred_keys.get((out["venue"], out["team_id"], out["event"]))
            if change is not None:
                out["reason"] = "rules_text_changed"
                out["rules_first_seen_utc"] = change.first_seen.isoformat()
        ours = our_probabilities(edition)
        totals = {
            "teams": len(edition["final_field"]["forecast"]["teams"]),
            "p_field": sum(p for (_, event), p in ours.items() if event == "make_playoff"),
            "p_top4_seed": sum(p for (_, event), p in ours.items() if event == "top4_seed"),
        }
        scored.append(entry | detail | {"published_totals": totals, "rows": len(found)})
        rows.extend(found)
        bubble.append(_bubble(edition, found, bracket.field))
    report = contest(rows)
    if not scored:
        report["status"] = "no issue scored"
    horizons = {
        name: "scored" if any(ISSUES_2026[c] == name for c in by_cutoff) else "no scored issue"
        for name in HORIZONS
    }
    listed = [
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
    return report | {
        "season": bracket.season,
        "preregistration": dict(prereg),
        "issues": {
            "scored": len(scored),
            "excluded": len(excluded),
            "scored_editions": scored,
            "excluded_editions": excluded,
            "pilot_issues_with_no_edition": [c.isoformat() for c in sorted(ISSUES_2026) if c not in on_file],
        },
        "horizons": horizons,
        "bubble": {"label": BUBBLE_LABEL, "issues": bubble},
        "rules_text": dict(rules_summary or {}) | {"changes": listed},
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
    return "none" if value is None else f"{value:+.{digits}f}"


def _event_lines(name: str, block: Mapping[str, Any]) -> list[str]:
    title = name if name == PRIMARY else f"{name} (secondary; reported separately)"
    coverage = ", ".join(f"{k} {v}" for k, v in block["venue_coverage"].items())
    interval = block["interval"]
    lines = [
        f"{title}",
        f"  rows matched {block['matched']}; unmatched {block['unmatched']}; units {block['units']}",
        f"  venues qualifying per matched row: {coverage}",
        f"  paired log loss, ours minus benchmark: {_number(block['paired']['log_loss_difference'])} "
        f"(95% interval {_number(interval['low'])} to {_number(interval['high'])}, "
        f"{interval['teams']} teams resampled, seed {interval['seed']})",
        f"  note: {interval['caveat']}",
        f"  Brier, ours {_number(block['ours']['brier'])}; benchmark {_number(block['benchmark']['brier'])}",
        f"  contested rows (benchmark {block['contested']['range'][0]} to {block['contested']['range'][1]}): "
        f"{block['contested']['n']}; paired log loss {_number(block['contested']['log_loss_difference'])}",
        f"  clipped for log loss only: ours {block['clips']['ours']}; "
        f"benchmark {block['clips']['benchmark']}",
    ]
    for venue, score in block["venues"].items():
        lines.append(
            f"  {venue} alone, on its {score['n']} rows: log loss {_number(score['log_loss'])}; "
            f"Brier {_number(score['brier'])}"
        )
    for horizon, part in block["horizons"].items():
        lines.append(
            f"  {horizon}: matched {part['matched']}; paired log loss "
            f"{_number(part['paired']['log_loss_difference'])}"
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
        f"issues scored {issues['scored']}; excluded {issues['excluded']}",
    ]
    lines += [f"  scored: {i['edition_id']} ({i['horizon']})" for i in issues["scored_editions"]]
    lines += [f"  excluded: {i['edition_id']}: {i['reason']}" for i in issues["excluded_editions"]]
    lines += [f"  no edition on file for the issue at {c}" for c in issues["pilot_issues_with_no_edition"]]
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
                f"{_number(row['mean_forecast'], 3)}; Brier {_number(row['brier'])}; benchmark Brier "
                f"{_number(row['benchmark']['brier'])} on {row['benchmark']['n']}"
            )
    quotes = sum(len(i["excluded_quotes"]) for i in issues["scored_editions"])
    lines.append(f"excluded quotes, each listed with its reason in the document: {quotes}")
    changes = report["rules_text"]["changes"]
    lines.append(f"rules text changed since the hash: {len(changes)} contract(s)")
    unseen = report["rules_text"].get("contracts_never_seen") or []
    if unseen:
        lines.append(f"  listed in the appendix and never seen in an archived listing: {len(unseen)}")
    lines += [
        f"  {c['venue']} {c['contract']}: first seen {c['first_seen_utc']}; "
        f"excluded from {c['excluded_from']}"
        for c in changes
    ]
    for venue in VENUES:
        state = report["settlement"][venue]
        lines.append(f"settlement, {venue}: {state['status']}")
        lines += [
            f"  {d['team_id']} {d['event']}: venue {d['venue_settled']}, announced {d['announced']}"
            for d in state.get("differences", [])
        ]
    cross = report["outcomes"]["rules_cross_check"]
    lines.append(f"outcomes: {report['outcomes']['source']}; rules cross-check: {cross['status']}")
    lines += [f"  rules finding: {finding}" for finding in cross.get("findings") or []]
    return "\n".join(lines) + "\n"
