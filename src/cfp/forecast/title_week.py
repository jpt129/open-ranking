"""Title-week challenger for the field forecast (FF-04, VT-10, VT-14): a candidate, never the headline.

The baseline moves a team five places for any loss and nowhere for a win, and gives every team the same rank
noise. On the committee's final lists this model changes three things, each fitted on earlier seasons only:

1. the places a title-week loss costs (`drop`), chosen with
2. the places a title-week win gains (`lift`) and the temperature, by the likelihood of the final lists; and
3. the share of paths on which the teams of the six-conference group keep the order the results left them
   in (`keep`): (kept + 1) / (won + 2) over earlier seasons' group leaders that won in title week, where
   `kept` counts those still first of the group in the final list. Add-one smoothing, so never 0 or 1.

The baseline is published unchanged beside it. Nothing here reads a price, a poll taken after the cutoff, or
the season being forecast.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
from scipy.optimize import minimize

from cfp.forecast.final_field import BASELINE, Model, Passer, passer_drops
from cfp.forecast.noise_params import Example
from cfp.forecast.rank_noise import fit_temperature

NAME: Final = "title_week_c1"
ROLE: Final = "candidate, not the headline"
LABEL: Final = (  # the forecasting referee's sentence of 2 Dec 2026, word for word
    "challenger, not promoted: VT-14 cannot be said to be met (the rule's arithmetic passes on the "
    "2017–2025 replay, field log loss 27.75 to 24.37 and bubble Brier 0.1054 to 0.0922, but the model's "  # noqa: RUF001
    "form was chosen with those seasons, the 2026 forecasts and the 1 Dec list in view, three changes were "
    "tested together and no interval is reported); the six-conference group rule rests on an in-sample 11 "
    "of 11 and is not tested by the replay; test not blind; an unpublished experiment on a branch, 2026 is "
    "one season, a pilot."
)
NAME2: Final = "title_week_c2"
LABEL2: Final = (  # the forecasting referee's sentence of 2 Dec 2026 on c2, word for word
    "challenger, not promoted: VT-14 cannot be said to be met. The rule's arithmetic passes on the "
    "2017-2025 replay (field log loss 27.75 to 23.57, bubble Brier 0.1054 to 0.0853), but the gain is not "
    "distinguishable from noise: better than the baseline in 4 of 9 seasons and worse in each of "
    "2017-2021; seeded bootstrap over seasons, 95% interval for the change -10.4 to +1.5; five "
    "team-seasons carry all of it; against the first challenger (24.37) the interval is -4.9 to +3.4. "
    "The form was chosen on 2 Dec 2026 with 2014-2025, the 2026 forecasts and the 1 Dec list in view, and "
    "after a bookmaker's price for one team was quoted in conversation (no code reads a price; that it "
    "had no influence on the form cannot be tested); the changes were fitted together. The open-points "
    "term is kept on John's ruling, not on evidence: it adds nothing to the fit of who passes a loser on "
    "seasons left out, and its whole gain in the replayed score is one season, 2017. The fit pools the "
    "four-team seasons with 2024-2025, when top-12 losers fell less than it predicts (six teams). The "
    "six-conference group rule is not tested by the replay. Refereed once, 2 Dec 2026; test not blind; "
    "an unpublished experiment on a branch; 2026 is one season, a pilot."
)
RANKED: Final = 25
DROPS: Final = tuple(x / 2 for x in range(21))  # 0 to 10 places per title-week loss, in halves
LIFTS: Final = tuple(x / 2 for x in range(9))  # 0 to 4 places per title-week win, in halves


class TitleWeekError(ValueError):
    """The title-week model cannot be fitted from these examples."""


@dataclass(frozen=True)
class Fit:
    drop: float
    lift: float
    tau: float
    log_likelihood: float
    baseline_tau: float  # the baseline's own fit on the same lists: five places, no lift
    baseline_log_likelihood: float
    seasons: list[int]


@dataclass(frozen=True)
class GroupRecord:
    kept: int  # leaders that won in title week and were still first of the group in the final list
    won: int  # leaders that won in title week, where the final list shows the group's order

    @property
    def keep(self) -> float:
        return (self.kept + 1) / (self.won + 2)


def order(example: Example, drop: float, lift: float) -> list[str]:
    """The starting order after results: `drop` places down per loss, `lift` up per win, ties by start."""
    keyed = sorted(
        (place + 1 + drop * example.losses.get(team, 0) - lift * example.wins.get(team, 0), place, team)
        for place, team in enumerate(example.initial)
    )
    return [team for _, _, team in keyed]


def _finals(examples: Sequence[Example]) -> list[Example]:
    found = sorted(examples, key=lambda e: e.season)
    if not found or any(e.kind != "final" for e in found):
        raise TitleWeekError("the title-week model is fitted on final lists only, and needs at least one")
    if len({e.season for e in found}) != len(found):
        raise TitleWeekError("more than one final list for a season: pass one cutoff")
    return found


def fit(
    examples: Sequence[Example], *, drops: Sequence[float] = DROPS, lifts: Sequence[float] = LIFTS
) -> Fit:
    """The grid values and temperature that make the final lists most likely; ties go to the smaller.

    A one-value grid holds that setting fixed, which is how each change is tried on its own.
    """
    finals = _finals(examples)
    best: tuple[float, float, float, float] | None = None
    for drop in drops:
        for lift in lifts:
            got = fit_temperature([(order(e, drop, lift), e.actual) for e in finals])
            if best is None or got.log_likelihood > best[0] + 1e-9:
                best = (got.log_likelihood, drop, lift, got.tau)
    assert best is not None
    base = fit_temperature([(order(e, BASELINE.drop_title, 0.0), e.actual) for e in finals])
    return Fit(best[1], best[2], best[3], best[0], base.tau, base.log_likelihood, [e.season for e in finals])


def group_record(examples: Sequence[Example], groups: Mapping[int, frozenset[str]]) -> GroupRecord:
    """How often the group's leader, having won in title week, was still first of the group in the final list.

    The leader is the group's first team in the starting order. A season counts only if the leader won and
    did not lose that week and the final list ranks at least one team of the group; otherwise the group's
    order was not observed.
    """
    kept = won = 0
    for e in examples:
        members = groups.get(e.season, frozenset())
        leader = next((team for team in e.initial if team in members), None)
        if leader is None or e.losses.get(leader, 0) or not e.wins.get(leader, 0):
            continue
        ranked = [team for team in e.actual if team in members]
        if not ranked:
            continue
        won += 1
        kept += ranked[0] == leader
    return GroupRecord(kept, won)


def make(train_finals: Sequence[Example], groups: Mapping[int, frozenset[str]]) -> Model:
    """The model fitted on `train_finals`, which must all be earlier than the season it forecasts."""
    found = fit(train_finals)
    record = group_record(train_finals, groups)
    return Model(
        NAME, BASELINE.drop_regular, found.drop, found.tau, lift_title=found.lift, group_keep=record.keep
    )


def parts(train_finals: Sequence[Example], groups: Mapping[int, frozenset[str]]) -> list[Model]:
    """Each change on its own beside the baseline's drop and no lift (SC-06: tried one at a time)."""
    five = (BASELINE.drop_title,)
    drop = fit(train_finals, lifts=(0.0,))
    lift = fit(train_finals, drops=five)
    base = fit(train_finals, drops=five, lifts=(0.0,))
    keep = group_record(train_finals, groups).keep
    return [
        Model(f"{NAME}_drop_only", BASELINE.drop_regular, drop.drop, drop.tau),
        Model(
            f"{NAME}_lift_only", BASELINE.drop_regular, BASELINE.drop_title, lift.tau, lift_title=lift.lift
        ),
        Model(f"{NAME}_group_only", BASELINE.drop_regular, BASELINE.drop_title, base.tau, group_keep=keep),
    ]


