"""Title-week challenger (FF-04, VT-10, VT-14): a fitted drop for a title-week loss, a lift for a win, and
the six-conference group's order held unless a result changes it. A labelled candidate beside the baseline."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from cfp.forecast import title_week
from cfp.forecast.baselines import losses_since, wins_since
from cfp.forecast.final_field import BASELINE, FieldError, Model, Passer, Setup, run
from cfp.forecast.noise_params import Example
from cfp.forecast.simulator import Game, simulate
from cfp.rules.engine import Entry, load_rules

N = 1500
TEAMS = [f"R{k:02d}" for k in range(1, 41)]
POWER = {"sec": ("R01", "R06"), "big-ten": ("R02", "R09"), "big-12": ("R03", "R14"), "acc": ("R05", "R16")}
GROUP = {"sun-belt": ("R20", "R24"), "mid-american": ("R21", "R26")}
GROUP_TEAMS = frozenset({"R20", "R21", "R23", "R24", "R26"})


def league() -> dict[str, str]:
    out = {team: "sec" for team in TEAMS}
    out["R04"] = "fbs-independents"
    out["R23"] = "mountain-west"
    for conference, pair in (POWER | GROUP).items():
        for team in pair:
            out[team] = conference
    return out


def games() -> list[Game]:
    return [Game(f"title-{c}", home, away, 0.6) for c, (home, away) in (POWER | GROUP).items()]


def setup(**over: object) -> Setup:
    base: dict[str, object] = {
        "season": 2026,
        "initial": TEAMS,
        "conference_of": league(),
        "eligible": {},
        "regular_losses": {},
        "title_losses": {},
        "champions": {},
        "title_games": {f"title-{c}": c for c in (POWER | GROUP)},
        "title_week": frozenset(f"title-{c}" for c in (POWER | GROUP)),
    }
    return Setup(**(base | over))  # type: ignore[arg-type]


def orders(model: Model, paths: object, **over: object) -> list[list[str]]:
    """Every path's full order, read from the bracket handed to `check`."""
    seen: list[list[str]] = []

    def keep(entries: object) -> None:
        rows: list[Entry] = list(entries)  # type: ignore[call-overload]
        ranked = sorted((e for e in rows if e.rank is not None), key=lambda e: e.rank or 0)
        seen.append([e.team_id for e in ranked])

    run(setup(**over), paths, load_rules(2026), model, seed=11, check=keep)  # type: ignore[arg-type]
    return seen


def frame(rows: list[tuple[str, str, str, int, int, str]]) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "game_id": [r[0] for r in rows],
            "home_id": [r[1] for r in rows],
            "away_id": [r[2] for r in rows],
            "home_pts": [r[3] for r in rows],
            "away_pts": [r[4] for r in rows],
            "status": ["final"] * len(rows),
            "week": [15] * len(rows),
            "start_utc": [datetime.fromisoformat(r[5]).replace(tzinfo=UTC) for r in rows],
        }
    )


def test_wins_are_counted_over_the_same_games_as_losses() -> None:
    played = frame(
        [
            ("g1", "A", "B", 30, 20, "2026-12-05T20:00:00"),
            ("g2", "C", "A", 10, 17, "2026-12-06T01:00:00"),
            ("g3", "A", "D", 7, 3, "2026-11-28T20:00:00"),  # final before the list was revealed: not counted
            ("g4", "X", "Y", 7, 3, "2026-12-05T20:00:00"),  # neither team is in the field
        ]
    )
    since = datetime(2026, 12, 2, 0, 0, tzinfo=UTC)
    assert wins_since(played, ["A", "B", "C", "D"], since=since) == {"A": 2}
    assert losses_since(played, ["A", "B", "C", "D"], since=since) == {"B": 1, "C": 1}


def test_a_model_with_no_lift_and_no_group_rule_is_the_baseline_draw_for_draw() -> None:
    paths = simulate(games(), N, a=0.0, seed=4)
    base = BASELINE.with_tau(1.3)
    same = Model("same", 5.0, 5.0, 1.3, lift_title=0.0, group_keep=0.0)
    assert orders(base, paths) == orders(same, paths, group_teams=GROUP_TEAMS, title_wins={"R20": 1})


def test_a_title_week_winner_moves_up_and_a_loser_moves_down_by_the_fitted_amounts() -> None:
    paths = simulate(games(), N, a=0.0, seed=4)
    still = Model("still", 5.0, 3.0, 1e-3, lift_title=2.0)  # almost no noise: the order is the adjusted order
    column = paths.game_ids.index("title-big-12")
    for order, home_won in zip(orders(still, paths), paths.home_won[:, column], strict=True):
        winner, loser = ("R03", "R14") if home_won else ("R14", "R03")
        place = {team: k for k, team in enumerate(order[:25], start=1)}
        if winner == "R14":
            assert place["R14"] < place["R13"]  # 14 - 2 = 12, ahead of the idle team that started 13th
            assert place["R03"] > place["R04"]  # 3 + 3 = 6 at best, behind the idle team that started 4th
        else:
            assert place[winner] <= 3
            assert place[loser] > place["R15"]
    # a result already on the books moves a team the same way
    booked = orders(still, paths, title_wins={"R19": 1}, title_losses={"R08": 1})
    for order in booked[:50]:
        assert order.index("R19") < order.index("R18")
        assert order.index("R08") > order.index("R10")


