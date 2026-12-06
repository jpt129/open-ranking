"""The title-week challenger as an experiment beside an issued edition (FF-04, VT-10, VT-14). Report only.

An edition's field forecast records its games, their probabilities and both seeds. The simulated paths are
rebuilt from those, the baseline is run again and must give the edition's own published counts, and the
challenger is then run on the same paths and the same order draws. Nothing is written to the store, and an
edition is never changed.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from typing import Any, Final

import numpy as np

from cfp.forecast import title_week
from cfp.forecast.final_field import BASELINE, FieldError, Model, Passer, Result, Setup, run
from cfp.forecast.noise_params import Example
from cfp.forecast.pairings import conference_id
from cfp.forecast.rank_noise import published_probability
from cfp.forecast.simulator import Game, simulate
from cfp.rules.engine import load_rules
from cfp.scoring.replay import replay_final

INTERVAL_SEED: Final = 20261202
INTERVAL_DRAWS: Final = 20_000


class ExperimentRefused(ValueError):
    """The experiment cannot be run on this edition."""


def season_interval(
    mine: Mapping[str, float], base: Mapping[str, float], *, seed: int, draws: int = INTERVAL_DRAWS
) -> dict[str, Any]:
    """The change in a summed score, `mine` minus `base`, with a seeded bootstrap over seasons.

    Seasons are drawn with replacement, as many as there are, and each draw's differences are summed. The
    interval is the 2.5th to 97.5th percentile of those sums. With nine seasons it is a rough guide to
    whether the sign is settled, not a test.
    """
    if set(mine) != set(base) or not mine:
        raise ValueError("the two models must be scored on the same seasons")
    seasons = sorted(mine)
    differences = np.array([mine[s] - base[s] for s in seasons], dtype=np.float64)
    picks = np.random.default_rng(seed).integers(0, len(seasons), size=(draws, len(seasons)))
    low, high = np.percentile(differences[picks].sum(axis=1), [2.5, 97.5])
    return {
        "change": float(differences.sum()),
        "better_in": int((differences < 0).sum()),
        "seasons": len(seasons),
        "by_season": {s: float(d) for s, d in zip(seasons, differences, strict=True)},
        "interval95": [float(low), float(high)],
        "seed": seed,
        "draws": draws,
    }


def passer_test(example: Example, fitted: Mapping[str, Any], *, c1_drop: float | None) -> dict[str, Any]:
    """The test written down before the title games: the frozen passers on one season's final list."""
    passers = {name: Passer(**values) for name, values in fitted["passer_test"]["passers"].items()}
    scores = {name: title_week.pair_score(example, passer) for name, passer in passers.items()}
    lead = "c3" if "c3" in passers else "c2"  # the model under test; the others are its comparisons
    losers = []
    for row in title_week.falls(example, passers[lead]):
        row = row | {lead: row.pop("predicted"), "c1_fixed": c1_drop, "baseline_fixed": BASELINE.drop_title}
        if lead == "c3":  # the twin's own drop beside it, loser by loser
            twin = {
                r["team_id"]: r["predicted"] for r in title_week.falls(example, passers["no_open_points"])
            }
            row["no_open_points"] = twin[row["team_id"]]
        losers.append(row)
    return {
        "season": example.season,
        "issue": example.issue,
        "scores": scores,
        "differences": {
            f"{lead} minus {other}": float(scores[lead]["log_loss_sum"])
            - float(scores[other]["log_loss_sum"])
            for other in passers
            if other != lead
        },
        "losers": losers,
        "reading": fitted["passer_test"]["reading"],
    }


def past_groups(
    kinds: Mapping[tuple[int, str], str], leagues: Mapping[int, Mapping[str, str]]
) -> dict[int, frozenset[str]]:
    """By season, the teams of the conferences the hand-kept list marks non_power."""
    out: dict[int, frozenset[str]] = {}
    for season, members in leagues.items():
        small = {
            conference_id(name)
            for (year, name), kind in kinds.items()
            if year == season and kind == "non_power"
        }
        out[season] = frozenset(team for team, conference in members.items() if conference in small)
    return out