# --- c2: a title-week loser's drop is the teams below it that pass it ------------------------------------


def drops(
    initial: Sequence[str],
    lost: Mapping[str, int],
    won: Mapping[str, int],
    resume: Mapping[str, int],
    passer: Passer,
) -> dict[str, float]:
    """Places each title-week loser moves down: the field run's own arithmetic, for one set of results."""
    teams = list(initial)
    if passer.per_kcp:
        for k, team in enumerate(teams):
            if lost.get(team):
                missing = [t for t in teams[k : k + passer.reach + 1] if t not in resume]
                if missing:
                    raise TitleWeekError(f"{missing[0]} has no open points, and this model needs them")
    points = np.array([resume.get(team, 0) / 1000.0 for team in teams], dtype=np.float64)
    is_lost = np.array([[bool(lost.get(team)) for team in teams]], dtype=bool)
    is_won = np.array([[bool(won.get(team)) for team in teams]], dtype=bool)
    moved = passer_drops(passer, is_lost, is_won, points)[0]
    return {team: float(moved[k]) for k, team in enumerate(teams) if lost.get(team)}


def _pairs(example: Example, reach: int, resume: bool) -> list[tuple[float, float, float, float]]:
    """(places below, it won, open-points gap in thousand cp, it passed) for each loser and team below it.

    Losers and the teams below are taken from the committee's own 25. A team that also lost is left out,
    and so is a pair with neither team in the final list, whose order nobody saw.
    """
    place = {team: k for k, team in enumerate(example.actual)}
    head = list(example.initial[:RANKED])
    out = []
    for i, loser in enumerate(head):
        if not example.losses.get(loser):
            continue
        for j in range(i + 1, min(i + reach, RANKED - 1) + 1):
            other = head[j]
            if example.losses.get(other) or (loser not in place and other not in place):
                continue
            passed = other in place and (loser not in place or place[other] < place[loser])
            gap = 0.0
            if resume:
                if loser not in example.resume or other not in example.resume:
                    raise TitleWeekError(f"{example.season}: a ranked team has no open points")
                gap = (example.resume[other] - example.resume[loser]) / 1000.0
            out.append((float(j - i), float(bool(example.wins.get(other))), gap, float(passed)))
    return out


