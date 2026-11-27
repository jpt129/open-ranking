"""The preregistered market contest (MK-01..03). Evaluation only: nothing here feeds a predictor.

Plain data in, a report out. A venue's probability is the midpoint of its last two-sided book at or before
the issue's cutoff, kept only if that book is within 30 minutes of the cutoff and no wider than five
points. The benchmark is the median of the qualifying venues. The score is paired log loss, ours minus the
benchmark, with probabilities clipped for log loss only and the clips counted. Repeated issues are averaged
within team, event and horizon. One season is a pilot and carries no claim.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

FRESH: Final = timedelta(minutes=30)
MAX_SPREAD: Final = 0.05
CLIP: Final = (0.000001, 0.999999)
_SLACK: Final = 1e-9  # a spread of exactly five points is stored as a float


class ContestError(ValueError):
    """An input the contest cannot score."""


@dataclass(frozen=True)
class VenueQuote:
    """One archived book for a team's contract on one event."""

    venue: str
    team_id: str
    event: str
    ts: datetime
    bid: float | None
    ask: float | None


@dataclass(frozen=True)
class Matched:
    """One team, event and issue: our published probability, the qualifying venues', and what happened."""

    team_id: str
    event: str
    horizon: str
    ours: float
    venues: Mapping[str, float]
    outcome: bool


def qualify(
    quotes: Sequence[VenueQuote], cutoff: datetime
) -> tuple[dict[tuple[str, str, str], float], list[dict[str, Any]]]:
    """Midpoints of the books that pass the filters, and every exclusion with its reason."""
    last: dict[tuple[str, str, str], VenueQuote] = {}
    seen: set[tuple[str, str, str]] = set()
    for q in quotes:
        key = (q.venue, q.team_id, q.event)
        seen.add(key)
        if q.ts <= cutoff and (key not in last or q.ts > last[key].ts):
            last[key] = q
    kept: dict[tuple[str, str, str], float] = {}
    excluded: list[dict[str, Any]] = []

    def out(key: tuple[str, str, str], reason: str, q: VenueQuote | None) -> None:
        row: dict[str, Any] = {"venue": key[0], "team_id": key[1], "event": key[2], "reason": reason}
        if q is not None:
            row |= {"ts": q.ts.isoformat(), "bid": q.bid, "ask": q.ask}
        excluded.append(row)

    for key in sorted(seen):
        book = last.get(key)
        if book is None:
            out(key, "no_quote_by_cutoff", None)
        elif book.bid is None or book.ask is None:
            out(key, "one_sided", book)
        elif book.bid > book.ask:
            raise ContestError(f"{key}: bid above ask at {book.ts.isoformat()}")
        elif cutoff - book.ts > FRESH:
            out(key, "stale", book)
        elif book.ask - book.bid > MAX_SPREAD + _SLACK:
            out(key, "wide", book)
        else:
            kept[key] = (book.bid + book.ask) / 2
    return kept, excluded


def benchmark(venues: Mapping[str, float]) -> float | None:
    """The median qualifying venue probability; None when no venue qualifies."""
    return statistics.median(venues.values()) if venues else None


def prereg_in_force(posted: datetime | None, first_cutoff: datetime) -> bool:
    """True only if the preregistration's hash was public before the first scored issue's cutoff."""
    return posted is not None and posted < first_cutoff


def _clip(p: float) -> tuple[float, bool]:
    if not 0.0 <= p <= 1.0:
        raise ContestError(f"{p} is not a probability")
    clipped = min(max(p, CLIP[0]), CLIP[1])
    return clipped, clipped != p


def _loss(p: float, y: bool) -> float:
    return -math.log(p if y else 1.0 - p)


def _summary(units: Mapping[tuple[str, str, str], list[tuple[float, float]]], n: int) -> dict[str, Any]:
    """Mean over units of each unit's mean (log loss, Brier)."""
    if not units:
        return {"n": 0, "log_loss": None, "brier": None}
    per = [
        (statistics.fmean(v[0] for v in rows), statistics.fmean(v[1] for v in rows))
        for rows in units.values()
    ]
    return {
        "n": n,
        "log_loss": statistics.fmean(p[0] for p in per),
        "brier": statistics.fmean(p[1] for p in per),
    }


def contest(
    rows: Sequence[Matched],
    *,
    prereg_posted: datetime | None = None,
    first_cutoff: datetime | None = None,
) -> dict[str, Any]:
    """The contest report. With `first_cutoff` given, the preregistration must have been posted before it."""
    if first_cutoff is not None and not prereg_in_force(prereg_posted, first_cutoff):
        return {
            "status": "market contest not run",
            "reason": "the preregistration was not hashed before the first scored issue",
        }
    ours: dict[tuple[str, str, str], list[tuple[float, float]]] = {}
    bench: dict[tuple[str, str, str], list[tuple[float, float]]] = {}
    paired: dict[tuple[str, str, str], list[tuple[float, float]]] = {}
    venues: dict[str, dict[tuple[str, str, str], list[tuple[float, float]]]] = {}
    counts: dict[str, int] = {}
    clips = {"ours": 0, "benchmark": 0}
    raw = {"ours": 0.0, "benchmark": 0.0}
    matched = unmatched = 0
    for row in rows:
        median = benchmark(row.venues)
        if median is None:
            unmatched += 1
            continue
        matched += 1
        key = (row.team_id, row.event, row.horizon)
        y = 1.0 if row.outcome else 0.0
        mine, clipped_mine = _clip(row.ours)
        theirs, clipped_theirs = _clip(median)
        clips["ours"] += clipped_mine
        clips["benchmark"] += clipped_theirs
        raw["ours"] += row.ours
        raw["benchmark"] += median
        a, b = _loss(mine, row.outcome), _loss(theirs, row.outcome)
        ours.setdefault(key, []).append((a, (row.ours - y) ** 2))
        bench.setdefault(key, []).append((b, (median - y) ** 2))
        paired.setdefault(key, []).append((a - b, (row.ours - y) ** 2 - (median - y) ** 2))
        for venue, p in row.venues.items():
            venues.setdefault(venue, {}).setdefault(key, []).append(
                (_loss(_clip(p)[0], row.outcome), (p - y) ** 2)
            )
            counts[venue] = counts.get(venue, 0) + 1
    difference = _summary(paired, matched)
    return {
        "status": "scored",
        "label": "pilot: one season; no claim",
        "matched": matched,
        "unmatched": unmatched,
        "units": len(ours),
        "clips": clips,
        "raw_total": raw,
        "ours": _summary(ours, matched),
        "benchmark": _summary(bench, matched),
        "paired": {
            "n": matched,
            "log_loss_difference": difference["log_loss"],
            "brier_difference": difference["brier"],
        },
        "venues": {venue: _summary(units, counts[venue]) for venue, units in sorted(venues.items())},
    }
