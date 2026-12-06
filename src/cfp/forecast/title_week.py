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

from cfp.forecast.final_field import (
    BASELINE,
    MARGIN_CAP,
    MARGIN_UNIT,
    Model,
    Passer,
    how_term,
    passer_drops,
)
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
NAME3: Final = "title_week_c3"
LABEL3: Final = (  # the forecasting referee's sentence of 5 Dec 2026 on c3, word for word
    "challenger, not promoted: VT-14 cannot be said to be met. Built on the night of 5 Dec 2026, after "
    "eight of the ten 2026 title games were played and their results read from news, and before the "
    "committee's final list. Its two new terms (the margin of a title-week loss, and whether the winner "
    "stood above the loser) were picked that night from five tried on 2014-2025 and scored on the "
    "replayed seasons 2017-2025 themselves, with the 2026 forecasts, the 1 Dec list and the 2026 results "
    "in view, so no figure here is a held-out score. A bookmaker's price for one team was quoted in "
    "conversation earlier (no code reads a price; that it had no influence on the form cannot be "
    "tested). The rule's arithmetic passes on the 2017-2025 replay (field log loss 27.75 to 23.87, bubble "
    "Brier 0.1054 to 0.0857): better than the baseline in 6 of 9 seasons; seeded bootstrap over seasons, "
    "95% interval for the change -8.5 to -0.3, not corrected for the choice of terms; five team-seasons "
    "carry more than all of it. It is not shown better than the first challenger (24.37; interval -3.9 to "
    "+2.4; the same to 0.02 in 2024 and in 2025) or than the margin term alone (23.74; interval -6.3 to "
    "+6.6). The two terms improve the fit of who passes a loser on seasons left out (pair log loss 127.8 "
    "to 113.7 over 2017-2025), but the fit was worse with them in 2024 and in 2025, and fitted on those "
    "two seasons alone (ten losers) both terms change sign: pooling the four-team seasons with 2024-2025 "
    "is untested. For a game not yet played the margin is the past average; every replayed season has "
    "all its games played, so that path is not scored. The six-conference group rule is not tested by "
    "the replay. Refereed once, 5 Dec 2026; test not blind; an unpublished experiment on a branch; 2026 "
    "is one season, a pilot."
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
    how: Mapping[str, tuple[int, str]] | None = None,
) -> dict[str, float]:
    """Places each title-week loser moves down: the field run's own arithmetic, for one set of results.

    `how` gives each loser's (margin, winner) for a passer that reads them.
    """
    teams = list(initial)
    index = {team: k for k, team in enumerate(teams)}
    if passer.per_kcp:
        for k, team in enumerate(teams):
            if lost.get(team):
                missing = [t for t in teams[k : k + passer.reach + 1] if t not in resume]
                if missing:
                    raise TitleWeekError(f"{missing[0]} has no open points, and this model needs them")
    points = np.array([resume.get(team, 0) / 1000.0 for team in teams], dtype=np.float64)
    is_lost = np.array([[bool(lost.get(team)) for team in teams]], dtype=bool)
    is_won = np.array([[bool(won.get(team)) for team in teams]], dtype=bool)
    terms = None
    if passer.per_margin or passer.to_higher:
        terms = np.zeros((1, len(teams)), dtype=np.float64)
        for team in teams:
            if lost.get(team):
                if how is None or team not in how:
                    raise TitleWeekError(f"how {team} lost is not given, and this model needs it")
                margin, winner = how[team]
                terms[0, index[team]] = how_term(passer, margin, index.get(winner, len(teams)) < index[team])
    moved = passer_drops(passer, is_lost, is_won, points, terms)[0]
    return {team: float(moved[k]) for k, team in enumerate(teams) if lost.get(team)}


def _pairs(
    example: Example, reach: int, resume: bool, how: bool = False
) -> list[tuple[float, float, float, float, float, float]]:
    """One row for each title-week loser and team below it: (places below, it won, open-points gap in
    thousand cp, the loser's margin in units, the loser lost to a team above it, it passed).

    Losers and the teams below are taken from the committee's own 25. A team that also lost is left out,
    and so is a pair with neither team in the final list, whose order nobody saw.
    """
    place = {team: k for k, team in enumerate(example.actual)}
    start = {team: k for k, team in enumerate(example.initial)}
    head = list(example.initial[:RANKED])
    out = []
    for i, loser in enumerate(head):
        if not example.losses.get(loser):
            continue
        units = higher = 0.0
        if how:
            if loser not in example.title_loss:
                raise TitleWeekError(f"{example.season}: how {loser} lost is not in the example")
            margin, winner = example.title_loss[loser]
            units = min(margin, MARGIN_CAP) / MARGIN_UNIT
            higher = float(start.get(winner, len(start)) < i)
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
            won = float(bool(example.wins.get(other)))
            out.append((float(j - i), won, gap, units, higher, float(passed)))
    return out