def test_the_group_order_is_held_on_every_path_at_one_and_other_teams_do_not_move() -> None:
    paths = simulate(games(), N, a=0.0, seed=4)
    loose = Model("loose", 5.0, 5.0, 2.5)
    held = Model("held", 5.0, 5.0, 2.5, group_keep=1.0)
    free = orders(loose, paths, group_teams=GROUP_TEAMS)
    kept = orders(held, paths, group_teams=GROUP_TEAMS)
    swaps = 0
    for path, (a, b) in enumerate(zip(free, kept, strict=True)):
        if len(a) != len(b):  # a ranked-plus-extra list always covers the same teams
            raise AssertionError("the two runs ranked different teams")
        assert [t if t not in GROUP_TEAMS else "-" for t in a] == [
            t if t not in GROUP_TEAMS else "-" for t in b
        ]
        lost = set()
        for conference, (home, away) in GROUP.items():
            won = paths.home_won[path, paths.game_ids.index(f"title-{conference}")]
            lost.add(away if won else home)
        want = sorted(
            GROUP_TEAMS, key=lambda t: (TEAMS.index(t) + 1 + (5 if t in lost else 0), TEAMS.index(t))
        )
        got = [t for t in b if t in GROUP_TEAMS]
        assert got == [t for t in want if t in got]
        swaps += [t for t in a if t in GROUP_TEAMS] != got
    assert swaps > N // 10  # without the rule the noise reorders the group often
    # in between: held on a share of the paths, from the same recorded seed each time
    part = Model("part", 5.0, 5.0, 2.5, group_keep=0.6)
    mixed = orders(part, paths, group_teams=GROUP_TEAMS)
    assert mixed == orders(part, paths, group_teams=GROUP_TEAMS)
    share = sum(m == k for m, k in zip(mixed, kept, strict=True)) / N
    assert 0.6 < share < 1.0
    with pytest.raises(ValueError, match="between 0 and 1"):
        orders(Model("bad", 5.0, 5.0, 2.5, group_keep=1.5), paths, group_teams=GROUP_TEAMS)


def example(season: int, actual: list[str], losses: dict[str, int], wins: dict[str, int]) -> Example:
    return Example(season, 6, "tminus60", "final", TEAMS, TEAMS, actual, TEAMS, losses, 6, wins)


def test_the_fit_recovers_a_drop_and_a_lift_planted_in_past_final_lists() -> None:
    rng = np.random.default_rng(7)
    past = []
    for season in range(2014, 2026):
        picked = rng.permutation(24)
        lost = {TEAMS[int(k)]: 1 for k in picked[:4]}
        won = {TEAMS[int(k)]: 1 for k in picked[4:8]}
        key = [
            k + 1 + 3.5 * lost.get(t, 0) - 1.5 * won.get(t, 0) + rng.normal(0, 0.2)
            for k, t in enumerate(TEAMS)
        ]
        actual = [TEAMS[int(k)] for k in np.argsort(key, kind="stable")[:25]]
        past.append(example(season, actual, lost, won))
    fit = title_week.fit(past)  # half places, so no planted position ties with an idle team's
    assert (fit.drop, fit.lift) == (3.5, 1.5)
    assert fit.log_likelihood > fit.baseline_log_likelihood
    assert fit.seasons == list(range(2014, 2026))
    assert fit.tau < fit.baseline_tau
    with pytest.raises(title_week.TitleWeekError, match="final"):
        title_week.fit([Example(2014, 2, "tminus60", "weekly", TEAMS, TEAMS, TEAMS[:25], TEAMS, {}, 6)])


def test_the_group_record_counts_leaders_that_won_and_whether_they_kept_the_lead() -> None:
    groups = {
        2020: frozenset({"R10", "R20", "R23"}),
        2021: frozenset({"R10", "R20"}),
        2022: frozenset({"R26", "R27"}),
    }
    kept = example(2020, TEAMS[:25], {}, {"R10": 1})  # leader won and is still the first of its group
    passed = example(2021, [*TEAMS[:9], "R20", *TEAMS[10:19], "R10", *TEAMS[20:25]], {}, {"R10": 1})
    lost = example(2021, TEAMS[:25], {"R10": 1}, {})  # a leader that lost is not part of the count
    unseen = example(2022, TEAMS[:25], {}, {"R26": 1})  # neither group team is in the list: nothing observed
    record = title_week.group_record([kept, dataclass_replace(passed, season=2021)], groups)
    assert (record.kept, record.won, record.keep) == (1, 2, 2 / 4)  # (kept + 1) / (won + 2)
    assert title_week.group_record([lost, unseen], groups).won == 0
    assert title_week.group_record([], groups).keep == 0.5


def dataclass_replace(e: Example, **over: object) -> Example:
    import dataclasses

    return dataclasses.replace(e, **over)  # type: ignore[arg-type]


def test_the_model_is_made_from_earlier_seasons_only_and_carries_its_label() -> None:
    past = [example(season, TEAMS[:25], {}, {}) for season in range(2014, 2020)]
    made = title_week.make(past, {s: GROUP_TEAMS for s in range(2014, 2020)})
    assert made.name == title_week.NAME
    assert made.drop_regular == BASELINE.drop_regular
    assert 0.0 < made.group_keep < 1.0
    assert made.tau > 0
    assert "not promoted" in title_week.LABEL
    assert "test not blind" in title_week.LABEL


