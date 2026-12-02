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

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from cfp.forecast.final_field import BASELINE, Model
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