def fit_passer(
    examples: Sequence[Example],
    *,
    resume: bool = True,
    won: bool = True,
    how: bool = False,
    margin: bool | None = None,
    higher: bool | None = None,
    reach: int = 8,
) -> Passer:
    """Logistic fit, by maximum likelihood from a fixed start, of who passed past title-week losers.

    `resume=False` leaves out the open-points gap; `won=False` also leaves out whether the team below
    won, which is the places-only comparison for the test written down before the 2026 title games.
    `how=True` adds how the loser lost: its margin and whether the winner stood above it; `margin` and
    `higher` switch those two on their own.
    """
    if resume and not won:
        raise TitleWeekError("a passer with open points and without the win term is not one of the models")
    margin = how if margin is None else margin
    higher = how if higher is None else higher
    finals = _finals(examples)
    reads_how = margin or higher
    rows = np.array([row for e in finals for row in _pairs(e, reach, resume, reads_how)], dtype=np.float64)
    if rows.shape[0] < 20:
        raise TitleWeekError("too few title-week losers in these seasons to fit who passes them")
    columns = [0] + ([1] if won else []) + ([2] if resume else []) + ([3] if margin else [])
    columns += [4] if higher else []
    x, y = rows[:, columns], rows[:, 5]

    def loss(b: npt.NDArray[np.float64]) -> float:
        z = b[0] + x @ b[1:]
        return float(np.sum(np.logaddexp(0.0, z) - y * z))

    found = minimize(loss, np.zeros(len(columns) + 1), method="BFGS")
    if not all(math.isfinite(float(v)) for v in found.x):
        raise TitleWeekError("the fit of who passes a loser did not settle")
    b = dict(zip(columns, (float(v) for v in found.x[1:]), strict=True))
    unknown = 0.0
    if margin:  # the average margin of the ranked losers these seasons, for a game not yet played
        unknown = float(
            np.mean(
                [
                    min(e.title_loss[team][0], MARGIN_CAP) / MARGIN_UNIT
                    for e in finals
                    for team in e.initial[:RANKED]
                    if e.losses.get(team)
                ]
            )
        )
    return Passer(
        float(found.x[0]),
        b[0],
        b.get(1, 0.0),
        b.get(2, 0.0),
        reach,
        per_margin=b.get(3, 0.0),
        to_higher=b.get(4, 0.0),
        margin_unknown=unknown,
    )


def pair_score(example: Example, passer: Passer) -> dict[str, float | int]:
    """Summed log loss of `passer` on who passed this final list's title-week losers.

    The pairs are `_pairs`' own, the ones the passer was fitted on in earlier seasons, so every model is
    scored on the same pairs whatever it reads.
    """
    reads_how = bool(passer.per_margin or passer.to_higher)
    found = _pairs(example, passer.reach, bool(passer.per_kcp), reads_how)
    rows = np.array(found, dtype=np.float64).reshape(-1, 6)
    z = passer.const + passer.per_place * rows[:, 0] + passer.won * rows[:, 1] + passer.per_kcp * rows[:, 2]
    z = z + passer.per_margin * rows[:, 3] + passer.to_higher * rows[:, 4]
    return {"pairs": int(rows.shape[0]), "log_loss_sum": float(np.sum(np.logaddexp(0.0, z) - rows[:, 5] * z))}


def falls(example: Example, passer: Passer) -> list[dict[str, object]]:
    """Each title-week loser of the committee's 25: where it started, where it ended, and the model's drop.

    `fell` is places down in the final list (negative if it rose), or None if it left the list.
    """
    predicted = drops(
        example.initial, example.losses, example.wins, example.resume, passer, example.title_loss
    )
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
    down = drops(example.initial, example.losses, example.wins, example.resume, passer, example.title_loss)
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


# --- c3: c2 without open points, plus how the loser lost -------------------------------------------------


def make3(
    train_finals: Sequence[Example],
    groups: Mapping[int, frozenset[str]],
    *,
    margin: bool = True,
    higher: bool = True,
) -> Model:
    """c3 fitted on `train_finals`: places apart, whether the team below won, the loser's margin and
    whether it lost to a team above it; then the lift and temperature given that. No open points."""
    finals = _finals(train_finals)
    passer = fit_passer(finals, resume=False, margin=margin, higher=higher)
    best: tuple[float, float, float] | None = None
    for lift in LIFTS:
        got = fit_temperature([(order2(e, passer, lift), e.actual) for e in finals])
        if best is None or got.log_likelihood > best[0] + 1e-9:
            best = (got.log_likelihood, lift, got.tau)
    assert best is not None
    name = NAME3 if margin and higher else f"{NAME3}_margin_only" if margin else f"{NAME3}_to_higher_only"
    return Model(
        name,
        BASELINE.drop_regular,
        0.0,
        best[2],
        lift_title=best[1],
        group_keep=group_record(finals, groups).keep,
        passer=passer,
    )
