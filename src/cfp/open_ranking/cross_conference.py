"""VT-09: how much an edition's order rests on the fitted league effects. A diagnostic, never a setting.

Three things are worked from the edition's own games, settings and draw, and from nothing else:

- the order when the strength fit has no league effects (variants A and B below);
- each league's fitted effect and the number of fitted games against other leagues it rests on;
- the range of each league's effect when each game between leagues is left out of the fit in turn.

Nothing here is read by the ledger, the ordering or the edition. No draw is random.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import polars as pl

from cfp.open_ranking.ordering import rank_teams
from cfp.open_ranking.sensitivity import fitted_games, weighted_totals
from cfp.open_ranking.strength import INDEPENDENT, Engine, Params

PINNED: Final = 1e9  # a ridge penalty this large holds every league effect at zero
LABEL: Final = (
    "A diagnostic of the published order, never a setting: no number here is read by the ranking, and no "
    "setting was chosen or changed in the light of it."
)
SUMMARY: Final = (
    "The ranking estimates how strong each league is from the games its teams played against other leagues, "
    "and a team's opponents are rated partly by their league. There are few such games, so this section "
    "shows how much of the order rests on them. The first table gives each team's published rank beside its "
    "rank when the fit is run with no league effects at all, so that every team is rated on its own results "
    "alone. The second gives each league's fitted effect, the number of games against other leagues it rests "
    "on, and how far it moves when any one of those games is left out. Where the two ranks are far apart, "
    "the team's place depends on the league estimate. Neither order is the correct one: the published order "
    "may give a league too much or too little credit, and the order without league effects ignores what the "
    "games between leagues do show. The published order is the ranking; the other is a check on it."
)
CAVEAT: Final = (  # John's wording, 30 Nov 2026; printed after the league table
    "Leaving out one game at a time moves no league's effect by much. That shows no single game drives "
    "it. It does not show that the estimate is certain: each rests on a few dozen games, and the model "
    "gives every member of a league the same lift."
)
NOTES: Final = (
    "The published fit gives each team a strength equal to its league's effect plus its own deviation, both "
    "shrunk toward zero. Independents have no league effect.",
    "Variant B, shown on the page: league effects are held at zero, and the penalty on each team's own "
    "deviation is lowered to 1/(1/lambda_c + 1/lambda_u) of the frozen values, so that a team keeps the "
    "freedom it had in total.",
    "Variant A, in this file as rank_no_league_a: league effects are held at zero and the penalty on each "
    "team's own deviation stays as frozen. It shrinks every team harder than the published fit does and "
    "moves ranks further than variant B.",
    "In both variants the games, the link scale, the margin cap, the bubble band rule, the ledger "
    "arithmetic, head-to-head and the draw are the edition's.",
    "A league's effect is from the fit of all fitted games. The ledger rates each team's opponents with "
    "that team's own games removed, so the effect inside any one team's ledger differs slightly.",
    "Games against other leagues: fitted games in which exactly one team belongs to the league. A game "
    "against an independent counts.",
    "The range: every fitted game whose two teams are not in the same league is left out of the fit in "
    "turn, one at a time, and the league's effect is refitted. The range runs from the lowest to the "
    "highest effect found; the game whose removal gave each end is named.",
    "Effects are in points of margin per game, published as whole hundredths of a point.",
)


class CrossConferenceError(ValueError):
    """The diagnostic cannot be worked from the games given."""


@dataclass(frozen=True)
class LeagueEffect:
    league: str
    effect: float  # points per game, in the fit of all fitted games
    games: int  # fitted games with exactly one team in the league
    low: float  # lowest effect with one game between leagues left out
    high: float
    low_game: str
    high_game: str
    left_out: int  # games left out in turn


def variant_params(params: Params, variant: str) -> Params:
    """The frozen settings with league effects held at zero: variant "a" or "b"."""
    if variant == "a":
        own = params.lambda_u
    elif variant == "b":
        own = 1.0 / (1.0 / params.lambda_c + 1.0 / params.lambda_u)
    else:
        raise CrossConferenceError(f"unknown variant {variant!r}")
    return Params(PINNED, own, params.cap, params.independent_penalty)


def no_league_ranks(
    games: pl.DataFrame, params: Params, t: float, season: int, draw: Mapping[str, int]
) -> dict[str, dict[str, int]]:
    """Every team's open rank under each variant: {"a": {team: rank}, "b": {team: rank}}."""
    out: dict[str, dict[str, int]] = {}
    for variant in ("a", "b"):
        changed = variant_params(params, variant)
        ones = dict.fromkeys(fitted_games(games, Engine(games, changed)), 1.0)
        totals = weighted_totals(games, changed, t, season, ones)
        out[variant] = {placed.team_id: placed.open_rank for placed in rank_teams(totals, games, draw)}
    return out