def fit_passer(
    examples: Sequence[Example], *, resume: bool = True, won: bool = True, reach: int = 8
) -> Passer:
    """Logistic fit, by maximum likelihood from a fixed start, of who passed past title-week losers.

    `resume=False` leaves out the open-points gap; `won=False` also leaves out whether the team below
    won, which is the places-only comparison for the test written down before the 2026 title games.
    """
    if resume and not won:
        raise TitleWeekError("a passer with open points and without the win term is not one of the models")
    rows = np.array([row for e in _finals(examples) for row in _pairs(e, reach, resume)], dtype=np.float64)
    if rows.shape[0] < 20:
        raise TitleWeekError("too few title-week losers in these seasons to fit who passes them")
    columns = [0, 1, 2] if resume else [0, 1] if won else [0]
    x, y = rows[:, columns], rows[:, 3]

    def loss(b: npt.NDArray[np.float64]) -> float:
        z = b[0] + x @ b[1:]
        return float(np.sum(np.logaddexp(0.0, z) - y * z))

    found = minimize(loss, np.zeros(len(columns) + 1), method="BFGS")
    b = [float(v) for v in found.x]
    if not all(math.isfinite(v) for v in b):
        raise TitleWeekError("the fit of who passes a loser did not settle")
    return Passer(b[0], b[1], b[2] if won else 0.0, b[3] if resume else 0.0, reach)


def pair_score(example: Example, passer: Passer) -> dict[str, float | int]:
    """Summed log loss of `passer` on who passed this final list's title-week losers.

    The pairs are `_pairs`' own, the ones the passer was fitted on in earlier seasons, so every model is
    scored on the same pairs whatever it reads.
    """
    rows = np.array(_pairs(example, passer.reach, bool(passer.per_kcp)), dtype=np.float64).reshape(-1, 4)
    z = passer.const + passer.per_place * rows[:, 0] + passer.won * rows[:, 1] + passer.per_kcp * rows[:, 2]
    return {"pairs": int(rows.shape[0]), "log_loss_sum": float(np.sum(np.logaddexp(0.0, z) - rows[:, 3] * z))}


def falls(example: Example, passer: Passer) -> list[dict[str, object]]:
    """Each title-week loser of the committee's 25: where it started, where it ended, and the model's drop.

    `fell` is places down in the final list (negative if it rose), or None if it left the list.
    """
    predicted = drops(example.initial, example.losses, example.wins, example.resume, passer)
    place = {team: k + 1 for k, team in enumerate(example.actual)}
    out: list[dict[str, object]] = []
    for k, team in enumerate(example.initial[:RANKED]):
        if example.losses.get(team):
            final = place.get(team)
            out.append(
                {
                    "team_id": team,
                    "start": k + 1,
                    "final": final,
                    "fell": None if final is None else final - (k + 1),
                    "predicted": predicted[team],
                }
            )
    return out


def order2(example: Example, passer: Passer, lift: float) -> list[str]:
    """The starting order after results under c2: losers down by `drops`, winners up by `lift`."""
    down = drops(example.initial, example.losses, example.wins, example.resume, passer)
    keyed = sorted(
        (place + 1 + down.get(team, 0.0) - lift * example.wins.get(team, 0), place, team)
        for place, team in enumerate(example.initial)
    )
    return [team for _, _, team in keyed]


def make2(
    train_finals: Sequence[Example], groups: Mapping[int, frozenset[str]], *, resume: bool = True
) -> Model:
    """c2 fitted on `train_finals`: who passes a loser first, then the lift and temperature given that."""
    finals = _finals(train_finals)
    passer = fit_passer(finals, resume=resume)
    best: tuple[float, float, float] | None = None
    for lift in LIFTS:
        got = fit_temperature([(order2(e, passer, lift), e.actual) for e in finals])
        if best is None or got.log_likelihood > best[0] + 1e-9:
            best = (got.log_likelihood, lift, got.tau)
    assert best is not None
    return Model(
        NAME2 if resume else f"{NAME2}_no_resume",
        BASELINE.drop_regular,
        0.0,
        best[2],
        lift_title=best[1],
        group_keep=group_record(finals, groups).keep,
        passer=passer,
    )