def proposal(
    finals: Sequence[Example],
    *,
    season: int,
    champions: Mapping[int, Mapping[str, str]],
    leagues: Mapping[int, Mapping[str, str]],
    groups: Mapping[int, frozenset[str]],
    paths: int,
    version: str = "c1",
) -> dict[str, Any]:
    """The model fitted on every season before `season`, and its held-out record against the baseline."""
    late = sorted(e.season for e in finals if e.season >= season)
    if late:
        raise ExperimentRefused(f"{late[0]} is not an earlier season than {season}")
    if version == "c2":
        return _proposal2(finals, season, champions, leagues, groups, paths)
    if version == "c3":
        return _proposal3(finals, season, champions, leagues, groups, paths)
    if version != "c1":
        raise ExperimentRefused(f"no title-week challenger is called {version}")
    found = title_week.fit(finals)
    record = title_week.group_record(finals, groups)
    model = title_week.make(finals, groups)

    def models(train: Sequence[Example], _: Sequence[Example]) -> list[Model]:
        return [
            BASELINE.with_tau(title_week.fit(train).baseline_tau),
            title_week.make(train, groups),
            *title_week.parts(train, groups),
        ]

    replay = replay_final(
        finals, [], champions=champions, conference_of=leagues, paths=paths, make=models, groups=groups
    )
    return {
        "model_version": title_week.NAME,
        "role": title_week.ROLE,
        "label": title_week.LABEL,
        "season": season,
        "trained_on": found.seasons,
        "issue": sorted({e.issue for e in finals}),
        "model": _model(model),
        "fit": {
            "drop_title": found.drop,
            "lift_title": found.lift,
            "tau": found.tau,
            "log_likelihood": found.log_likelihood,
            "baseline": {
                "drop_title": BASELINE.drop_title,
                "lift_title": 0.0,
                "tau": found.baseline_tau,
                "log_likelihood": found.baseline_log_likelihood,
            },
            "grid": {"drop_title": list(title_week.DROPS), "lift_title": list(title_week.LIFTS)},
        },
        "group": {
            "kept": record.kept,
            "won": record.won,
            "keep": record.keep,
            "rule": "(kept + 1) / (won + 2) over group leaders that won in title week",
        },
        "replay": replay,
        "replay_reading": (
            "replay.decisions is the promotion rule's arithmetic only. The model's form was chosen with "
            "the replayed seasons in view, so it is not a held-out test and nothing is promoted; the label "
            "governs. The *_only models are each change on its own. No past season's rules give the "
            "group a place by its highest-ranked team, so the group rule is not tested here."
        ),
    }


READING2 = (
    "replay.decisions is the promotion rule's arithmetic only. The model's form was chosen with the "
    "replayed seasons in view, so it is not a held-out test and nothing is promoted; the label governs. "
    "The _no_resume model is c2 without the open-points term; title_week_c1 is the first challenger on "
    "the same folds and draws. No past season's rules give the group a place by its highest-ranked team, "
    "so the group rule is not tested here."
)


PASSER_READING = (
    "Written before the title games. One season, about 25 to 30 pairs: nothing is promoted either way. "
    "A lower summed log loss for c2 than for places_only supports the win term; no_open_points scoring no "
    "worse than c2 is a third null for the open-points term; ranked losers in the top 12 falling one "
    "place or less on average, as in 2024 and 2025, supports an era term for 2027."
)


def _proposal2(
    finals: Sequence[Example],
    season: int,
    champions: Mapping[int, Mapping[str, str]],
    leagues: Mapping[int, Mapping[str, str]],
    groups: Mapping[int, frozenset[str]],
    paths: int,
) -> dict[str, Any]:
    model = title_week.make2(finals, groups)
    bare = title_week.make2(finals, groups, resume=False)
    record = title_week.group_record(finals, groups)

    def models(train: Sequence[Example], _: Sequence[Example]) -> list[Model]:
        return [
            BASELINE.with_tau(title_week.fit(train).baseline_tau),
            title_week.make2(train, groups),
            title_week.make2(train, groups, resume=False),
            title_week.make(train, groups),
        ]

    replay = replay_final(
        finals, [], champions=champions, conference_of=leagues, paths=paths, make=models, groups=groups
    )
    return {
        "model_version": title_week.NAME2,
        "role": title_week.ROLE,
        "label": title_week.LABEL2,
        "season": season,
        "trained_on": sorted(e.season for e in finals),
        "issue": sorted({e.issue for e in finals}),
        "model": _model(model),
        "without_open_points": _model(bare),
        "resume": "open points (centipoints) at the reveal of the last weekly list, before title week",
        "group": {
            "kept": record.kept,
            "won": record.won,
            "keep": record.keep,
            "rule": "(kept + 1) / (won + 2) over group leaders that won in title week",
        },
        "replay": replay,
        "replay_reading": READING2,
        "replay_intervals": {
            f"{a} minus {b}": season_interval(
                replay["models"][a]["by_season"], replay["models"][b]["by_season"], seed=INTERVAL_SEED
            )
            for a, b in (
                (title_week.NAME2, "baseline"),
                (title_week.NAME2, title_week.NAME),
                (title_week.NAME2, title_week.NAME2 + "_no_resume"),
                (title_week.NAME, "baseline"),
            )
        },
        "passer_test": {
            "passers": {
                "c2": dataclasses.asdict(model.passer) if model.passer else None,
                "no_open_points": dataclasses.asdict(bare.passer) if bare.passer else None,
                "places_only": dataclasses.asdict(title_week.fit_passer(finals, resume=False, won=False)),
            },
            "c1_drop": title_week.fit(finals).drop,
            "reading": PASSER_READING,
        },
    }