def _between(engine: Engine) -> list[bool]:
    """For each fitted game, in the fit's row order: its two teams are not in one league."""
    pairs = zip(engine._home, engine._away, strict=True)
    return [
        engine.conf[home] != engine.conf[away] or engine.conf[home] == INDEPENDENT for home, away in pairs
    ]


def interconference_games(games: pl.DataFrame, engine: Engine) -> list[str]:
    """The ids of the fitted games between leagues, in the fit's row order (ascending game id)."""
    ids = fitted_games(games, engine)
    return [game for game, flag in zip(ids, _between(engine), strict=True) if flag]


def _without(engine: Engine, row: int) -> Engine:
    """The engine with one fitted game removed from the fit."""
    keep = np.ones(engine._x.shape[0], dtype=bool)
    keep[row] = False
    other = copy.copy(engine)
    other._x = engine._x[keep]
    other._y = engine._y[keep]
    other._home = [team for team, flag in zip(engine._home, keep, strict=True) if flag]
    other._away = [team for team, flag in zip(engine._away, keep, strict=True) if flag]
    return other


def league_effects(games: pl.DataFrame, params: Params) -> list[LeagueEffect]:
    """Each league's effect, the games it rests on and its leave-one-game-out range; largest effect first."""
    engine = Engine(games, params)
    ids = fitted_games(games, engine)
    whole = engine.fit().conference
    between = _between(engine)
    count = dict.fromkeys(whole, 0)
    for home, away in zip(engine._home, engine._away, strict=True):
        a, b = engine.conf[home], engine.conf[away]
        if a != b:
            for league in (a, b):
                if league != INDEPENDENT:
                    count[league] += 1
    low = {league: (float("inf"), "") for league in whole}
    high = {league: (float("-inf"), "") for league in whole}
    left_out = 0
    for row, flag in enumerate(between):
        if not flag:
            continue
        left_out += 1
        found = _without(engine, row).fit().conference
        for league, value in found.items():
            low[league] = min(low[league], (value, ids[row]))
            high[league] = max(high[league], (value, ids[row]))
    if not left_out:
        raise CrossConferenceError("no fitted game is between leagues: the league effects rest on nothing")
    rows = [
        LeagueEffect(
            league,
            value,
            count[league],
            low[league][0],
            high[league][0],
            low[league][1],
            high[league][1],
            left_out,
        )
        for league, value in whole.items()
    ]
    return sorted(rows, key=lambda row: (-row.effect, row.league))


def _x100(points: float) -> int:
    return round(points * 100)


def section(
    edition: Mapping[str, Any], games: pl.DataFrame, params: Params, t: float, draw: Mapping[str, int]
) -> dict[str, Any]:
    """The `cross_conference` section of the sensitivity file for one edition. Whole numbers and words."""
    ranks = no_league_ranks(games, params, t, int(edition["season"]), draw)
    teams = sorted(edition["teams"], key=lambda team: team["order"])
    if set(ranks["a"]) != {team["team_id"] for team in teams}:
        raise CrossConferenceError("the fit without league effects does not rank the edition's teams")
    effects = league_effects(games, params)
    return {
        "label": LABEL,
        "summary": SUMMARY,
        "caveat": CAVEAT,
        "notes": list(NOTES),
        "variants": {
            "a": {"lambda_c": "league effects pinned at zero", "lambda_u": "as frozen"},
            "b": {
                "lambda_c": "league effects pinned at zero",
                "lambda_u": "1/(1/lambda_c + 1/lambda_u) of the frozen values",
            },
        },
        "teams": [
            {
                "team_id": team["team_id"],
                "open_rank": team["open_rank"],
                "rank_no_league_a": ranks["a"][team["team_id"]],
                "rank_no_league_b": ranks["b"][team["team_id"]],
            }
            for team in teams
        ],
        "leagues": [
            {
                "league": row.league,
                "effect_points_x100": _x100(row.effect),
                "games_against_other_leagues": row.games,
                "effect_range_points_x100": [_x100(row.low), _x100(row.high)],
                "lowest_without": row.low_game,
                "highest_without": row.high_game,
            }
            for row in effects
        ],
        "games_left_out_in_turn": effects[0].left_out,
    }