def test_the_replay_scores_it_beside_the_baseline_on_earlier_seasons_only() -> None:
    """Six Selection Days in a field of four: No. 1 loses its title game and finishes third; No. 5 wins and
    finishes fourth. The baseline drops the loser to sixth and leaves the winner fifth."""
    from cfp.scoring.replay import replay_final

    teams = [f"T{k:02d}" for k in range(1, 51)]
    past = []
    for season in range(2014, 2020):
        actual = [teams[1], teams[2], teams[0], teams[4], teams[3], *teams[5:25]]
        j = 8 + season % 10
        actual[j], actual[j + 1] = actual[j + 1], actual[j]
        past.append(
            Example(
                season, 6, "tminus60", "final", teams, teams, actual, teams, {teams[0]: 1}, 6, {teams[4]: 1}
            )
        )
    leagues = {season: dict.fromkeys(teams, "sec") for season in range(2014, 2020)}
    groups = {season: frozenset(teams[20:24]) for season in range(2014, 2020)}
    seen: list[list[int]] = []

    def models(finals: list[Example], weekly: list[Example]) -> list[Model]:  # type: ignore[override]
        seen.append(sorted(e.season for e in finals))
        return [BASELINE.with_tau(title_week.fit(finals).baseline_tau), title_week.make(finals, groups)]

    report = replay_final(
        past, [], champions={}, conference_of=leagues, paths=2000, make=models, groups=groups
    )  # type: ignore[arg-type]
    assert seen == [[2014, 2015, 2016], [2014, 2015, 2016, 2017], [2014, 2015, 2016, 2017, 2018]]
    fold = report["seasons"]["2019"]["models"][title_week.NAME]
    assert (fold["drop_title"], fold["lift_title"]) == (
        2.5,
        1.5,
    )  # the smallest change that fits: 3.5 and 3.5
    assert 0 < fold["group_keep"] < 1
    assert "lift_title" not in report["seasons"]["2019"]["models"]["baseline"]
    base, mine = report["models"]["baseline"], report["models"][title_week.NAME]
    assert base["n"] == mine["n"]
    assert mine["log_loss_sum"] < base["log_loss_sum"]
    assert report["decisions"][title_week.NAME]["seasons"] == 3


def edition_doc(result: object, paths: object, **over: object) -> dict[str, object]:
    """A forecast edition's field section, as an issue writes it, from a baseline run on the test league."""
    from cfp.forecast.final_field import Result
    from cfp.forecast.simulator import Paths

    assert isinstance(result, Result)
    assert isinstance(paths, Paths)
    rows = [
        {"team_id": t, "name": t, "initial": k, "losses": 0, "cfp_eligible": True}
        for k, t in enumerate(TEAMS, 1)
    ]
    shown = []
    for team in TEAMS:
        cond = result.conditionals.get(team)
        if not result.field.get(team) and cond is None:
            continue
        row: dict[str, object] = {"team_id": team, "name": team, "field_paths": result.field.get(team, 0)}
        if cond is not None:
            row["next_game"] = {
                "game_id": cond.game_id,
                "win_paths": cond.win_paths,
                "lose_paths": cond.lose_paths,
                "field_if_win": cond.field_if_win,
                "field_if_lose": cond.field_if_lose,
            }
        shown.append(row)
    listed = [
        {
            "game_id": g.game_id,
            "home_id": g.home_id,
            "away_id": g.away_id,
            "p_home": g.p_home,
            "title_for": g.game_id.removeprefix("title-"),
            "title_week": True,
        }
        for g in games()
    ]
    doc: dict[str, object] = {
        "edition_id": "scw-2026-r06-sun0200-e1",
        "season": 2026,
        "cutoff_utc": "2026-12-06T07:00:00+00:00",
        "forecasts": {
            "baseline2": {
                "rows": rows,
                "anchor": {
                    "kind": "cfp_release",
                    "release_id": "cfp-2026-05",
                    "since_utc": "2026-12-02T00:00:00+00:00",
                },
            }
        },
        "final_field": {
            "kind": "final",
            "tau": 1.3,
            "paths": N,
            "dependence_a": 0.0,
            "model": "baseline",
            "forecast": {
                "games": listed,
                "teams": shown,
                "champions_decided": {},
                "seeds": {"games": paths.seed, "order": result.order_seed},
            },
        },
    }
    return doc | over


def test_an_edition_s_paths_are_rebuilt_and_the_challenger_runs_on_the_same_draws() -> None:
    from cfp.release import title_week as runner

    paths = simulate(games(), N, a=0.0, seed=4)
    base = run(setup(), paths, load_rules(2026), BASELINE.with_tau(1.3), seed=11)
    doc = edition_doc(base, paths)
    model = Model(title_week.NAME, 5.0, 3.5, 1.2, lift_title=2.0, group_keep=0.9)
    got = runner.compare(doc, "abc123", league(), {}, model)
    assert got["edition"] == {"edition_id": "scw-2026-r06-sun0200-e1", "sha256": "abc123"}
    assert got["baseline_reproduced"] is True
    assert got["label"] == title_week.LABEL
    assert got["seeds"] == {"games": 4, "order": 11}
    assert got["paths"] == N
    again = run(setup(group_teams=GROUP_TEAMS), paths, load_rules(2026), model, seed=11)
    by_team = {row["team_id"]: row for row in got["teams"]}
    for team in ("R01", "R09", "R14", "R20", "R24"):
        row = by_team[team]
        assert row["baseline"]["field_paths"] == base.field.get(team, 0)
        assert row["challenger"]["field_paths"] == again.field.get(team, 0)
    cond = by_team["R14"]["challenger"]
    assert cond["field_if_win"] == again.conditionals["R14"].field_if_win
    assert sum(row["challenger"]["field_paths"] for row in got["teams"]) == 12 * N
    assert got["model"]["group_keep"] == 0.9
    assert sorted(got["group_teams"]) == sorted(GROUP_TEAMS)
    # an edition whose published counts the rebuilt paths do not give is refused, not explained away
    doc["final_field"]["forecast"]["teams"][0]["field_paths"] += 1  # type: ignore[index]
    with pytest.raises(runner.ExperimentRefused, match="does not reproduce"):
        runner.compare(doc, "abc123", league(), {}, model)
    early = edition_doc(base, paths)
    early["final_field"]["kind"] = "final_two_back"  # type: ignore[index]
    with pytest.raises(runner.ExperimentRefused, match="final list"):
        runner.compare(early, "abc123", league(), {}, model)


def test_past_groups_are_the_non_power_conferences_of_each_season() -> None:
    from cfp.release import title_week as runner

    kinds = {
        (2023, "Pac-12"): "power",
        (2023, "Sun Belt"): "non_power",
        (2025, "Pac-12"): "non_power",
        (2025, "Sun Belt"): "non_power",
        (2025, "SEC"): "power",
    }
    leagues = {2023: {"a": "pac-12", "b": "sun-belt"}, 2025: {"a": "pac-12", "b": "sun-belt", "c": "sec"}}
    assert runner.past_groups(kinds, leagues) == {2023: frozenset({"b"}), 2025: frozenset({"a", "b"})}