PASSER_READING3 = (
    "Written before the committee's final list. One season, about 25 to 30 pairs sharing 5 to 7 losers: "
    "nothing is promoted either way. c3 minus no_open_points below zero: the first twelve-team season in "
    "which the two terms help. At or above zero: three of three twelve-team seasons against; drop or "
    "era-gate both terms for 2027. Named case: a ranked loser by 1 point to a team above it falling 2 "
    "places or fewer is read for c3's form; 3 or more against."
)

READING3 = (
    "replay.decisions is the promotion rule's arithmetic only. The model's form was chosen with the "
    "replayed seasons in view, so it is not a held-out test and nothing is promoted; the label governs. "
    "The _margin_only and _to_higher_only models are each new term on its own; title_week_c2_no_resume is "
    "the same model without either, and title_week_c1 the first challenger, on the same folds and draws. "
    "No past season's rules give the group a place by its highest-ranked team, so the group rule is not "
    "tested here."
)


def _proposal3(
    finals: Sequence[Example],
    season: int,
    champions: Mapping[int, Mapping[str, str]],
    leagues: Mapping[int, Mapping[str, str]],
    groups: Mapping[int, frozenset[str]],
    paths: int,
) -> dict[str, Any]:
    model = title_week.make3(finals, groups)
    record = title_week.group_record(finals, groups)

    def models(train: Sequence[Example], _: Sequence[Example]) -> list[Model]:
        return [
            BASELINE.with_tau(title_week.fit(train).baseline_tau),
            title_week.make3(train, groups),
            title_week.make3(train, groups, higher=False),
            title_week.make3(train, groups, margin=False),
            title_week.make2(train, groups, resume=False),
            title_week.make(train, groups),
        ]

    replay = replay_final(
        finals, [], champions=champions, conference_of=leagues, paths=paths, make=models, groups=groups
    )
    name, by = title_week.NAME3, replay["models"]
    others = ("baseline", title_week.NAME, title_week.NAME2 + "_no_resume", name + "_margin_only")
    return {
        "model_version": name,
        "role": title_week.ROLE,
        "label": title_week.LABEL3,
        "season": season,
        "trained_on": sorted(e.season for e in finals),
        "issue": sorted({e.issue for e in finals}),
        "model": _model(model),
        "how": "each ranked loser's latest loss since the last weekly list: margin in points, and the winner",
        "group": {
            "kept": record.kept,
            "won": record.won,
            "keep": record.keep,
            "rule": "(kept + 1) / (won + 2) over group leaders that won in title week",
        },
        "replay": replay,
        "replay_reading": READING3,
        "passer_test": {
            "passers": {
                "c3": dataclasses.asdict(model.passer) if model.passer else None,
                "no_open_points": dataclasses.asdict(title_week.fit_passer(finals, resume=False)),
            },
            "c1_drop": title_week.fit(finals).drop,
            "reading": PASSER_READING3,
        },
        "replay_intervals": {
            f"{a} minus {b}": season_interval(by[a]["by_season"], by[b]["by_season"], seed=INTERVAL_SEED)
            for a, b in [
                *((name, other) for other in (*others, name + "_to_higher_only")),
                (title_week.NAME, "baseline"),
            ]
        },
    }


def _model(model: Model) -> dict[str, Any]:
    if model.passer is not None:
        return _plain(model) | {"passer": dataclasses.asdict(model.passer)}
    return _plain(model)


def _plain(model: Model) -> dict[str, Any]:
    return {
        "name": model.name,
        "drop_regular": model.drop_regular,
        "drop_title": model.drop_title,
        "lift_title": model.lift_title,
        "tau": model.tau,
        "group_keep": model.group_keep,
    }


