"""Venue settlements set beside the committee's announcement (preregistration, section 2). Evaluation only.

If a venue settles a contract differently from the committee's announcement, the announcement is still the
outcome and the difference is reported. Nothing here changes an outcome or a score.

A result is "yes", "no", "other: <what the venue printed>" for anything else a venue settles to, or None
while the contract is not settled.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any, Final

from cfp.ingest.errors import SourceError

KALSHI_SETTLED: Final = frozenset({"determined", "finalized", "settled"})
NOTE: Final = (
    "the outcome scored is the committee's announcement; a venue's settlement is compared with it and "
    "never replaces it"
)


def kalshi_results(payload: Any) -> dict[str, str | None]:
    """Market ticker -> result, from a Kalshi events listing with nested markets."""
    out: dict[str, str | None] = {}
    for event in payload["events"]:
        for market in event["markets"]:
            ticker = str(market["ticker"])
            status, result = str(market["status"]), str(market.get("result") or "")
            if status not in KALSHI_SETTLED:
                if result:
                    raise SourceError(
                        f"kalshi {ticker}: result {result!r} on a contract with status {status!r}"
                    )
                out[ticker] = None
            elif result in ("yes", "no"):
                out[ticker] = result
            else:
                out[ticker] = f"other: {result or 'no result given'}"
    return out


def polymarket_results(payload: Any) -> dict[str, str | None]:
    """Yes-token id -> result, from a Polymarket (Gamma) events listing."""
    out: dict[str, str | None] = {}
    for event in payload:
        for market in event["markets"]:
            where = f"polymarket market {market.get('id')}"
            names, tokens = json.loads(market["outcomes"]), json.loads(market["clobTokenIds"])
            if sorted(names) != ["No", "Yes"] or len(tokens) != 2:
                raise SourceError(f"{where}: not a Yes/No market: {names}")
            token = str(tokens[names.index("Yes")])
            if not market.get("closed"):
                out[token] = None
                continue
            if not market.get("outcomePrices"):
                raise SourceError(f"{where}: closed with no settlement prices")
            prices = [str(p) for p in json.loads(market["outcomePrices"])]
            if len(prices) != 2:
                raise SourceError(f"{where}: {len(prices)} settlement prices")
            yes, no = float(prices[names.index("Yes")]), float(prices[names.index("No")])
            if (yes, no) == (1.0, 0.0):
                out[token] = "yes"
            elif (yes, no) == (0.0, 1.0):
                out[token] = "no"
            else:
                out[token] = f"other: {prices[names.index('Yes')]}/{prices[names.index('No')]}"
    return out


def compare(
    results: Mapping[tuple[str, str, str], str | None],
    outcomes: Mapping[tuple[str, str], bool],
    *,
    venues: Sequence[str],
) -> dict[str, Any]:
    """Per venue: how many contracts are settled, how many agree, and every one that differs.

    `results` maps (venue, team, event) to the venue's result. A venue with no entry at all reads
    "settlement not captured".
    """
    report: dict[str, Any] = {"note": NOTE}
    for venue in venues:
        mine = {key: value for key, value in results.items() if key[0] == venue}
        if not mine:
            report[venue] = {"status": "settlement not captured"}
            continue
        agree = 0
        differences: list[dict[str, str]] = []
        settled = {key: value for key, value in mine.items() if value is not None}
        for (_, team, event), value in sorted(settled.items()):
            if (team, event) not in outcomes:
                raise ValueError(f"no outcome for {team} on {event}")
            announced = "yes" if outcomes[(team, event)] else "no"
            if value == announced:
                agree += 1
            else:
                differences.append(
                    {"team_id": team, "event": event, "venue_settled": value, "announced": announced}
                )
        status = "differs" if differences else ("agrees" if settled else "nothing settled yet")
        report[venue] = {
            "status": status,
            "contracts": len(mine),
            "settled": len(settled),
            "not_settled": len(mine) - len(settled),
            "agree": agree,
            "differences": differences,
        }
    return report