def test_the_command_fits_once_writes_only_under_out_and_needs_the_fit_to_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from cfp import cli

    teams = [f"T{k:02d}" for k in range(1, 51)]
    past = [
        Example(s, 6, issue, "final", teams, teams, teams[:25], teams, {teams[0]: 1}, 6, {teams[4]: 1})
        for s in range(2014, 2020)
        for issue in ("sun0200", "tminus60")
    ]
    leagues = {season: dict.fromkeys(teams, "sec") for season in range(2014, 2020)}
    monkeypatch.setattr("cfp.release.history.past_examples", lambda *a, **k: (past, ["a note"]))
    monkeypatch.setattr("cfp.release.history.past_champions", lambda *a, **k: ({}, leagues, []))
    monkeypatch.setattr("cfp.open_ranking.frozen.load_frozen", lambda *a, **k: None)
    out = tmp_path / "experiments"
    head = ["--lake", str(tmp_path / "lake"), "--data", "data", "forecast", "title-week", "--season", "2020"]
    assert cli.main([*head, "--out", str(tmp_path / "lake" / "x"), "--fit"]) == 1  # never inside the store
    assert cli.main([*head, "--out", str(out)]) == 1  # --fit or --edition
    assert cli.main([*head, "--out", str(out), "--edition", "scw-2020-r06-sun0200-e1"]) == 1  # no fit yet
    assert not out.exists()
    assert cli.main([*head, "--out", str(out), "--fit", "--paths", "300"]) == 0
    file = out / "title_week_2020.c1.json"
    written = json.loads(file.read_bytes())
    assert (out / "title_week_2020.c1.sha256").read_text().split()[0] == hashlib.sha256(
        file.read_bytes()
    ).hexdigest()
    assert written["label"] == title_week.LABEL
    assert written["trained_on"] == list(range(2014, 2020))
    assert written["issue"] == ["tminus60"]
    assert written["problems"] == ["a note"]
    assert written["replay"]["held_out"] == [2017, 2018, 2019]
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == [
        "title_week_2020.c1.json",
        "title_week_2020.c1.sha256",
    ]
    assert cli.main([*head, "--out", str(out), "--fit"]) == 1  # written once
    assert "written once" in capsys.readouterr().err
    assert cli.main([*head, "--out", str(out), "--edition", "scw-2020-r06-sun0200-e1"]) == 1
    assert "no edition" in capsys.readouterr().err
    file.write_text(file.read_text().replace("candidate", "headline"))
    assert cli.main([*head, "--out", str(out), "--edition", "scw-2020-r06-sun0200-e1"]) == 1
    assert "recorded hash" in capsys.readouterr().err


# --- c2: a loser's drop is the teams below it that pass it ------------------------------------------------

PASSER = Passer(const=1.7, per_place=-0.7, won=2.0, per_kcp=0.04)
RESUME = {team: 30_000 - 900 * k for k, team in enumerate(TEAMS)}


def test_a_loser_s_drop_is_the_sum_of_the_chances_that_each_team_below_passes_it() -> None:
    lost = {"R09": 1, "R11": 1}
    won = {"R10": 1}
    drops = title_week.drops(TEAMS, lost, won, RESUME, PASSER)
    assert set(drops) == {"R09", "R11"}
    by_hand = 0.0
    for gap, team in enumerate(TEAMS[9:17], start=1):  # the eight teams below the ninth
        if team in lost:
            continue  # a team that also lost passes nobody
        z = 1.7 - 0.7 * gap + 2.0 * (team in won) + 0.04 * (RESUME[team] - RESUME["R09"]) / 1000
        by_hand += 1 / (1 + math.exp(-z))
    assert drops["R09"] == pytest.approx(by_hand)
    assert 0.9 < drops["R09"] < 3.0  # about the places such a loser fell, nowhere near five
    # a winner directly below makes the fall longer; a better resume below does too; no points, no term
    assert title_week.drops(TEAMS, {"R09": 1}, {}, RESUME, PASSER)["R09"] < drops["R09"] + 1
    strong = RESUME | {"R10": 40_000}
    assert title_week.drops(TEAMS, lost, won, strong, PASSER)["R09"] > drops["R09"]
    plain = dataclasses.replace(PASSER, per_kcp=0.0)
    assert title_week.drops(TEAMS, lost, won, {}, plain)["R09"] == pytest.approx(
        title_week.drops(TEAMS, lost, won, strong, plain)["R09"]
    )
    with pytest.raises(title_week.TitleWeekError, match="open points"):
        title_week.drops(TEAMS, lost, won, {}, PASSER)


def test_the_field_run_drops_a_loser_by_the_same_amount_on_every_path_it_loses() -> None:
    paths = simulate(games(), N, a=0.0, seed=4)
    model = Model("passer", 5.0, 0.0, 1e-3, passer=PASSER)  # almost no noise: the order is the adjusted order
    seen = orders(model, paths, resume=RESUME)
    for path, order in enumerate(seen[:300]):
        lost, won = {}, {}
        for game in games():
            home_won = paths.home_won[path, paths.game_ids.index(game.game_id)]
            won[game.home_id if home_won else game.away_id] = 1
            lost[game.away_id if home_won else game.home_id] = 1
        drops = title_week.drops(TEAMS, lost, won, RESUME, PASSER)
        want = sorted(TEAMS, key=lambda t: (TEAMS.index(t) + 1 + drops.get(t, 0.0), TEAMS.index(t)))
        assert order == want[:25]
    with pytest.raises(FieldError, match="open points"):
        orders(model, paths)  # no resume given