def _counts(result: Result, team: str, paths: int) -> dict[str, Any]:
    out: dict[str, Any] = {
        "field_paths": result.field.get(team, 0),
        "p_field": published_probability(result.field.get(team, 0), paths),
        "route_paths": dict(sorted(result.routes.get(team, {}).items())),
    }
    cond = result.conditionals.get(team)
    if cond is not None:
        out |= {
            "game_id": cond.game_id,
            "win_paths": cond.win_paths,
            "lose_paths": cond.lose_paths,
            "field_if_win": cond.field_if_win,
            "field_if_lose": cond.field_if_lose,
        }
    return out


def compare(
    doc: Mapping[str, Any],
    sha256: str,
    conference_of: Mapping[str, str],
    title_wins: Mapping[str, int],
    model: Model,
    *,
    resume: Mapping[str, int] | None = None,
    label: str = title_week.LABEL,
    title_loss: Mapping[str, tuple[int, str]] | None = None,
) -> dict[str, Any]:
    """Baseline and challenger on the edition's own paths. Refuses unless the baseline is reproduced."""
    section = doc.get("final_field") or {}
    if section.get("kind") != "final" or section.get("model") != "baseline":
        raise ExperimentRefused(
            "the challenger is fitted on the final list seen from the last weekly list only"
        )
    forecast, season, n = section["forecast"], int(doc["season"]), int(section["paths"])
    rows = sorted(doc["forecasts"]["baseline2"]["rows"], key=lambda row: int(row["initial"]))
    initial = [str(row["team_id"]) for row in rows]
    names = {str(row["team_id"]): str(row["name"]) for row in rows}
    rules = load_rules(season)
    listed = [Game(g["game_id"], g["home_id"], g["away_id"], float(g["p_home"])) for g in forecast["games"]]
    group = frozenset(team for team in initial if conference_of.get(team) in rules.group)
    setup = Setup(
        season,
        initial,
        conference_of,
        {str(row["team_id"]): bool(row["cfp_eligible"]) for row in rows},
        {},
        {str(row["team_id"]): int(row["losses"]) for row in rows if row["losses"]},
        dict(forecast["champions_decided"]),
        {g["game_id"]: g["title_for"] for g in forecast["games"] if g.get("title_for")},
        frozenset(g["game_id"] for g in forecast["games"] if g["title_week"]),
        dict(title_wins),
        group,
        dict(resume or {}),
        dict(title_loss or {}),
    )
    seeds = {"games": int(forecast["seeds"]["games"]), "order": int(forecast["seeds"]["order"])}
    simulated = simulate(listed, n, a=float(section["dependence_a"]), seed=seeds["games"])
    upcoming = {t["team_id"]: t["next_game"]["game_id"] for t in forecast["teams"] if t.get("next_game")}
    try:
        base = run(
            setup,
            simulated,
            rules,
            BASELINE.with_tau(float(section["tau"])),
            seed=seeds["order"],
            next_game=upcoming,
        )
        mine = run(setup, simulated, rules, model, seed=seeds["order"], next_game=upcoming)
    except FieldError as error:
        raise ExperimentRefused(str(error)) from error
    published = {t["team_id"]: int(t["field_paths"]) for t in forecast["teams"]}
    wrong = sorted(t for t in initial if base.field.get(t, 0) != published.get(t, 0))
    if wrong:
        raise ExperimentRefused(
            f"the rebuilt baseline does not reproduce the edition: {names[wrong[0]]} has "
            f"{base.field.get(wrong[0], 0)} paths against {published.get(wrong[0], 0)} published"
        )
    shown = [t for t in initial if base.field.get(t) or mine.field.get(t) or t in mine.conditionals]
    return {
        "edition": {"edition_id": doc["edition_id"], "sha256": sha256},
        "cutoff_utc": doc["cutoff_utc"],
        "season": season,
        "model_version": model.name,
        "role": title_week.ROLE,
        "label": label,
        "model": _model(model),
        "baseline": _model(BASELINE.with_tau(float(section["tau"]))),
        "baseline_reproduced": True,
        "paths": n,
        "seeds": seeds,
        "group_draw": "numpy default_rng([order seed, 1]).random(paths) < group_keep",
        "group_teams": sorted(group),
        "title_wins": dict(sorted(title_wins.items())),
        "title_loss": {team: list(found) for team, found in sorted((title_loss or {}).items())},
        "teams": [
            {
                "team_id": team,
                "name": names[team],
                "initial": initial.index(team) + 1,
                "baseline": _counts(base, team, n),
                "challenger": _counts(mine, team, n),
            }
            for team in shown
        ],
    }