def planted(resume: bool) -> list[Example]:
    rng = np.random.default_rng(3)
    past = []
    truth = Passer(1.5, -0.8, 1.8, 0.05 if resume else 0.0)
    for season in range(2014, 2026):
        picked = rng.permutation(22)
        lost = {TEAMS[int(k)]: 1 for k in picked[:5]}
        won = {TEAMS[int(k)]: 1 for k in picked[5:10]}
        points = {team: int(30_000 - 900 * k + rng.normal(0, 4000)) for k, team in enumerate(TEAMS)}
        key = {team: float(k + 1) for k, team in enumerate(TEAMS)}
        for k, team in enumerate(TEAMS[:25]):
            if team not in lost:
                continue
            for gap in range(1, 9):
                other = TEAMS[k + gap]
                if other in lost:
                    continue
                z = truth.const + truth.per_place * gap + truth.won * (other in won)
                z += truth.per_kcp * (points[other] - points[team]) / 1000
                key[team] += float(rng.random() < 1 / (1 + math.exp(-z)))
            key[team] += 0.5
        actual = sorted(TEAMS, key=lambda t: (key[t], TEAMS.index(t)))[:25]
        past.append(
            Example(season, 6, "tminus60", "final", TEAMS, TEAMS, actual, TEAMS, lost, 6, won, points)
        )
    return past


def test_the_passer_fit_finds_that_near_teams_and_winners_pass_a_loser() -> None:
    fitted = title_week.fit_passer(planted(resume=True))
    # a list can only place the loser after some number of teams, so the planted sizes are not recovered
    # exactly; the directions are: nearer teams and winners pass more often, and so do better resumes
    assert fitted.per_place < -0.3
    assert fitted.won > 0.3
    assert fitted.per_kcp > 0
    assert fitted == title_week.fit_passer(planted(resume=True))  # no random start
    bare = title_week.fit_passer(planted(resume=True), resume=False)
    assert bare.per_kcp == 0.0
    assert bare.per_place < -0.3
    stripped = [dataclasses.replace(e, resume={}) for e in planted(resume=True)]
    with pytest.raises(title_week.TitleWeekError, match="open points"):
        title_week.fit_passer(stripped)
    assert title_week.fit_passer(stripped, resume=False) == bare


def test_c2_is_made_from_earlier_seasons_and_replayed_beside_the_baseline() -> None:
    from cfp.scoring.replay import replay_final

    past = planted(resume=True)
    groups = {e.season: GROUP_TEAMS for e in past}
    made = title_week.make2(past, groups)
    assert made.name == title_week.NAME2
    assert made.passer is not None
    assert made.drop_title == 0.0
    assert made.drop_regular == BASELINE.drop_regular
    assert 0 < made.group_keep < 1
    bare = title_week.make2(past, groups, resume=False)
    assert bare.name == title_week.NAME2 + "_no_resume"
    assert bare.passer is not None
    assert bare.passer.per_kcp == 0.0
    assert "not promoted" in title_week.LABEL2
    assert "test not blind" in title_week.LABEL2

    def models(finals: list[Example], weekly: list[Example]) -> list[Model]:
        return [BASELINE.with_tau(title_week.fit(finals).baseline_tau), title_week.make2(finals, groups)]

    past = past[:8]  # 2014-2021: the four-team rules need no champions
    leagues = {e.season: dict.fromkeys(TEAMS, "sec") for e in past}
    report = replay_final(  # type: ignore[arg-type]
        past, [], champions={}, conference_of=leagues, paths=1000, make=models, groups=groups
    )
    fold = report["seasons"]["2021"]["models"][title_week.NAME2]
    assert fold["passer"]["reach"] == 8
    assert fold["drop_title"] == 0.0
    assert report["models"][title_week.NAME2]["n"] == report["models"]["baseline"]["n"]


def test_the_command_fits_c2_from_examples_that_carry_open_points(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from cfp import cli

    past = [e for e in planted(resume=True) if e.season < 2022]
    leagues = {e.season: dict.fromkeys(TEAMS, "sec") for e in past}
    monkeypatch.setattr("cfp.release.history.past_examples", lambda *a, **k: (past, []))
    monkeypatch.setattr("cfp.release.history.past_champions", lambda *a, **k: ({}, leagues, []))
    monkeypatch.setattr("cfp.open_ranking.frozen.load_frozen", lambda *a, **k: None)
    out = tmp_path / "experiments"
    head = ["--lake", str(tmp_path / "lake"), "--data", "data", "forecast", "title-week", "--season", "2022"]
    assert cli.main([*head, "--out", str(out), "--fit", "--version", "c2", "--paths", "300"]) == 0
    written = json.loads((out / "title_week_2022.c2.json").read_bytes())
    assert written["model_version"] == title_week.NAME2
    assert written["label"] == title_week.LABEL2
    assert written["model"]["passer"]["per_place"] < 0
    assert written["model"]["drop_title"] == 0.0
    assert written["without_open_points"]["passer"]["per_kcp"] == 0.0
    assert set(written["replay"]["models"]) == {
        "baseline",
        title_week.NAME2,
        title_week.NAME2 + "_no_resume",
        title_week.NAME,
    }
    assert not (out / "title_week_2022.c1.json").exists()  # each version has its own file
    assert cli.main([*head, "--out", str(out), "--fit", "--version", "c2"]) == 1
    assert "written once" in capsys.readouterr().err


# --- after the referee's read of c2 (2 Dec 2026): a replay interval, and a test written down first ---


def test_the_interval_over_seasons_is_seeded_and_counts_the_seasons_that_improved() -> None:
    from cfp.release.title_week import season_interval

    base = {str(s): 3.0 for s in range(2017, 2026)}
    mine = {str(s): 3.0 + (0.5 if s < 2022 else -1.0) for s in range(2017, 2026)}
    got = season_interval(mine, base, seed=7)
    assert got["change"] == pytest.approx(5 * 0.5 - 4 * 1.0)
    assert (got["better_in"], got["seasons"]) == (4, 9)
    low, high = got["interval95"]
    assert low < got["change"] < high
    assert low < 0 < high  # four seasons one way and five the other: the sign is not settled
    assert got == season_interval(mine, base, seed=7)
    assert got["seed"] == 7
    assert got["draws"] == 20_000
    uneven = {s: v + 0.137 * k * k for k, (s, v) in enumerate(mine.items())}  # sums that do not tie
    assert (
        season_interval(uneven, base, seed=8)["interval95"]
        != season_interval(uneven, base, seed=7)["interval95"]
    )
    always = season_interval({s: v - 1.0 for s, v in base.items()}, base, seed=7)
    assert always["interval95"] == [pytest.approx(-9.0), pytest.approx(-9.0)]
    assert always["better_in"] == 9
    with pytest.raises(ValueError, match="same seasons"):
        season_interval({"2017": 1.0}, base, seed=7)


def test_a_places_only_passer_is_fitted_for_the_comparison() -> None:
    plain = title_week.fit_passer(planted(resume=True), resume=False, won=False)
    assert plain.won == 0.0
    assert plain.per_kcp == 0.0
    assert plain.per_place < -0.3
    assert plain != title_week.fit_passer(planted(resume=True), resume=False)


def test_pairs_are_scored_by_log_loss_and_each_loser_s_fall_is_set_beside_the_models() -> None:
    past = planted(resume=True)
    example = past[-1]
    sure = Passer(0.0, 0.0, 0.0, 0.0)  # one half for every pair
    got = title_week.pair_score(example, sure)
    assert got["pairs"] > 0
    assert got["log_loss_sum"] == pytest.approx(got["pairs"] * math.log(2))
    fitted = title_week.fit_passer(past[:-1])
    assert title_week.pair_score(example, fitted)["pairs"] == got["pairs"]  # the same pairs for every model
    assert title_week.pair_score(example, fitted)["log_loss_sum"] < got["log_loss_sum"]
    rows = title_week.falls(example, fitted)
    losers = [t for t in example.initial[:25] if example.losses.get(t)]
    assert [r["team_id"] for r in rows] == losers
    drops = title_week.drops(example.initial, example.losses, example.wins, example.resume, fitted)
    for row in rows:
        start = list(example.initial).index(row["team_id"]) + 1
        assert row["start"] == start
        assert row["predicted"] == pytest.approx(drops[row["team_id"]])
        if row["team_id"] in example.actual:
            assert row["fell"] == list(example.actual).index(row["team_id"]) + 1 - start
        else:
            assert row["fell"] is None
            assert row["final"] is None


def test_the_c2_fit_file_carries_intervals_and_frozen_passers_and_the_test_needs_a_final_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from cfp import cli

    everything = planted(resume=True)
    leagues = {e.season: dict.fromkeys(TEAMS, "sec") for e in everything}
    seen: list[list[int]] = []

    def examples(lake: object, data: object, seasons: list[int], *a: object, **k: object) -> object:
        seen.append(list(seasons))
        return [e for e in everything if e.season in seasons], []

    monkeypatch.setattr("cfp.release.history.past_examples", examples)
    monkeypatch.setattr("cfp.release.history.past_champions", lambda *a, **k: ({}, leagues, []))
    monkeypatch.setattr("cfp.open_ranking.frozen.load_frozen", lambda *a, **k: None)
    out = tmp_path / "experiments"
    head = ["--lake", str(tmp_path / "lake"), "--data", "data", "forecast", "title-week", "--season", "2022"]
    tail = ["--out", str(out), "--version", "c2"]
    assert cli.main([*head, *tail, "--score-pairs"]) == 1  # no fit yet
    assert cli.main([*head, *tail, "--fit", "--paths", "300"]) == 0
    written = json.loads((out / "title_week_2022.c2.json").read_bytes())
    assert set(written["replay_intervals"]) == {
        "title_week_c2 minus baseline",
        "title_week_c2 minus title_week_c1",
        "title_week_c2 minus title_week_c2_no_resume",
        "title_week_c1 minus baseline",
    }
    one = written["replay_intervals"]["title_week_c2 minus baseline"]
    by = written["replay"]["models"]
    assert one["change"] == pytest.approx(
        by["title_week_c2"]["log_loss_sum"] - by["baseline"]["log_loss_sum"]
    )
    assert one["seed"] == 20261202
    frozen = written["passer_test"]["passers"]
    assert set(frozen) == {"c2", "no_open_points", "places_only"}
    assert frozen["c2"] == written["model"]["passer"]
    assert frozen["places_only"]["won"] == 0.0
    assert frozen["places_only"]["per_kcp"] == 0.0
    capsys.readouterr()
    assert cli.main([*head, *tail, "--score-pairs"]) == 0
    assert seen[-1] == [2022]
    scored = json.loads((out / "passer_test_2022.c2.json").read_bytes())
    assert scored["fit_sha256"] == (out / "title_week_2022.c2.sha256").read_text().split()[0]
    final = next(e for e in everything if e.season == 2022)
    for name, passer in frozen.items():
        want = title_week.pair_score(final, Passer(**passer))
        assert scored["scores"][name] == want
    assert scored["differences"]["c2 minus no_open_points"] == pytest.approx(
        scored["scores"]["c2"]["log_loss_sum"] - scored["scores"]["no_open_points"]["log_loss_sum"]
    )
    assert scored["differences"]["c2 minus places_only"] == pytest.approx(
        scored["scores"]["c2"]["log_loss_sum"] - scored["scores"]["places_only"]["log_loss_sum"]
    )
    assert {r["team_id"] for r in scored["losers"]} == {t for t in TEAMS[:25] if final.losses.get(t)}
    assert all({"c2", "c1_fixed", "baseline_fixed", "fell"} <= set(r) for r in scored["losers"])
    assert cli.main([*head, *tail, "--score-pairs"]) == 1  # written once
    assert "written once" in capsys.readouterr().err
    # before the committee's final list exists there is nothing to score, and nothing is written
    monkeypatch.setattr("cfp.release.history.past_examples", lambda *a, **k: ([], ["2023: no final list"]))
    head[-1] = "2023"
    later = (json.dumps(written | {"season": 2023}, indent=1, sort_keys=True) + "\n").encode()
    (out / "title_week_2023.c2.json").write_bytes(later)
    (out / "title_week_2023.c2.sha256").write_text(hashlib.sha256(later).hexdigest() + "\n")
    assert cli.main([*head, *tail, "--score-pairs"]) == 1
    assert "nothing to score" in capsys.readouterr().err
    assert not (out / "passer_test_2023.c2.json").exists()


# --- c3 (5 Dec 2026): how a title-week loser lost: the margin, and whether to a team ranked above it ---

HOW = Passer(1.7, -0.7, 2.0, 0.0, per_margin=0.5, to_higher=-1.5, margin_unknown=2.0)


def test_title_week_losses_are_read_with_their_margin_and_winner() -> None:
    from cfp.forecast.baselines import title_losses_since

    played = frame(
        [
            ("g1", "A", "B", 34, 33, "2026-12-05T20:00:00"),
            ("g2", "C", "D", 10, 27, "2026-12-06T01:00:00"),
            ("g3", "A", "D", 7, 3, "2026-11-28T20:00:00"),  # before the list: not counted
            ("g4", "X", "C", 20, 3, "2026-12-05T20:00:00"),  # C lost twice: the later loss is the one kept
        ]
    )
    since = datetime(2026, 12, 2, 0, 0, tzinfo=UTC)
    assert title_losses_since(played, ["A", "B", "C", "D"], since=since) == {"B": (1, "A"), "C": (17, "D")}


def test_a_close_loss_to_a_team_ranked_above_costs_fewer_places_than_a_rout_by_one_below() -> None:
    plain = dataclasses.replace(HOW, per_margin=0.0, to_higher=0.0)
    lost = {"R09": 1}
    base = title_week.drops(TEAMS, lost, {}, {}, plain)["R09"]
    close_up = title_week.drops(TEAMS, lost, {}, {}, HOW, how={"R09": (1, "R02")})["R09"]
    rout_down = title_week.drops(TEAMS, lost, {}, {}, HOW, how={"R09": (35, "R14")})["R09"]
    assert close_up < base < rout_down
    by_hand = sum(1 / (1 + math.exp(-(1.7 - 0.7 * gap + 0.5 * (1 / 7) - 1.5))) for gap in range(1, 9))
    assert close_up == pytest.approx(by_hand)
    capped = title_week.drops(TEAMS, lost, {}, {}, HOW, how={"R09": (60, "R14")})["R09"]
    assert capped == pytest.approx(
        title_week.drops(TEAMS, lost, {}, {}, HOW, how={"R09": (28, "R14")})["R09"]
    )
    with pytest.raises(title_week.TitleWeekError, match="how R09 lost"):
        title_week.drops(TEAMS, lost, {}, {}, HOW)  # the model needs the game, and none is given
    assert title_week.drops(TEAMS, lost, {}, {}, plain) == {
        "R09": base
    }  # a model without the terms needs none


def test_on_a_simulated_path_the_winner_is_known_and_the_margin_is_the_average_one() -> None:
    paths = simulate(games(), N, a=0.0, seed=4)
    model = Model("how", 5.0, 0.0, 1e-3, passer=HOW)
    seen = orders(model, paths)
    pairing = {g.home_id: g.away_id for g in games()} | {g.away_id: g.home_id for g in games()}
    for path, order in enumerate(seen[:300]):
        lost, won, how = {}, {}, {}
        for game in games():
            home_won = paths.home_won[path, paths.game_ids.index(game.game_id)]
            winner, loser = (game.home_id, game.away_id) if home_won else (game.away_id, game.home_id)
            won[winner], lost[loser] = 1, 1
            how[loser] = (14, pairing[loser])  # margin_unknown 2.0 is fourteen points
        drops = title_week.drops(TEAMS, lost, won, {}, HOW, how=how)
        want = sorted(TEAMS, key=lambda t: (TEAMS.index(t) + 1 + drops.get(t, 0.0), TEAMS.index(t)))
        assert order == want[:25]
    # a real title-week loss on the books uses its own margin and winner
    real = orders(
        model,
        simulate([], 50, a=0.0, seed=4),
        title_losses={"R09": 1},
        title_loss={"R09": (1, "R02")},
        champions={c: pair[0] for c, pair in (POWER | GROUP).items()},
        title_games={},
        title_week=frozenset(),
    )
    drop = title_week.drops(TEAMS, {"R09": 1}, {}, {}, HOW, how={"R09": (1, "R02")})["R09"]
    want = sorted(TEAMS, key=lambda t: (TEAMS.index(t) + 1 + (drop if t == "R09" else 0.0), TEAMS.index(t)))
    assert real[0] == want[:25]
    with pytest.raises(FieldError, match="how R09 lost"):
        orders(
            model,
            simulate([], 50, a=0.0, seed=4),
            title_losses={"R09": 1},
            champions={c: pair[0] for c, pair in (POWER | GROUP).items()},
            title_games={},
            title_week=frozenset(),
        )


def planted_how() -> list[Example]:
    rng = np.random.default_rng(5)
    past = []
    truth = Passer(1.5, -0.8, 1.8, 0.0, per_margin=0.5, to_higher=-1.5)
    for season in range(2014, 2026):
        picked = rng.permutation(22)
        lost = {TEAMS[int(k)]: 1 for k in picked[:5]}
        won = {TEAMS[int(k)]: 1 for k in picked[5:10]}
        how = {}
        key = {team: float(k + 1) for k, team in enumerate(TEAMS)}
        for k, team in enumerate(TEAMS[:25]):
            if team not in lost:
                continue
            margin = int(rng.integers(1, 36))
            winner = TEAMS[int(rng.integers(0, 40))]
            while winner == team or winner in lost:
                winner = TEAMS[int(rng.integers(0, 40))]
            how[team] = (margin, winner)
            for gap in range(1, 9):
                other = TEAMS[k + gap]
                if other in lost:
                    continue
                z = truth.const + truth.per_place * gap + truth.won * (other in won)
                z += truth.per_margin * min(margin, 28) / 7 + truth.to_higher * (TEAMS.index(winner) < k)
                key[team] += float(rng.random() < 1 / (1 + math.exp(-z)))
            key[team] += 0.5
        actual = sorted(TEAMS, key=lambda t: (key[t], TEAMS.index(t)))[:25]
        past.append(
            Example(season, 6, "tminus60", "final", TEAMS, TEAMS, actual, TEAMS, lost, 6, won, {}, how)
        )
    return past


def test_the_c3_fit_finds_the_planted_directions_and_is_replayed_on_earlier_seasons_only() -> None:
    from cfp.scoring.replay import replay_final

    past = planted_how()
    fitted = title_week.fit_passer(past, resume=False, how=True)
    assert fitted.per_margin > 0.1
    assert fitted.to_higher < -0.5
    assert fitted.per_kcp == 0.0
    mean = np.mean([min(m, 28) / 7 for e in past for t, (m, _) in e.title_loss.items() if t in TEAMS[:25]])
    assert fitted.margin_unknown == pytest.approx(mean)
    stripped = [dataclasses.replace(e, title_loss={}) for e in past]
    with pytest.raises(title_week.TitleWeekError, match="how"):
        title_week.fit_passer(stripped, resume=False, how=True)
    groups = {e.season: GROUP_TEAMS for e in past}
    made = title_week.make3(past, groups)
    assert made.name == title_week.NAME3
    assert made.passer is not None
    assert made.passer.to_higher < 0
    assert made.drop_title == 0.0
    assert "not promoted" in title_week.LABEL3
    assert "test not blind" in title_week.LABEL3
    seen: list[list[int]] = []

    def models(finals: list[Example], weekly: list[Example]) -> list[Model]:
        seen.append(sorted(e.season for e in finals))
        return [BASELINE.with_tau(title_week.fit(finals).baseline_tau), title_week.make3(finals, groups)]

    past = past[:8]
    leagues = {e.season: dict.fromkeys(TEAMS, "sec") for e in past}
    report = replay_final(  # type: ignore[arg-type]
        past, [], champions={}, conference_of=leagues, paths=1000, make=models, groups=groups
    )
    assert all(max(train) < held for train, held in zip(seen, report["held_out"], strict=True))
    fold = report["seasons"]["2021"]["models"][title_week.NAME3]
    assert fold["passer"]["to_higher"] < 0
    assert report["models"][title_week.NAME3]["n"] == report["models"]["baseline"]["n"]


def test_the_command_fits_c3_with_its_intervals_and_refuses_examples_without_the_games(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from cfp import cli

    past = [e for e in planted_how() if e.season < 2022]
    leagues = {e.season: dict.fromkeys(TEAMS, "sec") for e in past}
    monkeypatch.setattr("cfp.release.history.past_examples", lambda *a, **k: (past, []))
    monkeypatch.setattr("cfp.release.history.past_champions", lambda *a, **k: ({}, leagues, []))
    monkeypatch.setattr("cfp.open_ranking.frozen.load_frozen", lambda *a, **k: None)
    out = tmp_path / "experiments"
    head = ["--lake", str(tmp_path / "lake"), "--data", "data", "forecast", "title-week", "--season", "2022"]
    assert cli.main([*head, "--out", str(out), "--fit", "--version", "c3", "--paths", "300"]) == 0
    written = json.loads((out / "title_week_2022.c3.json").read_bytes())
    assert written["model_version"] == title_week.NAME3
    assert written["label"] == title_week.LABEL3
    assert written["model"]["passer"]["to_higher"] < 0
    assert set(written["replay"]["models"]) == {
        "baseline",
        title_week.NAME3,
        title_week.NAME3 + "_margin_only",
        title_week.NAME3 + "_to_higher_only",
        title_week.NAME2 + "_no_resume",
        title_week.NAME,
    }
    assert f"{title_week.NAME3} minus baseline" in written["replay_intervals"]
    assert f"{title_week.NAME3} minus {title_week.NAME}" in written["replay_intervals"]
    frozen = written["passer_test"]["passers"]
    assert set(frozen) == {"c3", "no_open_points"}
    assert frozen["c3"] == written["model"]["passer"]
    assert frozen["no_open_points"]["per_margin"] == 0.0
    assert frozen["no_open_points"]["to_higher"] == 0.0
    final = next(e for e in planted_how() if e.season == 2022)
    monkeypatch.setattr("cfp.release.history.past_examples", lambda *a, **k: ([final], []))
    tail = ["--out", str(out), "--version", "c3", "--score-pairs"]
    assert cli.main([*head, *tail]) == 0
    scored = json.loads((out / "passer_test_2022.c3.json").read_bytes())
    assert scored["scores"]["c3"] == title_week.pair_score(final, Passer(**frozen["c3"]))
    assert scored["scores"]["c3"]["pairs"] == scored["scores"]["no_open_points"]["pairs"]
    assert set(scored["differences"]) == {"c3 minus no_open_points"}
    assert all(
        {"c3", "no_open_points", "c1_fixed", "baseline_fixed", "fell"} <= set(r) for r in scored["losers"]
    )
    monkeypatch.setattr("cfp.release.history.past_examples", lambda *a, **k: (past, []))
    bare = [dataclasses.replace(e, title_loss={}) for e in past]
    monkeypatch.setattr("cfp.release.history.past_examples", lambda *a, **k: (bare, []))
    assert cli.main([*head, "--out", str(tmp_path / "other"), "--fit", "--version", "c3"]) == 1
    assert "how" in capsys.readouterr().err
