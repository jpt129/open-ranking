"""Command-line entry point. Subcommands are added by later build prompts."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Callable, Sequence
from datetime import date, datetime
from pathlib import Path

from cfp import __version__

FIRST_SEASON = 2014


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cfp", description="Open Ranking command line.")
    parser.add_argument("--version", action="version", version=f"cfp {__version__}")
    parser.add_argument("--lake", default="lake", help="data lake directory (default: lake)")
    parser.add_argument("--data", default="data", help="hand-verified data directory (default: data)")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    ingest = commands.add_parser("ingest", help="fetch, verify and store source data")
    kinds = ingest.add_subparsers(dest="kind", metavar="<source>", required=True)
    releases = kinds.add_parser("releases", help="CFP committee releases for one or more seasons")
    releases.add_argument("--season", type=int, nargs="+", required=True)
    cfbd = kinds.add_parser("cfbd", help="CFBD games, polls and lines for one or more seasons")
    cfbd.add_argument("--season", type=int, nargs="+", required=True)
    cfbd.add_argument("--what", nargs="+", choices=("games", "rankings", "reference", "lines"), required=True)
    cfbd.add_argument("--stage", required=True, help="name for the call counter, e.g. season-2026")

    kinds.add_parser("odds", help="current game lines from The Odds API (3 credits a pull)")
    others = kinds.add_parser("ap-others", help="AP votes for teams outside the top 25, from ESPN")
    others.add_argument("--season", type=int, required=True)
    others.add_argument("--weeks", type=int, nargs="+", default=[], help="ESPN week numbers")
    others.add_argument("--current", action="store_true", help="also read ESPN's current poll")

    identity = commands.add_parser("identity", help="team identity and conference membership")
    identity.add_subparsers(dest="kind", metavar="<action>", required=True).add_parser(
        "build", help="rebuild teams, aliases and membership from archived payloads"
    )

    markets = commands.add_parser("markets", help="read-only market capture (evaluation only)")
    market_kinds = markets.add_subparsers(dest="kind", metavar="<action>", required=True)
    snap = market_kinds.add_parser("snapshot", help="capture listings, best quotes and order books now")
    snap.add_argument("--no-depth", action="store_true", help="skip the per-contract order books")
    hist = market_kinds.add_parser("history", help="hourly venue history for the depth-flagged events")
    hist.add_argument("--hours", type=int, default=48)
    contest = market_kinds.add_parser(
        "contest", help="the preregistered market contest report (needs the announced bracket)"
    )
    contest.add_argument("--season", type=int, required=True)
    contest.add_argument("--out", required=True, help="folder for the report, outside the store")
    contest.add_argument("--prereg", default="docs/PREREGISTRATION_2026.md")
    contest.add_argument("--token", default="docs/proofs/PREREGISTRATION_2026.tsr")
    contest.add_argument("--clarifications", default="docs/PREREGISTRATION_2026_CLARIFICATIONS.md")
    contest.add_argument(
        "--clarifications-token", default="docs/proofs/PREREGISTRATION_2026_CLARIFICATIONS.tsr"
    )
    contest.add_argument(
        "--as-of",
        help="use only releases, quotes, listings and editions the store held by this UTC time (default: "
        "now); the bracket must have been public by then",
    )
    cover = market_kinds.add_parser(
        "coverage", help="contracts that qualify and that fail each filter at a cutoff (counts only)"
    )
    cover.add_argument("--cutoff", required=True, help="ISO time with a UTC offset")
    cover.add_argument("--prereg", default="docs/PREREGISTRATION_2026.md", help="the hashed preregistration")
    settle = market_kinds.add_parser(
        "settlement", help="archive Kalshi's settled contest contracts (read-only; run on John's word)"
    )
    settle.add_argument(
        "--john-said-run", action="store_true", help="required: this call reaches a venue and waits on John"
    )

    snapshot = commands.add_parser("snapshot", help="the games the Open Ranking scores at a cutoff")
    snapshot_build = snapshot.add_subparsers(dest="kind", metavar="<action>", required=True).add_parser(
        "build", help="build and summarise a snapshot (writes nothing)"
    )
    snapshot_build.add_argument("--season", type=int, required=True)
    snapshot_build.add_argument(
        "--cutoff", required=True, help="ISO time with offset, e.g. 2026-11-29T02:00-05:00"
    )
    snapshot_build.add_argument("--mode", choices=["live", "replay"], default="replay")

    forecast = commands.add_parser("forecast", help="Open Ranking Models: forecast issues")
    forecast_kinds = forecast.add_subparsers(dest="kind", metavar="<action>", required=True)
    fit_maps = forecast_kinds.add_parser(
        "fit-calibration", help="fit and verify the calibrated column's maps on earlier seasons"
    )
    fit_maps.add_argument("--season", type=int, required=True)
    fit_maps.add_argument("--first-season", type=int, default=2014)
    fit_maps.add_argument("--frozen", default="frozen")
    fit_maps.add_argument("--report", action="store_true", help="print the tables and write nothing")
    fit_maps.add_argument(
        "--correct", metavar="REASON", help="write a numbered correction beside the earlier fit"
    )
    fit_noise = forecast_kinds.add_parser("fit-noise", help="fit rank-noise temperatures on earlier seasons")
    fit_noise.add_argument("--season", type=int, required=True)
    fit_noise.add_argument("--first-season", type=int, default=2014)
    fit_noise.add_argument("--frozen", default="frozen")
    fit_noise.add_argument("--report", action="store_true", help="print the fit and write nothing")
    fit_noise.add_argument(
        "--correct", metavar="REASON", help="write a numbered correction beside the earlier fit"
    )
    adopt = forecast_kinds.add_parser(
        "adopt-weekly-model",
        help="write the season's named weekly model once, from proposal files (turns the setting on)",
    )
    adopt.add_argument("--season", type=int, required=True)
    adopt.add_argument("--frozen", default="frozen")
    adopt.add_argument("--name", required=True, help="the model's public name; not a baseline's")
    adopt.add_argument("--label", required=True, help="the referee's label, word for word")
    adopt.add_argument("--version", required=True, help="the model version, as it will be announced")
    adopt.add_argument("--penalty", required=True, help="proposal file: the penalty per cutoff")
    adopt.add_argument("--rank-noise", required=True, help="proposal file: the refitted temperatures")
    adopt.add_argument("--calibration", help="proposal file: the maps; without it P(top 25) is raw")
    tw = forecast_kinds.add_parser(
        "title-week",
        help="the title-week challenger: fit it once on earlier seasons, or run it beside an issued edition "
        "(an experiment; writes only under --out)",
    )
    tw.add_argument("--season", type=int, required=True)
    tw.add_argument("--first-season", type=int, default=2014)
    tw.add_argument("--frozen", default="frozen", help="frozen-parameters directory (for open points)")
    tw.add_argument("--paths", type=int, default=10_000)
    tw.add_argument("--out", required=True, help="the experiment's folder, outside the store")
    tw.add_argument("--fit", action="store_true", help="fit on the seasons before --season and write once")
    tw.add_argument("--edition", help="a forecast edition to run the fitted challenger beside")
    tw.add_argument("--version", choices=("c1", "c2", "c3"), default="c1", help="which title-week challenger")
    tw.add_argument(
        "--score-pairs",
        action="store_true",
        help="after the committee's final list: score the fit file's frozen passers on who passed the "
        "season's title-week losers, written once",
    )
    draw = forecast_kinds.add_parser("draw", help="write the season's tiebreak draw to the data directory")
    draw.add_argument("--season", type=int, required=True)
    check = forecast_kinds.add_parser(
        "pairings", help="check data/title_games.csv and title_scenarios.csv as an issue would read them"
    )
    check.add_argument("--season", type=int, required=True)
    check.add_argument("--cutoff", help="the issue's cutoff, UTC (default: now)")
    due = forecast_kinds.add_parser("due", help="print the issue due now, its reveal date and cutoff, if any")
    due.add_argument("--season", type=int, required=True)
    due.add_argument("--now", help="frozen clock, for tests")
    issue = forecast_kinds.add_parser("issue", help="build, write and prove one forecast issue")
    issue.add_argument("--season", type=int, required=True)
    issue.add_argument("--issue", choices=["sun0200", "tminus60"], required=True)
    issue.add_argument("--reveal", required=True, help="date of the committee show, YYYY-MM-DD")
    issue.add_argument("--mode", choices=["live", "replay"], default="live")
    issue.add_argument("--revision", type=int, default=1, help="a correction is a new edition: 2, 3, ...")
    issue.add_argument("--no-proof", action="store_true", help="skip the timestamp token and the signed tag")
    issue.add_argument("--push", action="store_true", help="push the signed tag to origin")
    issue.add_argument(
        "--now", help="dry run at a frozen time: separate edition ID, never scored; needs --no-proof"
    )
    issue.add_argument("--frozen", default="frozen", help="frozen-parameters directory (for open points)")
    issue.add_argument(
        "--allow-unresolved",
        action="store_true",
        help="issue even if games that should be final are still scheduled, and list them in the edition",
    )

    ranking = commands.add_parser("open-ranking", help="Open Ranking editions")
    ranking_kinds = ranking.add_subparsers(dest="kind", metavar="<action>", required=True)
    build = ranking_kinds.add_parser("build", help="build one edition and write it once")
    build.add_argument("--season", type=int, required=True)
    build.add_argument("--cutoff", required=True, help="ISO time with a UTC offset; nothing later is read")
    build.add_argument("--mode", choices=("live", "replay"), default="live")
    build.add_argument("--revision", type=int, default=1)
    build.add_argument("--previous", help="edition to measure revisions against; 'none' for no comparison")
    build.add_argument(
        "--corrected-as-of",
        help="for --revision 2+: re-read the superseded edition's games as public at this later time",
    )
    build.add_argument("--frozen", default="frozen", help="frozen-parameters directory")
    sens = ranking_kinds.add_parser(
        "sensitivity", help="re-weighted refits of a written edition (VT-08); writes one file, once"
    )
    sens.add_argument("--edition", required=True, help="edition id")
    sens.add_argument("--revision", type=int, default=1, help="a correction is a new file: 2, 3, ...")
    sens.add_argument("--workers", type=int, help="processes to use; changes the time taken, nothing else")
    sens.add_argument(
        "--time-limit",
        type=float,
        default=600,
        help="seconds; past it nothing is written and the edition is published without the section",
    )
    sens.add_argument("--frozen", default="frozen", help="frozen-parameters directory")

    calibrate = commands.add_parser(
        "calibrate", help="Open Ranking link scale and penalties (game results only)"
    )
    calibrate_kinds = calibrate.add_subparsers(dest="kind", metavar="<action>", required=True)
    for name, text in (
        ("report", "search the grid on earlier seasons and print the result (writes nothing)"),
        ("freeze", "search, then write the season's frozen parameters once"),
    ):
        action = calibrate_kinds.add_parser(name, help=text)
        action.add_argument("--season", type=int, required=True, help="the season the parameters are for")
        action.add_argument("--first-training-season", type=int, default=2015)
        action.add_argument("--frozen", default="frozen", help="frozen-parameters directory")

    score = commands.add_parser("score", help="score every edition issued for one committee release")
    score.add_argument("--release", required=True, help="release id, such as cfp-2026-05")
    score.add_argument("--mode", choices=["live", "replay"], default="live")
    score.add_argument("--revision", type=int, default=1, help="a correction is a new scorecard: 2, 3, ...")
    replay = commands.add_parser(
        "score-replay", help="held-out scores on earlier seasons and the promotion rule (report only)"
    )
    replay.add_argument("--season", type=int, required=True, help="score the seasons before this one")
    replay.add_argument("--first-season", type=int, default=FIRST_SEASON)
    replay.add_argument("--frozen", default="frozen", help="frozen-parameters directory (for open points)")
    replay.add_argument("--paths", type=int, default=10_000)
    replay.add_argument(
        "--drop", type=float, action="append", default=[], help="a candidate regular-week drop per loss"
    )
    replay.add_argument("--out", help="write the full record (seeds, fits, as-of time) to this JSON file")
    gate = commands.add_parser("gate", help="run every release check on a written Open Ranking edition")
    gate.add_argument("edition", help="edition id")
    gate.add_argument("--frozen", default="frozen", help="frozen-parameters directory")
    publish = commands.add_parser("publish", help="gate an Open Ranking edition, then write its public page")
    publish.add_argument("--edition", required=True, help="edition id")
    publish.add_argument("--frozen", default="frozen", help="frozen-parameters directory")
    publish.add_argument("--site", default="site", help="folder the public files are written under")
    gap = commands.add_parser("gap", help="the Committee Gap report for one committee release")
    gap.add_argument("--release", required=True, help="release id, such as cfp-2026-05")
    gap.add_argument("--mode", choices=["live", "replay"], default="live")
    gap.add_argument("--revision", type=int, default=1, help="a correction is a new report: 2, 3, ...")
    commands.add_parser("budget", help="show API calls used this month")
    return parser


def _ingest_releases(args: argparse.Namespace) -> int:
    from cfp.common.env import load_env
    from cfp.common.timeutil import utc_now
    from cfp.ingest.cfbd import Cfbd
    from cfp.ingest.errors import SourceError
    from cfp.ingest.run import LIVE_SEASON, ingest_releases
    from cfp.store.lake import Lake

    load_env()
    lake = Lake(args.lake)
    failed: list[int] = []
    for season in args.season:
        cfbd = None
        if season < LIVE_SEASON:
            cfbd = Cfbd.from_env(lake, utc_now())
            cfbd.sync_budget()
        try:
            result = ingest_releases(lake, season, Path(args.data), cfbd)
        except SourceError as error:  # one season's failure is reported and does not stop the others
            failed.append(season)
            print(f"{season}: FAILED, nothing written: {error}")
            continue
        print(f"{season}: new={result.new} corrected={result.corrected} unchanged={result.unchanged}")
    if failed:
        print(f"failed seasons: {failed}")
        return 1
    return 0


def _ingest_cfbd(args: argparse.Namespace) -> int:
    from cfp.common.env import load_env
    from cfp.common.timeutil import utc_now
    from cfp.ingest.cfbd import SOURCE, Cfbd
    from cfp.ingest.run import CALLS, ingest_cfbd_season
    from cfp.store.lake import Lake

    load_env()
    lake = Lake(args.lake)
    cfbd = Cfbd.from_env(lake, utc_now())
    budget = cfbd.fetcher.budget
    cfbd.sync_budget()  # the source's own count is the floor for ours
    estimate = len(args.season) * sum(CALLS[item] for item in args.what)
    print(
        f"stage {args.stage}: estimate {estimate} calls; used so far {budget.used(SOURCE)}; "
        f"allowance {cfbd.fetcher.allowance}"
    )
    with cfbd.fetcher.stage(args.stage, estimate=estimate):
        for season in args.season:
            report = ingest_cfbd_season(lake, cfbd, season, args.what)
            for result in report.results:
                print(f"  {season} {result.table}: new={result.new} corrected={result.corrected}")
            for note in report.notes:
                print(f"  NOTE {note}")
    print(f"checkpoint: stage used {budget.stage_used(SOURCE, args.stage)}; month used {budget.used(SOURCE)}")
    return 0


def _ingest_odds(args: argparse.Namespace) -> int:
    import polars as pl

    from cfp.common.env import load_env
    from cfp.ingest.cfp_releases import load_aliases
    from cfp.ingest.odds_api import MONTHLY_CREDITS, OddsApi, line_rows, outcome
    from cfp.ingest.upsert import upsert
    from cfp.store.lake import Lake

    load_env()
    lake = Lake(args.lake)
    espn = lake.scan("team_aliases").filter(pl.col("source") == "espn").collect()
    team_ids = dict(espn.select("alias", "team_id").iter_rows()) | load_aliases(
        Path(args.data) / "aliases_odds_api.csv"
    )
    api = OddsApi.from_env(lake)
    got = api.odds()
    rows, report = line_rows(got, team_ids, lake.scan("games").collect())
    result = upsert(lake, "lines", rows, got.fetched_at, "observed")
    print(f"lines: new={result.new} from {report.games} games; credits {api.used()}/{MONTHLY_CREDITS}")
    if report.in_play:
        print(f"  skipped {report.in_play} games already under way")
    lines, status = outcome(report, got.raw_hash)
    for line in lines:
        print(line)
    return status


def _ingest_ap_others(args: argparse.Namespace) -> int:
    import polars as pl

    from cfp.ingest.errors import SourceError
    from cfp.ingest.espn_polls import others_rows
    from cfp.ingest.run import ESPN, LIVE_SEASON, public_fetcher
    from cfp.ingest.upsert import upsert
    from cfp.store.lake import Lake

    lake = Lake(args.lake)
    espn = public_fetcher(lake, "espn", ESPN)
    teams = lake.scan("teams").filter(pl.col("espn_id").is_not_null()).collect()
    latest = teams.sort("correction_version").unique("team_id", keep="last")
    by_espn = dict(latest.select("espn_id", "team_id").iter_rows())
    stored = lake.scan("polls").filter((pl.col("season") == args.season) & (pl.col("poll") == "ap")).collect()
    stored = stored.sort("correction_version").unique(["week", "team_id"], keep="last")
    live = args.season == LIVE_SEASON
    failed = False
    queries: list[tuple[str, dict[str, object]]] = [
        (f"ESPN week {week}", {"seasons": args.season, "types": 2, "weeks": week}) for week in args.weeks
    ]
    if args.current:
        queries.append(("ESPN current poll", {}))
    if not queries:
        print("nothing to do: give --weeks or --current", file=sys.stderr)
        return 2
    for label, query in queries:
        got = espn.get("/rankings", query, reuse=not live)
        try:
            rows = others_rows(got, stored, by_espn, live)
        except SourceError as error:
            failed = True
            print(f"{label}: FAILED, nothing written: {error}")
            continue
        result = upsert(lake, "polls", rows, got.fetched_at, "observed" if live else "asserted")
        print(
            f"{label} -> AP week {rows['week'][0]}: {rows.height} teams with votes; "
            f"new={result.new} corrected={result.corrected} unchanged={result.unchanged}"
        )
    return 1 if failed else 0


def _forecast_draw(args: argparse.Namespace) -> int:
    from datetime import date

    import polars as pl

    from cfp.common.draw import PHRASE, draw_positions
    from cfp.common.timeutil import utc_now
    from cfp.forecast.observations import fbs_field
    from cfp.store.lake import Lake

    lake = Lake(args.lake)
    path = Path(args.data) / f"preseason_draw_{args.season}.csv"
    if path.exists():
        print(f"{path} already exists; a published draw is not redrawn", file=sys.stderr)
        return 1
    now = utc_now()
    membership = lake.as_of("membership", now, "replay").frame
    none = pl.DataFrame(schema={"season": pl.Int32, "team_id": pl.String, "cfp_eligible": pl.Boolean})
    field = fbs_field(membership, none, args.season, date(args.season, 11, 1))
    names = dict(lake.as_of("teams", now, "replay").frame.select("team_id", "name").iter_rows())
    phrase = PHRASE.format(season=args.season)
    positions = draw_positions(field["team_id"].to_list(), phrase)
    lines = [f'{args.season},{place},{team},"{names[team]}"\n' for team, place in positions.items()]
    path.write_text("season,position,team_id,name\n" + "".join(lines))
    print(f"{path}: {len(lines)} teams drawn from the phrase {phrase!r}")
    return 0


EXIT_EXISTS = 17  # the edition is already written
EXIT_TOO_EARLY = 75  # the cutoff has not passed; try again
EXIT_UNRESOLVED = 18  # results look stale: games that should be final are still scheduled
TOKEN_ATTEMPTS = 3


def _forecast_fit_calibration(args: argparse.Namespace) -> int:
    """Fit the calibrated column's maps on the weekly releases before --season, verify them leave-one-
    season-out, print the reliability tables before and after, and write the maps once."""
    from cfp.common.timeutil import utc_now
    from cfp.forecast.calibration import (
        ISSUES,
        QUANTITIES,
        CalibrationError,
        fit_calibration,
        write_calibration,
    )
    from cfp.forecast.noise_params import NoiseError, load_noise
    from cfp.open_ranking.frozen import load_frozen
    from cfp.release.history import past_examples
    from cfp.snapshot.data import load_forfeits, load_title_games, load_unplayed
    from cfp.store.lake import Lake

    data = Path(args.data)
    lists = {
        "title_games": load_title_games(data / "title_games.csv"),
        "forfeits": load_forfeits(data / "forfeits.csv"),
        "unplayed": load_unplayed(data / "unplayed_games.csv"),
    }
    try:
        noise = load_noise(args.frozen, args.season)
        taus = {issue: noise.tau("baseline2", issue, "weekly") for issue in ISSUES}
        examples, problems = past_examples(
            Lake(args.lake),
            data,
            list(range(args.first_season, args.season)),
            utc_now(),
            frozen=load_frozen(args.frozen, args.season),
            lists=lists,
        )
        document = fit_calibration(examples, args.season, taus=taus) | {
            "rank_noise_sha256": noise.sha256,
            "problems": problems,
            "code_hash": _code_hash(),
        }
    except (CalibrationError, NoiseError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    if args.report and args.correct:
        print("refused: --report writes nothing; drop it to write a correction", file=sys.stderr)
        return 1
    cells = document["verification"]["cells"]
    for issue in ISSUES:
        for quantity in QUANTITIES:
            cell = cells[issue][quantity]
            b, a = cell["before"], cell["after"]
            print(
                f"\n{issue} {quantity}: n {b['n']}; log loss {b['log_loss']:.5f} -> {a['log_loss']:.5f}; "
                f"Brier {b['brier']:.5f} -> {a['brier']:.5f}; "
                + ("VERIFIED" if cell["verified"] else "not verified")
            )
            if cell["cohort_places"]:
                near = cell["near_values"]
                print(
                    f"  teams at starting places {cell['cohort_places'][0]}-{cell['cohort_places'][1]}; map "
                    f"intercept {document['maps'][issue][quantity]['intercept']:.4f} slope "
                    f"{document['maps'][issue][quantity]['slope']:.4f}; held-out values within "
                    f"{document['near_width']} places: {near['min']:.4f} to {near['max']:.4f} "
                    f"({'inside' if cell['near_in_bounds'] else 'OUTSIDE'} 0.01-0.99, n {near['n']})"
                )
            for label, table in (
                ("raw", cell["reliability_before"]),
                ("calibrated", cell["reliability_after"]),
            ):
                print(f"  {label}: published range, forecasts, mean published, observed")
                for row in table:
                    print(
                        f"    {row['from']:.3f}-{row['to']:.3f} {row['n']:6d} "
                        f"{row['mean_forecast']:.4f} {row['observed']:.4f}"
                    )
    if args.report:
        return 0
    if str(document["code_hash"]).endswith("-dirty") or document["code_hash"] == "unknown":
        print("refused: the maps are frozen from committed code only; commit first", file=sys.stderr)
        return 1
    try:
        path, digest = write_calibration(args.frozen, args.season, document, correction_reason=args.correct)
    except CalibrationError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(f"{path}: sha256 {digest}")
    return 0


def _forecast_fit_noise(args: argparse.Namespace) -> int:
    """Fit rank-noise temperatures on the seasons before --season and write them once."""
    from cfp.common.timeutil import utc_now
    from cfp.forecast.noise_params import NoiseError, fit_noise, write_noise
    from cfp.open_ranking.frozen import load_frozen
    from cfp.release.history import past_examples
    from cfp.snapshot.data import load_forfeits, load_title_games, load_unplayed
    from cfp.store.lake import Lake

    data = Path(args.data)
    lake = Lake(args.lake)
    lists = {
        "title_games": load_title_games(data / "title_games.csv"),
        "forfeits": load_forfeits(data / "forfeits.csv"),
        "unplayed": load_unplayed(data / "unplayed_games.csv"),
    }
    seasons = list(range(args.first_season, args.season))
    examples, problems = past_examples(
        lake, data, seasons, utc_now(), frozen=load_frozen(args.frozen, args.season), lists=lists
    )
    for line in problems:
        print(f"note: {line}", file=sys.stderr)
    if args.report and args.correct:
        print("refused: --report writes nothing; drop it to write a correction", file=sys.stderr)
        return 1
    try:
        document = fit_noise(examples, args.season) | {"problems": problems, "code_hash": _code_hash()}
        if args.report:
            path, digest = None, None
        else:
            path, digest = write_noise(args.frozen, args.season, document, correction_reason=args.correct)
    except NoiseError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    for baseline, issues in document["temperatures"].items():
        for issue, kinds in issues.items():
            for kind, fit in kinds.items():
                print(f"{baseline} {issue} {kind}: tau {fit['tau']:.3f} from {fit['releases']} releases")
    if path is not None:
        print(f"{path}: sha256 {digest}")
    return 0


def _score_pairs(args: argparse.Namespace, out: Path, fitted: dict, sha256: str) -> int:  # type: ignore[type-arg]
    """The test written down before the title games, on the season's own final list. Written once."""
    import hashlib
    import json

    from cfp.common.timeutil import utc_now
    from cfp.open_ranking.frozen import load_frozen
    from cfp.release import history
    from cfp.release import title_week as runner
    from cfp.snapshot.data import load_forfeits, load_title_games, load_unplayed
    from cfp.store.lake import Lake

    target = out / f"passer_test_{args.season}.{args.version}.json"
    if target.exists():
        print(f"refused: {target} exists; the test is written once", file=sys.stderr)
        return 1
    if "passer_test" not in fitted:
        print("refused: this fit file froze no passers for the test", file=sys.stderr)
        return 1
    data, now = Path(args.data), utc_now()
    lists = {
        "title_games": load_title_games(data / "title_games.csv"),
        "forfeits": load_forfeits(data / "forfeits.csv"),
        "unplayed": load_unplayed(data / "unplayed_games.csv"),
    }
    examples, problems = history.past_examples(
        Lake(args.lake), data, [args.season], now, frozen=load_frozen(args.frozen, args.season), lists=lists
    )
    finals = [e for e in examples if e.kind == "final" and e.issue == "tminus60"]
    if len(finals) != 1:
        print(
            f"refused: the committee's final list for {args.season} is not in the store, so there is "
            "nothing to score" + ("".join(f"\n  {p}" for p in problems)),
            file=sys.stderr,
        )
        return 1
    try:
        document = runner.passer_test(finals[0], fitted, c1_drop=fitted["passer_test"].get("c1_drop"))
    except ValueError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    document |= {"fit_sha256": sha256, "as_of_utc": now.isoformat(), "code_hash": _code_hash()}
    document["problems"] = problems
    body = (json.dumps(document, indent=1, sort_keys=True) + "\n").encode()
    target.write_bytes(body)
    target.with_suffix(".sha256").write_text(hashlib.sha256(body).hexdigest() + "\n")
    print(f"wrote {target}\nsha256 {hashlib.sha256(body).hexdigest()}")
    for name, got in document["scores"].items():
        print(f"{name}: log loss {got['log_loss_sum']:.3f} over {got['pairs']} pairs")
    print("one season: nothing is promoted either way. A person rules.")
    return 0


def _forecast_title_week(args: argparse.Namespace) -> int:
    """Fit the title-week challenger once, or run it beside an edition. Writes only under --out."""
    import hashlib
    import json
    from datetime import datetime

    import polars as pl

    from cfp.common.timeutil import utc_now
    from cfp.forecast.baselines import title_losses_since, wins_since
    from cfp.forecast.final_field import Model, Passer
    from cfp.identity.build import load_groups
    from cfp.open_ranking.frozen import load_frozen
    from cfp.release import history
    from cfp.release import title_week as runner
    from cfp.snapshot.data import load_forfeits, load_title_games, load_unplayed
    from cfp.store.lake import Lake

    out, data = Path(args.out).resolve(), Path(args.data)
    if any(part in ("lake", "frozen") for part in out.parts):
        print("refused: --out must be outside the store and the frozen parameters", file=sys.stderr)
        return 1
    if sum((bool(args.fit), bool(args.edition), bool(args.score_pairs))) != 1:
        print("refused: give --fit, --edition or --score-pairs, one of them", file=sys.stderr)
        return 1
    file = out / f"title_week_{args.season}.{args.version}.json"
    side = out / f"title_week_{args.season}.{args.version}.sha256"
    lake = Lake(args.lake)
    if args.fit:
        if file.exists():
            print(f"refused: {file} exists; the fit is written once", file=sys.stderr)
            return 1
        now = utc_now()
        lists = {
            "title_games": load_title_games(data / "title_games.csv"),
            "forfeits": load_forfeits(data / "forfeits.csv"),
            "unplayed": load_unplayed(data / "unplayed_games.csv"),
        }
        seasons = list(range(args.first_season, args.season))
        examples, problems = history.past_examples(
            lake, data, seasons, now, frozen=load_frozen(args.frozen, args.season), lists=lists
        )
        champions, leagues, more = history.past_champions(lake, data, seasons, now)
        if more:
            print("refused: a title game could not be matched: " + "; ".join(more), file=sys.stderr)
            return 1
        # the cutoff an hour before the reveal sees every title-week result; 2 a.m. Sunday can miss one
        finals = [e for e in examples if e.kind == "final" and e.issue == "tminus60"]
        groups = runner.past_groups(load_groups(data / "conference_groups.csv"), leagues)
        try:
            document = runner.proposal(
                finals,
                season=args.season,
                champions=champions,
                leagues=leagues,
                groups=groups,
                paths=args.paths,
                version=args.version,
            )
        except ValueError as error:
            print(f"refused: {error}", file=sys.stderr)
            return 1
        document |= {"as_of_utc": now.isoformat(), "code_hash": _code_hash(), "problems": problems}
        body = (json.dumps(document, indent=1, sort_keys=True) + "\n").encode()
        out.mkdir(parents=True, exist_ok=True)
        file.write_bytes(body)
        side.write_text(hashlib.sha256(body).hexdigest() + "\n")
        group, m = document["group"], document["replay"]["models"]
        print(f"wrote {file}\nsha256 {hashlib.sha256(body).hexdigest()}")
        print(f"label: {document['label']}")
        if args.version == "c1":
            fit = document["fit"]
            print(
                f"fit on {document['trained_on'][0]}-{document['trained_on'][-1]}: title-week loss "
                f"{fit['drop_title']:g} places, win {fit['lift_title']:g} up, tau {fit['tau']:.3f} "
                f"(baseline tau {fit['baseline']['tau']:.3f}); log likelihood {fit['log_likelihood']:.1f} "
                f"against {fit['baseline']['log_likelihood']:.1f}"
            )
        else:
            print(f"fit on {document['trained_on'][0]}-{document['trained_on'][-1]}: {document['model']}")
        print(
            f"group leaders that won: {group['kept']} of {group['won']} kept the lead; "
            f"keep {group['keep']:.4f}"
        )
        for name, got in m.items():
            bubble = "none" if got["bubble_brier"] is None else f"{got['bubble_brier']:.4f}"
            print(
                f"held out {document['replay']['held_out'][0]}-{document['replay']['held_out'][-1]} {name}: "
                f"field log loss {got['log_loss_sum']:.2f} over {got['n']}, bubble Brier {bubble}"
            )
        for name, ruling in document["replay"]["decisions"].items():
            print(f"rule for {name}: promote {ruling['promote']} ({ruling['reason']}). A person rules.")
        return 0
    if not file.is_file() or not side.is_file():
        print(f"refused: no fitted challenger at {file}; run with --fit first", file=sys.stderr)
        return 1
    body = file.read_bytes()
    if side.read_text().split()[0] != hashlib.sha256(body).hexdigest():
        print(f"refused: {file} does not match its recorded hash", file=sys.stderr)
        return 1
    fitted = json.loads(body)
    if fitted["season"] != args.season:
        print(f"refused: {file} was fitted for {fitted['season']}", file=sys.stderr)
        return 1
    if args.score_pairs:
        return _score_pairs(args, out, fitted, hashlib.sha256(body).hexdigest())
    source = Path(args.lake) / "editions" / args.edition / "edition.json"
    if not source.is_file():
        print(f"refused: no edition {args.edition} in the store", file=sys.stderr)
        return 1
    raw = source.read_bytes()
    doc = json.loads(raw)
    cutoff = datetime.fromisoformat(doc["cutoff_utc"])
    rows = doc["forecasts"]["baseline2"]["rows"]
    teams = [row["team_id"] for row in rows]
    membership = lake.as_of("membership", cutoff, doc["mode"], season=args.season).frame
    league = dict(
        membership.filter(pl.col("team_id").is_in(teams))
        .sort("valid_from")
        .select("team_id", "conference_id")
        .iter_rows()
    )
    from cfp.forecast.pairings import conference_id
    from cfp.rules.engine import load_rules

    small = {
        conference_id(name)
        for (year, name), kind in load_groups(data / "conference_groups.csv").items()
        if year == args.season and kind == "non_power"
    }
    if small != set(load_rules(args.season).group):
        print("refused: the season's rules group is not the non_power list the fit counted", file=sys.stderr)
        return 1
    anchor = doc["forecasts"]["baseline2"]["anchor"]
    games = lake.as_of("games", cutoff, doc["mode"], season=args.season).frame
    wins = wins_since(games, teams, since=datetime.fromisoformat(anchor["since_utc"]))
    m = fitted["model"]
    passer = Passer(**m["passer"]) if m.get("passer") else None
    model = Model(
        m["name"],
        m["drop_regular"],
        m["drop_title"],
        m["tau"],
        lift_title=m["lift_title"],
        group_keep=m["group_keep"],
        passer=passer,
    )
    resume: dict[str, int] = {}
    if passer is not None and passer.per_kcp:
        from cfp.forecast.observations import open_points_feature

        lists = {
            "title_games": load_title_games(data / "title_games.csv"),
            "forfeits": load_forfeits(data / "forfeits.csv"),
            "unplayed": load_unplayed(data / "unplayed_games.csv"),
        }
        since = datetime.fromisoformat(anchor["since_utc"])
        view = lake.open_ranking_view(since, doc["mode"])
        resume = dict(
            open_points_feature(view, args.season, load_frozen(args.frozen, args.season), lists).points
        )
    how: dict[str, tuple[int, str]] = {}
    if passer is not None and (passer.per_margin or passer.to_higher):
        how = title_losses_since(games, teams, since=datetime.fromisoformat(anchor["since_utc"]))
    try:
        result = runner.compare(
            doc,
            hashlib.sha256(raw).hexdigest(),
            league,
            wins,
            model,
            resume=resume,
            label=fitted["label"],
            title_loss=how,
        )
    except runner.ExperimentRefused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    result |= {
        "fitted": {"file": file.name, "sha256": hashlib.sha256(body).hexdigest()},
        "edition_dry_run": bool(doc.get("dry_run")),
        "run_utc": utc_now().isoformat(),
        "code_hash": _code_hash(),
    }
    target = out / f"{args.edition}.{fitted['model_version']}.json"
    if target.exists():
        print(f"refused: {target} exists; a run is written once", file=sys.stderr)
        return 1
    target.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(f"wrote {target}\nlabel: {result['label']}\nbaseline reproduced on {result['paths']} paths")
    print(f"{'team':<18}{'baseline':>9}{'challenger':>11}   if win / if lose (challenger)")
    for row in sorted(result["teams"], key=lambda r: -r["challenger"]["field_paths"]):
        b, c = row["baseline"], row["challenger"]
        if max(b["field_paths"], c["field_paths"]) < result["paths"] // 200:
            continue
        cond = ""
        if "win_paths" in c and c["win_paths"] and c["lose_paths"]:
            cond = f"   {c['field_if_win'] / c['win_paths']:.0%} / {c['field_if_lose'] / c['lose_paths']:.0%}"
        print(f"{row['name']:<18}{b['p_field']:>9.1%}{c['p_field']:>11.1%}{cond}")
    return 0


def _forecast_pairings(args: argparse.Namespace) -> int:
    """Read the two pairing files as an issue would and say what it would do. Writes nothing."""
    from datetime import date, datetime

    import polars as pl

    from cfp.common.timeutil import require_utc, utc_now
    from cfp.forecast.pairings import review_pairings
    from cfp.rules.engine import load_rules
    from cfp.store.lake import Lake

    now = utc_now()
    cutoff = require_utc(datetime.fromisoformat(args.cutoff), "--cutoff") if args.cutoff else now
    lake = Lake(args.lake)
    data = Path(args.data)
    try:
        rules = load_rules(args.season)
        names = dict(lake.as_of("teams", now, "replay").frame.select("name", "team_id").iter_rows())
        day = date(args.season, 12, 1)
        membership = lake.as_of("membership", now, "replay").frame.filter(
            (pl.col("valid_from") <= day) & (pl.col("valid_to").is_null() | (pl.col("valid_to") >= day))
        )
        members = dict(membership.select("team_id", "conference_id").drop_nulls().iter_rows())
        games = lake.as_of("games", now, "replay", season=args.season).frame
    except Exception as error:
        print(
            f"cannot check: the local store could not be read: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    from cfp.snapshot.data import load_title_games

    unreadable = None
    try:  # the issue also reads the title file for open points; a file that fails here costs them too
        load_title_games(data / "title_games.csv")
    except Exception as error:
        unreadable = f"{type(error).__name__}: {error}"
    found = review_pairings(
        data / "title_games.csv",
        data / "title_scenarios.csv",
        args.season,
        cutoff,
        names,
        members,
        games=games,
        named=rules.named,
        group_leagues=rules.group if rules.group_of == "team" else (),
    )
    id_name = {team: name for name, team in names.items()}
    print(f"as an issue with cutoff {cutoff.isoformat()} would read the files (schedule: the local store's):")
    for line in found.lines:
        for team, name in id_name.items():
            line = line.replace(f" {team} v ", f" {name} v ").replace(f" v {team} ", f" v {name} ")
            if line.endswith(f" v {team}"):
                line = line[: -len(team)] + name
        print(f"  {line}")
    for warning in found.warnings:
        print(f"WARNING: {warning}")
    if unreadable:
        found.faults.append(f"title_games.csv cannot be read for open points ({unreadable})")
        found.problems.append("the issue would go out with no open points and no field section")
    for fault in found.faults:
        print(f"NOT VALID: {fault}", file=sys.stderr)
    for problem in found.problems:
        print(f"SECTION: {problem}", file=sys.stderr)
    product = f"product of scenario combinations {found.combinations} (limit 8)"
    # Two verdicts. The first alone decides whether a push is allowed, and sets the exit code.
    if found.faults:
        print(f"FILE: NOT VALID ({len(found.faults)} fault(s) above). Do not push.")
    else:
        print("FILE: VALID")
    if found.problems:
        lost = "; the field section would be not delivered"
        print(f"SECTION: not delivered: {'; '.join(p.replace(lost, '') for p in found.problems)}; {product}")
    else:
        print(f"SECTION: would be delivered, as far as this check can tell; {product}")
    return 1 if found.faults else 0


def _forecast_adopt_weekly_model(args: argparse.Namespace) -> int:
    """Write the season's named weekly model once. From then on every issue of the season carries it."""
    from cfp.common.timeutil import utc_now
    from cfp.forecast.weekly_model import WeeklyModelError, model_document, write_weekly_model

    code = _code_hash()
    if code == "unknown" or code.endswith("-dirty"):
        print("refused: parameters are written from committed code only", file=sys.stderr)
        return 1
    try:
        document = model_document(
            args.season,
            name=args.name,
            label=args.label,
            version=args.version,
            adopted=utc_now(),
            penalty=args.penalty,
            rank_noise=args.rank_noise,
            calibration=args.calibration,
        ) | {"code_hash": code}
        path, digest = write_weekly_model(args.frozen, args.season, document)
    except WeeklyModelError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    for issue, cell in document["cutoffs"].items():
        print(f"{issue}: {cell['penalty']:g} places per loss, tau {cell['tau']:.3f}")
    print("P(top 25): " + ("mapped where its check passed" if document["calibration"] else "raw"))
    print(f"{path}: sha256 {digest}")
    return 0


def _forecast_due(args: argparse.Namespace) -> int:
    from datetime import datetime

    from cfp.common.timeutil import require_utc, utc_now
    from cfp.forecast.cutoffs import ET, issue_time
    from cfp.ingest.cfp_releases import load_schedule
    from cfp.release.issue import due_issue

    now = require_utc(datetime.fromisoformat(args.now), "--now") if args.now else utc_now()
    schedule = load_schedule(Path(args.data) / "cfp_reveals.csv")
    shows = [reveal.show_start for day, reveal in schedule.items() if day.year == args.season]
    due = due_issue(shows, now)
    if due is None:
        return 0
    issue, reveal = due
    cutoff = issue_time(issue, reveal)
    print(f"{issue} {reveal.astimezone(ET).date().isoformat()} {int(cutoff.timestamp())}")
    return 0


def _code_hash() -> str:
    import subprocess

    try:
        git = ["git", "-C", str(Path(__file__).resolve().parent)]  # this code's repository, not the caller's
        head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        dirty = subprocess.run([*git, "status", "--porcelain"], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return head.stdout.strip() + ("-dirty" if dirty.stdout.strip() else "")


def _forecast_issue(args: argparse.Namespace, clock: Callable[[], datetime] | None = None) -> int:
    import subprocess

    import polars as pl

    from cfp.common.draw import load_draw
    from cfp.common.timeutil import require_utc, utc_now
    from cfp.ingest.cfp_releases import load_schedule
    from cfp.ingest.upsert import upsert
    from cfp.release import proof
    from cfp.release.edition import EditionExists, write_edition
    from cfp.release.issue import PRODUCT, RULE_VERSION, IssueRefused, TooEarly, Unresolved, build_issue
    from cfp.store.lake import Lake
    from cfp.store.schemas import TABLES

    if args.now and not args.no_proof:
        print("--now is a dry run and cannot be combined with a proof", file=sys.stderr)
        return 2
    dry = bool(args.now)
    clock = clock or utc_now
    now = require_utc(datetime.fromisoformat(args.now), "--now") if dry else clock()
    lake = Lake(args.lake, clock=clock)
    data = Path(args.data)
    schedule = load_schedule(data / "cfp_reveals.csv")
    shows = {day: reveal.show_start for day, reveal in schedule.items() if day.year == args.season}
    day = date.fromisoformat(args.reveal)
    if day not in shows:
        print(f"refused: {day} is not a sourced reveal date for {args.season}", file=sys.stderr)
        return 1
    frozen, lists, note = None, None, None
    try:  # open points (SC-04a); without them the issue still goes out and says so
        from cfp.open_ranking.frozen import load_frozen
        from cfp.snapshot.data import load_forfeits, load_title_games, load_unplayed

        frozen = load_frozen(args.frozen, args.season)
        lists = {
            "title_games": load_title_games(data / "title_games.csv"),
            "forfeits": load_forfeits(data / "forfeits.csv"),
            "unplayed": load_unplayed(data / "unplayed_games.csv"),
        }
    except Exception as error:  # a hand file that cannot be read must not cost the forecast its deadline
        frozen, lists, note = None, None, f"{type(error).__name__}: {error}"
    designations = None
    if (data / "committee_designations.csv").exists():
        from cfp.forecast.designations import load_designations

        try:
            designations = load_designations(data / "committee_designations.csv")
        except ValueError as error:
            print(f"refused: {error}", file=sys.stderr)
            return 1
    noise = None
    try:  # fitted rank noise; without it the issue goes out with no probabilities and says so
        from cfp.forecast.noise_params import NoiseError, load_noise

        noise = load_noise(args.frozen, args.season)
    except (NoiseError, OSError, ValueError) as error:
        print(f"WARNING: no rank-noise parameters: {error}", file=sys.stderr)
    calibration = None
    try:  # the calibrated disclosure column; without verified maps only the raw column is published
        from cfp.forecast.calibration import CalibrationError, load_calibration

        calibration = load_calibration(args.frozen, args.season)
    except CalibrationError as error:
        print(f"note: no calibrated column: {error}", file=sys.stderr)
    weekly_model = None
    try:  # a setting: with no file for the season the issue is built as it always was
        from cfp.forecast.weekly_model import load_weekly_model

        weekly_model = load_weekly_model(args.frozen, args.season)
    except Exception as error:  # whatever is wrong with the file, it must not cost the issue its deadline
        print(f"WARNING: the named weekly model is left out: {error}", file=sys.stderr)
    try:
        built = build_issue(
            lake,
            season=args.season,
            issue=args.issue,
            reveal=shows[day],
            reveals=list(shows.values()),
            mode=args.mode,
            now=now,
            code_hash=_code_hash(),
            draw=load_draw(data / f"preseason_draw_{args.season}.csv", args.season),
            revision=args.revision,
            dry_run=dry,
            allow_unresolved=args.allow_unresolved,
            frozen=frozen,
            lists=lists,
            open_points_note=note,
            noise=noise,
            calibration=calibration,
            weekly_model=weekly_model,
            designations=designations,
            pairing_files=(data / "title_games.csv", data / "title_scenarios.csv"),
        )
    except TooEarly as error:
        print(str(error), file=sys.stderr)
        return EXIT_TOO_EARLY
    except Unresolved as error:
        print(str(error), file=sys.stderr)
        return EXIT_UNRESOLVED
    except (IssueRefused, OSError, ValueError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    if built.doc["final_field_error"]:
        print(f"WARNING: no field forecast: {built.doc['final_field_error']}", file=sys.stderr)
    if built.doc["open_points_error"]:
        print(f"WARNING: open points are missing: {built.doc['open_points_error']}", file=sys.stderr)
    folder = lake.root / "editions"
    superseded = built.doc["supersedes"]
    if superseded and not (folder / superseded).is_dir():
        print(
            f"refused: revision {args.revision} would supersede {superseded}, which does not exist",
            file=sys.stderr,
        )
        return 1

    def record() -> None:
        """Append the editions row unless it is there already (a dry run records nothing)."""
        if dry:
            return
        held = lake.scan("editions").filter(pl.col("edition_id") == built.edition_id).collect()
        if held.height:
            return
        body = (folder / built.edition_id / "edition.json").read_bytes()
        issued = require_utc(
            datetime.fromisoformat(
                json.loads((folder / built.edition_id / "receipt.json").read_text())["issued_utc"]
            ),
            "issued_utc",
        )
        doc = json.loads(body)
        row = {
            "edition_id": built.edition_id,
            "season": args.season,
            "product": PRODUCT,
            "issue_utc": built.cutoff,
            "input_ids": doc["inputs"],
            "seed": None,
            "code_hash": doc["code_hash"],
            "rule_version_id": RULE_VERSION,
            "sha256": hashlib.sha256(body).hexdigest(),
            "source_id": "cfp:forecast issue",
            "event_time": built.cutoff,
            "first_public_time": issued,
            "raw_hash": lake.put_raw(body),
            "vintage": "live" if args.mode == "live" else "reconstructed",
        }
        keep = ("correction_version", "ingest_time")
        schema = {k: v for k, v in TABLES["editions"].schema.items() if k not in keep}
        upsert(lake, "editions", pl.DataFrame([row], schema=schema), clock(), "asserted")

    if (folder / built.edition_id).exists():
        record()  # repairs a run that died between writing the folder and recording it
        print(f"edition {built.edition_id} already exists; use --revision for a correction", file=sys.stderr)
        return EXIT_EXISTS
    receipt: dict[str, object] = {
        "edition_id": built.edition_id,
        "sha256": built.sha256,
        "issued_utc": now.isoformat(),
        "dry_run": dry,
        "tag_name": None if args.no_proof else proof.tag_name(built.edition_id),
        "timestamp_authority": None,
    }
    extra: dict[str, bytes] = {}
    problems: list[str] = []
    if not args.no_proof:
        for attempt in range(TOKEN_ATTEMPTS):
            try:
                token, authority = proof.request_token(built.sha256)
            except proof.ProofError as error:
                if attempt + 1 == TOKEN_ATTEMPTS:
                    problems.append(str(error))
                else:
                    time.sleep(5)
            else:
                extra["timestamp.tsr"] = token
                receipt["timestamp_authority"] = authority
                break
    try:
        where = write_edition(folder, built.edition_id, built.body, receipt, extra)
    except EditionExists as error:
        print(str(error), file=sys.stderr)
        return EXIT_EXISTS
    record()
    if not args.no_proof:
        for command in proof.tag_commands(built.edition_id, built.sha256, args.push):
            try:
                done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=90)
            except subprocess.TimeoutExpired:
                problems.append(f"{' '.join(command[:3])} timed out")
                break
            if done.returncode != 0:
                problems.append(f"{' '.join(command[:3])} failed: {done.stderr.strip()[:200]}")
                break
    top = built.doc["forecasts"][built.doc["headline_forecast"]]["rows"][:25]
    print(f"edition {built.edition_id} written to {where}")
    print(f"  eligible for prospective scoring: {built.doc['prospective_eligible']}")
    print(f"  not available at this issue: {', '.join(built.doc['missing_inputs'])}")
    if built.doc["unresolved_games"]:
        print(f"  games still listed as scheduled: {', '.join(built.doc['unresolved_games'])}")
    for placed in top:
        print(f"  {placed['position']:>2}. {placed['name']}")
    print()
    print(proof.post_text(built.edition_id, built.sha256, built.cutoff, built.reveal))
    for problem in problems:
        print(f"PROOF INCOMPLETE: {problem}", file=sys.stderr)
    return 3 if problems else 0


def _open_ranking_build(args: argparse.Namespace, clock: Callable[[], datetime] | None = None) -> int:
    import re
    from datetime import UTC

    import polars as pl

    from cfp.common.draw import load_draw
    from cfp.common.timeutil import require_utc, utc_now
    from cfp.ingest import upsert as ingest
    from cfp.open_ranking.frozen import FrozenError, load_frozen
    from cfp.open_ranking.release import PRODUCT, ReleaseError, build_edition, load_built
    from cfp.release.edition import EditionExists, write_edition
    from cfp.snapshot.build import SnapshotBlocked, build_snapshot, restrict
    from cfp.snapshot.data import load_forfeits, load_title_games, load_unplayed
    from cfp.store.lake import Lake
    from cfp.store.schemas import TABLES

    clock = clock or utc_now
    now = clock()
    times = {}
    for flag, text in (("--cutoff", args.cutoff), ("--corrected-as-of", args.corrected_as_of)):
        if text is None:
            continue
        try:
            moment = datetime.fromisoformat(text)
        except ValueError:
            moment = None
        if moment is None or moment.tzinfo is None:
            print(f"{flag} needs an ISO time with a UTC offset", file=sys.stderr)
            return 2
        times[flag] = moment.astimezone(UTC)
    cutoff = times["--cutoff"]
    read_at = times.get("--corrected-as-of", cutoff)
    if read_at > now:
        print(f"refused: {read_at.isoformat()} has not passed", file=sys.stderr)
        return 1
    data, lake = Path(args.data), Lake(args.lake, clock=clock)
    folder = lake.root / "editions"
    live = args.mode == "live"
    tail = "" if live else "-replay"
    name = re.compile(rf"^or-{args.season}-(\d{{8}}t\d{{4}}z){tail}-e(\d+)$")
    stamp = cutoff.strftime("%Y%m%dt%H%Mz")

    def record(edition_id: str) -> None:
        """Append the editions row from the folder's own bytes, unless it is there already."""
        if lake.scan("editions").filter(pl.col("edition_id") == edition_id).collect().height:
            return
        body = (folder / edition_id / "edition.json").read_bytes()
        doc = json.loads(body)
        receipt = json.loads((folder / edition_id / "receipt.json").read_text())
        row = {
            "edition_id": edition_id,
            "season": doc["season"],
            "product": PRODUCT,
            "issue_utc": require_utc(datetime.fromisoformat(doc["cutoff_utc"]), "cutoff_utc"),
            "input_ids": doc["inputs"],
            "seed": None,
            "code_hash": doc["manifest"]["code_hash"],
            "rule_version_id": doc["manifest"]["rule_version_id"],
            "sha256": hashlib.sha256(body).hexdigest(),
            "source_id": "cfp:open-ranking build",
            "event_time": require_utc(datetime.fromisoformat(doc["data_as_of_utc"]), "data_as_of_utc"),
            "first_public_time": require_utc(datetime.fromisoformat(receipt["issued_utc"]), "issued_utc"),
            "raw_hash": lake.put_raw(body),
            "vintage": "live" if doc["mode"] == "live" else "reconstructed",
        }
        keep = ("correction_version", "ingest_time")
        schema = {k: v for k, v in TABLES["editions"].schema.items() if k not in keep}
        ingest.upsert(lake, "editions", pl.DataFrame([row], schema=schema), clock(), "asserted")

    try:
        previous = None
        if args.previous != "none":
            chosen = args.previous
            if chosen is None and folder.is_dir():  # the latest earlier edition of the same kind
                held = [
                    (m.group(1), int(m.group(2)), p.name)
                    for p in folder.iterdir()
                    if (m := name.match(p.name))
                ]
                earlier = sorted(item for item in held if item[0] < stamp)
                chosen = earlier[-1][2] if earlier else None
            if chosen is not None:
                previous = load_built((folder / chosen / "edition.json").read_bytes())
        snapshot = build_snapshot(
            lake.open_ranking_view(read_at, args.mode),
            args.season,
            title_games=load_title_games(data / "title_games.csv"),
            forfeits=load_forfeits(data / "forfeits.csv"),
            unplayed=load_unplayed(data / "unplayed_games.csv"),
        )
        superseded = f"or-{args.season}-{stamp}{tail}-e{args.revision - 1}" if args.revision > 1 else None
        if superseded and not (folder / superseded).is_dir():
            raise ReleaseError(f"revision {args.revision} would supersede {superseded}, which does not exist")
        if read_at > cutoff:  # a correction: the superseded edition's games, as they read now
            if not superseded:
                raise ReleaseError("a correction is a new revision of the edition it supersedes")
            old = load_built((folder / superseded / "edition.json").read_bytes())
            snapshot = restrict(snapshot, {r["game_id"] for t in old.doc["teams"] for r in t["rows"]})
        built = build_edition(
            snapshot,
            load_frozen(args.frozen, args.season),
            load_draw(data / f"preseason_draw_{args.season}.csv", args.season),
            code_hash=_code_hash(),
            revision=args.revision,
            previous=previous,
            cutoff=cutoff,
        )
    except (ReleaseError, FrozenError, SnapshotBlocked, OSError, ValueError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    receipt = {"edition_id": built.edition_id, "product": PRODUCT, "sha256": built.sha256}
    try:
        write_edition(
            folder,
            built.edition_id,
            built.body,
            receipt | {"issued_utc": now.isoformat()},
            {"games.jsonl": built.games_file},
        )
    except EditionExists as error:
        record(built.edition_id)  # repairs a run that wrote the folder and died before the table row
        print(str(error), file=sys.stderr)
        return EXIT_EXISTS
    record(built.edition_id)
    manifest = built.doc["manifest"]
    print(f"edition {built.edition_id}  sha256 {built.sha256}")
    print(f"  games {manifest['games']}  teams {len(built.doc['teams'])}")
    print(f"  rows on a rounding boundary: {manifest['boundary_rows']}")
    print(f"  measured against: {previous.edition_id if previous else 'nothing'}")
    print("  second implementation: not run")
    return 0


def _open_ranking_sensitivity(args: argparse.Namespace, clock: Callable[[], datetime] | None = None) -> int:
    """Run the edition's re-weighted refits and write the sensitivity file once (VT-08)."""
    import os
    import time
    from datetime import UTC
    from zoneinfo import ZoneInfo

    import polars as pl

    from cfp.common.draw import load_draw
    from cfp.forecast.observations import ObservationError, fbs_field
    from cfp.open_ranking.frozen import FrozenError, load_frozen
    from cfp.open_ranking.release import PRODUCT, _draw_hash
    from cfp.release import sensitivity as sens
    from cfp.release.edition import EditionExists, write_edition
    from cfp.release.gate import games_from_lines
    from cfp.release.sensitivity import SensitivityRefused, build_sensitivity
    from cfp.store.lake import Lake

    clock = clock or (lambda: datetime.now(UTC))
    lake = Lake(args.lake, clock=clock)
    source = lake.root / "editions" / args.edition
    target = lake.root / "sensitivity"
    if not (source / "edition.json").is_file():
        print(f"refused: no edition {args.edition} in {lake.root / 'editions'}", file=sys.stderr)
        return 1
    exists = f"that sensitivity file for {args.edition} already exists; use --revision for a correction"
    started = time.monotonic()
    try:
        name = sens.folder_name(args.edition, args.revision)
        if (target / name).exists():
            print(exists, file=sys.stderr)
            return EXIT_EXISTS
        if args.revision > 1 and not (target / sens.folder_name(args.edition, args.revision - 1)).is_dir():
            raise SensitivityRefused(f"revision {args.revision} would supersede a file that does not exist")
        body = (source / "edition.json").read_bytes()
        sha256 = hashlib.sha256(body).hexdigest()
        recorded = dict(lake.scan("editions").select("edition_id", "sha256").collect().iter_rows())
        if recorded.get(args.edition) != sha256:
            raise SensitivityRefused("the edition's file is not the one the store recorded at issue")
        doc = json.loads(body)
        if doc.get("product") != PRODUCT:
            raise SensitivityRefused(f"{args.edition} is not an Open Ranking edition")
        manifest = doc["manifest"]
        code = _code_hash()
        if doc["mode"] == "live" and (code == "unknown" or code.endswith("-dirty")):
            raise SensitivityRefused("a live edition's sensitivity file needs committed code")
        lines = (source / "games.jsonl").read_bytes()
        if hashlib.sha256(lines).hexdigest() != manifest["games_sha256"]:
            raise SensitivityRefused("games.jsonl is not the file the edition's manifest names")
        frozen = load_frozen(args.frozen, doc["season"])
        if frozen.sha256 != manifest["params_sha256"]:
            raise SensitivityRefused("the frozen parameters are not the ones the edition was built with")
        draw = load_draw(Path(args.data) / f"preseason_draw_{doc['season']}.csv", doc["season"])
        if _draw_hash(draw) != manifest["draw_hash"]:
            raise SensitivityRefused("the tiebreak draw is not the one the edition was built with")
        # the bracket's inputs as they stood when the edition's data was read; the day is the Eastern date
        read_at = datetime.fromisoformat(doc["data_as_of_utc"])
        day = datetime.fromisoformat(doc["cutoff_utc"]).astimezone(ZoneInfo("America/New_York")).date()
        everyone = lake.as_of("membership", read_at, doc["mode"]).frame
        barred = lake.as_of("eligibility", read_at, doc["mode"]).frame
        flags = fbs_field(everyone, barred, doc["season"], day)

        def held(table: pl.DataFrame) -> dict[str, object]:
            columns = sorted(table.columns)
            text = table.select(columns).sort(columns, nulls_last=True).write_ndjson()
            return {"rows": table.height, "sha256": hashlib.sha256(text.encode()).hexdigest()}

        tables = {
            "as_of_utc": read_at.isoformat(),
            "mode": doc["mode"],
            "day": day.isoformat(),
            "membership": held(everyone),
            "eligibility": held(barred),
        }
        eligible = {str(team): bool(flag) for team, flag in flags.iter_rows()}
        current = everyone.filter(
            (pl.col("division") == "fbs")  # fbs_field has already refused two FBS rows for one team
            & (pl.col("valid_from") <= day)
            & (pl.col("valid_to").is_null() | (pl.col("valid_to") >= day))
        )
        members = dict(current.select("team_id", "conference_id").drop_nulls().iter_rows())
        built = build_sensitivity(
            doc,
            sha256,
            games_from_lines(lines),
            frozen.params,
            frozen.t,
            draw,
            members=members,
            eligible=eligible,
            code_hash=code,
            refits=sens.REQUIRED_REFITS,
            workers=args.workers or min(8, os.cpu_count() or 1),
            revision=args.revision,
            tables=tables,
            time_limit=args.time_limit,
        )
    except (SensitivityRefused, FrozenError, ObservationError, OSError, ValueError, KeyError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    receipt = {"edition_id": args.edition, "sha256": built.sha256, "built_utc": clock().isoformat()}
    try:
        write_edition(
            target, name, built.body, receipt | {"revision": args.revision}, name="sensitivity.json"
        )
    except EditionExists:
        print(exists, file=sys.stderr)
        return EXIT_EXISTS
    out = built.doc
    taken = time.monotonic() - started
    print(
        f"{args.edition}: {out['refits']} refits in {taken:.0f} s, seed {out['seed']}  sha256 {built.sha256}"
    )
    print(f"scenario: {out['scenario']['note']}")
    print("rank  team        rank range   margin to cut line (middle 80%)   in the field")
    for row in out["teams"]:
        if row["open_rank"] > 20:
            break
        low, high = (f"{cp / 100:+.2f}" for cp in row["cut_margin_cp_80"])
        print(
            f"{row['open_rank']:4d}  {row['team_id']:10s}  {row['rank_80'][0]:3d} to {row['rank_80'][1]:<3d}"
            f"  {row['cut_margin_cp'] / 100:+8.2f} ({low} to {high})"
            f"  {100 * row['qualifies'] / out['refits']:5.1f}%"
        )
    return 0


def _score(args: argparse.Namespace, clock: Callable[[], datetime] | None = None) -> int:
    """Score the editions issued for one release and write the scorecard once."""
    from datetime import UTC

    from cfp.release.edition import EditionExists, write_edition
    from cfp.scoring.scorecard import ScoreRefused, build_scorecard
    from cfp.store.lake import Lake

    clock = clock or (lambda: datetime.now(UTC))
    lake = Lake(args.lake, clock=clock)
    now = clock()
    try:
        built = build_scorecard(
            lake,
            args.release,
            now=now,
            mode=args.mode,
            revision=args.revision,
            code_hash=_code_hash(),
            data=Path(args.data),
        )
    except ScoreRefused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    folder = lake.root / "scorecards"
    superseded = built.doc["supersedes"]
    if superseded and not (folder / superseded).is_dir():
        print(
            f"refused: revision {args.revision} would supersede {superseded}, which does not exist",
            file=sys.stderr,
        )
        return 1
    receipt = {"scorecard_id": built.scorecard_id, "sha256": built.sha256, "scored_utc": now.isoformat()}
    try:
        write_edition(folder, built.scorecard_id, built.body, receipt, name="scorecard.json")
    except EditionExists:
        print(
            f"scorecard {built.scorecard_id} already exists; use --revision for a correction", file=sys.stderr
        )
        return EXIT_EXISTS
    print(f"{built.scorecard_id}  sha256 {built.sha256}")
    print(
        f"{args.release}: {len(built.doc['editions'])} edition(s), "
        f"{built.doc['prospective_editions']} prospective"
    )
    for edition in built.doc["editions"]:
        tag = "prospective" if edition["prospective"] else "reference only"
        print(f"  {edition['edition_id']} ({tag})")
        for name, card in edition["models"].items():
            miss = card["rank_error"]["mean_abs_error"]
            print(
                f"    {name:9s} {card['label']:16s} S {card['score']:.5f}"
                f" | top 35 and actual {card['secondary']['score']:.5f}"
                f" | exact slots {card['exact_slots']:2d}"
                f" | rank error {miss if miss is None else round(miss, 2)}"
                f" on {card['rank_error']['jointly_ranked']}"
            )
        rival = edition.get("challenger")
        if rival and rival["scored"]:
            miss = rival["rank_error"]["mean_abs_error"]
            print(
                f"    challenger {rival['name']}: S {rival['score']:.5f}"
                f" | top 35 and actual {rival['secondary']['score']:.5f}"
                f" | exact slots {rival['exact_slots']:2d}"
                f" | rank error {miss if miss is None else round(miss, 2)}"
                f" ({rival['referee_label']})"
            )
        elif rival:
            print(f"    challenger {rival['name']}: not scored ({rival['why']})")
        column = edition["top25_column"]
        if column:
            print(
                f"    P(top 25) on {column['raw']['n']} teams: log loss raw {column['raw']['log_loss']:.5f}, "
                f"calibrated {column['calibrated']['log_loss']:.5f}; Brier raw {column['raw']['brier']:.5f}, "
                f"calibrated {column['calibrated']['brier']:.5f}"
            )
        if edition["field"] and not edition["field"]["integrity"]["passed"]:
            print(
                f"    WARNING: field section fails integrity: {edition['field']['integrity']['error']}",
                file=sys.stderr,
            )
    outcome = built.doc["field_outcome"]
    if outcome is not None and not outcome["scored"]:
        print(f"WARNING: the field is not scored: {outcome['reason']}", file=sys.stderr)
    elif outcome is not None:
        print(f"Selection Day field ({outcome['source']}):")
        for card in outcome["editions"]:
            tag = "prospective" if card["prospective"] else "reference only"
            if card["runs"] is None:
                print(
                    f"  {card['edition_id']} ({tag}): WARNING: not scored: {card['error']}", file=sys.stderr
                )
                continue
            if not card["runs"]:
                print(
                    f"WARNING: {card['edition_id']} ({tag}) [conditional on pairings]: {card.get('note')}",
                    file=sys.stderr,
                )
            for run in card["runs"]:
                field, bye = run["scores"]["overall"]["field"], run["scores"]["overall"]["bye"]
                bubble = run["scores"]["by"]["bubble"].get("bubble", {}).get("field")
                edge = "none fixed at issue" if not bubble else f"{bubble['brier']:.4f} on {bubble['n']}"
                which = f" [conditional on pairings: {run['scenario']}]" if run["scenario"] else ""
                print(
                    f"  {card['edition_id']} ({tag}){which}: field Brier {field['brier']:.5f},"
                    f" log loss {field['log_loss']:.5f} on {field['n']} teams;"
                    f" bye Brier {bye['brier']:.5f}; bubble Brier {edge}"
                )
    return 0


def _score_replay(args: argparse.Namespace) -> int:
    """Held-out weekly and Selection Day scores on the seasons before --season. Writes only --out."""
    from cfp.common.timeutil import utc_now
    from cfp.forecast.cutoffs import ISSUES
    from cfp.forecast.promotion import Scores, decide
    from cfp.open_ranking.frozen import load_frozen
    from cfp.release import history
    from cfp.scoring.replay import AsIssued, LossDrop, replay_final, replay_weekly
    from cfp.snapshot.data import load_forfeits, load_title_games, load_unplayed
    from cfp.store.lake import Lake

    data = Path(args.data)
    out = Path(args.out).resolve() if args.out else None
    if out is not None and any(part in ("lake", "frozen") for part in out.parts):
        print("refused: --out must be outside the store and the frozen parameters", file=sys.stderr)
        return 1
    lists = {
        "title_games": load_title_games(data / "title_games.csv"),
        "forfeits": load_forfeits(data / "forfeits.csv"),
        "unplayed": load_unplayed(data / "unplayed_games.csv"),
    }
    seasons = list(range(args.first_season, args.season))
    lake, now = Lake(args.lake), utc_now()
    frozen = load_frozen(args.frozen, args.season)
    examples, problems = history.past_examples(lake, data, seasons, now, frozen=frozen, lists=lists)
    champions, leagues, more = history.past_champions(lake, data, seasons, now)
    code = _code_hash()
    print(f"report only: no edition or parameter is written. {len(examples)} past issues, code {code}")
    print(f"store read as of {now.isoformat()}")
    print(
        "caution: teams below the ranked 25 are ordered by open points computed with the "
        f"{args.season} settings, which were fitted on these seasons' results. The folds are not clean."
    )
    for problem in [*problems, *more]:
        print(f"  note: {problem}")
    record: dict[str, object] = {"as_of_utc": now.isoformat(), "code_hash": code, "paths": args.paths}
    record |= {"seasons": seasons, "problems": [*problems, *more], "ranks": {}, "selection_day": {}}
    ranks: dict[str, object] = {}
    try:
        print("\nweekly rank score, held out after 2016 (lower is better); every model on the same draws")
        for kind in ("opening", "weekly", "final"):
            if not any(e.kind == kind for e in examples):
                print(f"  {kind}: no releases")
                continue
            base = replay_weekly(examples, LossDrop("baseline2 (drop 5)", 5.0, kind), paths=args.paths)
            found = [
                replay_weekly(examples, AsIssued("baseline1 (AP as issued)", kind), paths=args.paths),
                base,
            ]
            if kind == "weekly":
                found += [
                    replay_weekly(examples, LossDrop(f"drop {drop:g}", drop, kind), paths=args.paths)
                    for drop in args.drop
                ]
            print(f"  {kind} releases ({base['releases']}):")
            for got in found:
                error = "none" if got["rank_error"] is None else f"{got['rank_error']:.2f}"
                print(
                    f"    {got['model']:24s} S {got['score']:.6f} | top 35 and actual {got['secondary']:.5f}"
                    f" | exact slots {got['exact_slots']:.1f} | rank error {error}"
                    f" | entrants called {got['entrants_called']}/{got['entrants']}"
                    f" | exits called {got['exits_called']}/{got['exits']}"
                )
                if got["drop"] is not None and got is not base:
                    wins = sum(
                        got["seasons"][s]["score"] < base["seasons"][s]["score"] for s in base["seasons"]
                    )
                    held = len(base["seasons"])
                    rule = decide(Scores(base["score"], None), Scores(got["score"], None), seasons=held)
                    print(
                        f"      {got['model']}: better than the baseline in {wins} of {held} seasons; "
                        f"rule: promote {rule.promote} ({rule.reason})"
                    )
            ranks[kind] = found
        record["ranks"] = ranks
        if more:
            print(
                "refused: a title game could not be matched, so the Selection Day fields are not scored",
                file=sys.stderr,
            )
            return 1
        shown: dict[str, object] = {}
        first = None
        finals = {
            issue: sorted(
                (e.season, tuple(e.initial), tuple(sorted(e.losses.items())), tuple(e.actual))
                for e in examples
                if e.issue == issue and e.kind == "final"
            )
            for issue in ISSUES
        }
        same_inputs = len({tuple(v) for v in finals.values()}) == 1
        for issue in ISSUES:
            print(f"\nSelection Day, {issue}:")
            if first is not None and same_inputs:
                print("  same as the first cutoff: both see every game played, so lead time is not separated")
                continue
            mine = [e for e in examples if e.issue == issue]
            got = replay_final(mine, mine, champions=champions, conference_of=leagues, paths=args.paths)
            shown[issue] = got
            first = first or got
            print(f"  held out {got['held_out'][0]}-{got['held_out'][-1]}")
            print(
                "  (the field scored: the rules applied to the committee's final list and title-game winners)"
            )
            for name, m in got["models"].items():
                bubble = "none" if m["bubble_brier"] is None else f"{m['bubble_brier']:.4f}"
                print(
                    f"  {name:15s} field log loss {m['log_loss_sum']:.2f} over {m['n']} team-seasons; "
                    f"Brier {m['brier']:.5f}; bubble Brier {bubble} on {m['bubble_n']}"
                )
                for label, part in (("era", m["by_era"]), ("route", m["by_route"])):
                    cells = []
                    for key, cell in part.items():
                        inner = cell.get("field", cell)
                        if inner["n"]:
                            cells.append(f"{key} Brier {inner['brier']:.5f} (n {inner['n']})")
                    print(f"    by {label}: " + "; ".join(cells))
            for name, ruling in got["decisions"].items():
                print(f"  rule on {name}: promote {ruling['promote']} ({ruling['reason']})")
        record["selection_day"] = shown
    except ValueError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    if out is not None:
        out.write_text(json.dumps(record, sort_keys=True, indent=1))
        print(f"\nrecord written to {out}")
    print(
        "\nThe rule reports; it does not promote. A candidate chosen after seeing these scores is not a test."
    )
    return 0


def _gate_report(args: argparse.Namespace, edition_id: str):  # type: ignore[no-untyped-def]
    """The gate report for a written edition, or None (with the reason printed) if it cannot be read."""
    from cfp.common.draw import load_draw
    from cfp.release.gate import run_gate
    from cfp.release.sensitivity import latest_file
    from cfp.store.lake import Lake

    lake = Lake(args.lake)
    folder = lake.root / "editions" / edition_id
    if not (folder / "edition.json").is_file():
        print(f"refused: no edition {edition_id} in {lake.root / 'editions'}", file=sys.stderr)
        return None
    recorded = dict(lake.scan("editions").select("edition_id", "sha256").collect().iter_rows())
    try:
        season = json.loads((folder / "edition.json").read_bytes())["season"]
        draw = load_draw(Path(args.data) / f"preseason_draw_{season}.csv", season)
        written = latest_file(lake.root / "sensitivity", edition_id)
        return run_gate(folder, frozen_root=args.frozen, draw=draw, recorded=recorded, sensitivity=written)
    except (OSError, ValueError, KeyError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return None


def _gate(args: argparse.Namespace) -> int:
    report = _gate_report(args, args.edition)
    if report is None:
        return 1
    print(f"{report.edition_id}  sha256 {report.sha256}")
    for check in report.checks:
        print(f"{'PASS' if check.passed else 'FAIL'}  {check.name}: {check.detail}")
    print("gate passed" if report.passed else "gate FAILED: publication is blocked")
    for check in report.checks:
        if not check.blocking and not check.passed:
            print(f"WARNING: {check.name} failed; the page will list it as not delivered")
    return 0 if report.passed else 1


def _publish(args: argparse.Namespace) -> int:
    """Gate the edition; if it passes, write its public files once and point `latest` at the newest."""
    import shutil
    import uuid

    from cfp.common.timeutil import utc_now
    from cfp.release.edition import canonical
    from cfp.release.gate import SENSITIVITY
    from cfp.release.page import render
    from cfp.release.sensitivity import latest_file
    from cfp.store.lake import Lake

    report = _gate_report(args, args.edition)
    if report is None:
        return 1
    if not report.passed:
        failed = ", ".join(check.name for check in report.checks if not check.passed)
        print(f"refused: the gate failed ({failed}); nothing is published", file=sys.stderr)
        return 1
    lake = Lake(args.lake)
    source = lake.root / "editions" / args.edition
    body = (source / "edition.json").read_bytes()
    if hashlib.sha256(body).hexdigest() != report.sha256:
        print("refused: the edition changed after the gate read it; nothing is published", file=sys.stderr)
        return 1
    doc = json.loads(body)
    root = Path(args.site) / "open-ranking"
    target = root / args.edition
    if (target / "edition.json").is_file():
        if (target / "edition.json").read_bytes() != body:
            print(f"refused: {target} already holds different bytes for this edition", file=sys.stderr)
            return 1
        print(f"{args.edition} is already published at {target}; its files are left as they are")
    else:
        names = dict(lake.as_of("teams", utc_now(), "replay").frame.select("team_id", "name").iter_rows())
        files = {
            "edition.json": body,
            "games.jsonl": (source / "games.jsonl").read_bytes(),
            "gate.json": canonical(report.document()),
        }
        # sensitivity is shown only if the file is there and the gate's check of it passed; nothing about it
        # may stop the edition's own page
        page = None
        checked = [check for check in report.checks if check.name == SENSITIVITY]
        if checked and checked[0].passed:
            try:
                path = latest_file(lake.root / "sensitivity", args.edition)
                written = path.read_bytes() if path else b""
                measured = json.loads(written)
                if measured.get("edition_sha256") != report.sha256:
                    raise ValueError("it names a different edition")
                page = render(doc, names, report.document(), report.sha256, sensitivity=measured)
                files["sensitivity.json"] = written
            except Exception as error:
                print(f"WARNING: the sensitivity section is left out: {type(error).__name__}: {error}")
                page = None
        elif not checked:
            print(
                "WARNING: no sensitivity file is written for this edition. The page lists it as not "
                "delivered, and a published page is not rewritten."
            )
        if page is None:
            page = render(doc, names, report.document(), report.sha256)
        files["index.html"] = page.encode()
        staging = root / f".staging-{uuid.uuid4().hex}"
        staging.mkdir(parents=True)
        for name, payload in files.items():
            (staging / name).write_bytes(payload)
        staging.rename(target)  # the folder appears complete or not at all
        print(f"published {args.edition} to {target}")
    latest = root / "latest"
    newest, why = True, ""
    if (latest / "edition.json").is_file():
        shown = json.loads((latest / "edition.json").read_bytes())
        if shown["mode"] == "live" and doc["mode"] != "live":
            newest, why = False, "a replay edition never replaces a live one"
        elif (doc["cutoff_utc"], doc["revision"]) < (shown["cutoff_utc"], shown["revision"]):
            newest, why = False, f"{shown['edition_id']} is newer"
    if newest:
        fresh, old = root / f".latest-{uuid.uuid4().hex}", root / f".old-{uuid.uuid4().hex}"
        shutil.copytree(target, fresh)
        if latest.exists():
            latest.rename(old)
        fresh.rename(latest)  # whole-folder swap: latest never mixes two editions' files
        if old.exists():
            shutil.rmtree(old)
    print("latest updated" if newest else f"latest left as it is: {why}")
    print(f"sha256 {report.sha256}")
    return 0


def _gap(args: argparse.Namespace, clock: Callable[[], datetime] | None = None) -> int:
    """Build the Committee Gap report for one release and write it once."""
    from datetime import UTC

    from cfp.gap import report
    from cfp.release.edition import EditionExists, write_edition
    from cfp.store.lake import Lake

    clock = clock or (lambda: datetime.now(UTC))
    lake = Lake(args.lake, clock=clock)
    now = clock()
    try:
        inputs = report.load_inputs(lake, Path(args.data), args.release, now=now, mode=args.mode)
        if now < inputs.reveal:
            raise report.GapRefused(
                f"{args.release} is revealed at {inputs.reveal.isoformat()}: no gap before then"
            )
        built = report.build_gap(inputs, revision=args.revision, code_hash=_code_hash())
    except report.GapRefused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    folder = lake.root / "gaps"
    superseded = built.doc["supersedes"]
    if superseded and not (folder / superseded).is_dir():
        print(
            f"refused: revision {args.revision} would supersede {superseded}, which does not exist",
            file=sys.stderr,
        )
        return 1
    receipt = {"gap_id": built.gap_id, "sha256": built.sha256, "built_utc": now.isoformat()}
    try:
        write_edition(folder, built.gap_id, built.body, receipt, name="gap.json")
    except EditionExists:
        print(f"report {built.gap_id} already exists; use --revision for a correction", file=sys.stderr)
        return EXIT_EXISTS
    doc = built.doc
    print(f"{built.gap_id}  sha256 {built.sha256}")
    said = doc["forecast_edition"]["edition_id"] if doc["forecast_edition"] else "none issued"
    print(f"Open Ranking {doc['open_edition']['edition_id']} | forecast {said}")
    total = doc["aggregation"]
    mean = "none" if total["mean_abs_lift_shared"] is None else f"{total['mean_abs_lift_shared']:.2f}"
    print(f"{total['shared']} teams on both lists; mean lift size {mean} places")
    print("largest lifts (open rank, forecast median, committee rank):")
    ranked = [r for r in doc["teams"] if r["lift"] is not None]
    for row in sorted(ranked, key=lambda r: -abs(r["lift"]))[:8]:
        print(
            f"  {row['name']:22s} open {row['open_rank']:3d} | forecast {row['forecast_median']!s:>10s}"
            f" | committee {row['actual_rank']:2d} | lift {row['lift']:+d}"
        )
    state = "provisional" if doc["consequences"]["provisional"] else "final"
    print(f"bid, bye and host changes ({state}): {len(doc['consequences']['flags'])}")
    for flag in doc["consequences"]["flags"]:
        was, now_ = ("yes" if flag[k] else "no" for k in ("open", "committee"))
        print(f"  {flag['name']:22s} {flag['change']:4s} Open Ranking {was}, committee {now_}")
    return 0


def _calibrate(args: argparse.Namespace) -> int:
    from datetime import UTC

    from cfp.open_ranking import RULE_VERSION_ID
    from cfp.open_ranking.calibration import DEFAULT_GRID, FIRST_WEEK, report, search, venue_only
    from cfp.open_ranking.frozen import FrozenError, write_frozen
    from cfp.snapshot.build import build_snapshot
    from cfp.snapshot.data import load_forfeits, load_title_games, load_unplayed
    from cfp.store.lake import Lake

    data, lake = Path(args.data), Lake(args.lake)
    years = list(range(args.first_training_season, args.season))
    if len(years) < 3:
        print("refused: calibration needs at least three earlier seasons", file=sys.stderr)
        return 1
    titles = load_title_games(data / "title_games.csv")
    forfeits = load_forfeits(data / "forfeits.csv")
    unplayed = load_unplayed(data / "unplayed_games.csv")
    games, hashes = {}, {}
    for year in years:  # each finished season as it stood on 1 Feb of the next year
        view = lake.open_ranking_view(datetime(year + 1, 2, 1, 5, 0, tzinfo=UTC), "replay")
        snapshot = build_snapshot(view, year, title_games=titles, forfeits=forfeits, unplayed=unplayed)
        games[year], hashes[str(year)] = snapshot.games, snapshot.snapshot_hash
    found = search(games, DEFAULT_GRID, FIRST_WEEK)
    choice = found.choose(years)
    flat_ll, flat_brier = venue_only(found.predictions(choice.params, years))
    rolling = report(found, years[3:])
    print(
        f"calibration for {args.season} on {years[0]}-{years[-1]}, games from week {FIRST_WEEK}, n={choice.n}"
    )
    print(f"  lambda_c={choice.params.lambda_c}  lambda_u={choice.params.lambda_u}  t={choice.t}")
    print(f"  log loss {choice.log_loss:.4f} (venue only {flat_ll:.4f})")
    print(f"  Brier {choice.brier:.4f} (venue only {flat_brier:.4f})")
    if choice.at_grid_edge:
        print(f"  WARNING: on the edge of the grid: {', '.join(choice.at_grid_edge)}")
    print("  out of sample (parameters chosen on earlier seasons only):")
    for row in rolling["rolling"]:
        print(
            f"    {row['season']}: n={row['n']} log loss {row['log_loss']:.4f} "
            f"(venue only {row['venue_only_log_loss']:.4f}) t={row['t']}"
        )
    print("  reliability, out of sample (predicted -> observed home win rate):")
    for row in rolling["reliability"]:
        if row["n"]:
            print(f"    {row['bin']}: n={row['n']} {row['mean_predicted']:.3f} -> {row['home_win_rate']:.3f}")
    if args.kind != "freeze":
        return 0
    if choice.at_grid_edge:
        print("refused: the chosen point is on the edge of the grid; widen the grid first", file=sys.stderr)
        return 1

    def tidy(value: object) -> object:
        return round(value, 6) if isinstance(value, float) else value

    document = {
        "season": args.season,
        "status": "provisional",
        "rule_version_id": RULE_VERSION_ID,
        "lambda_c": choice.params.lambda_c,
        "lambda_u": choice.params.lambda_u,
        "t": choice.t,
        "cap": choice.params.cap,
        "independent_penalty": choice.params.independent_penalty,
        "objective": "pooled log loss of rolling pregame predictions of FBS-v-FBS results",
        "inputs_used": "game results only; no committee ranking, poll or betting line",
        "trained_on": years,
        "first_week": FIRST_WEEK,
        "n_games": choice.n,
        "log_loss": tidy(choice.log_loss),
        "brier": tidy(choice.brier),
        "venue_only_log_loss": tidy(flat_ll),
        "venue_only_brier": tidy(flat_brier),
        "grid": {"lambda_c": DEFAULT_GRID.lambda_c, "lambda_u": DEFAULT_GRID.lambda_u, "t": DEFAULT_GRID.t},
        "out_of_sample": [{k: tidy(v) for k, v in row.items()} for row in rolling["rolling"]],
        "reliability": [{k: tidy(v) for k, v in row.items()} for row in rolling["reliability"]],
        "snapshot_hashes": hashes,
        "code_hash": _code_hash(),
        "not_done": ["closing-line comparison", "leave-one-game-out diagnostic", "public adoption review"],
    }
    try:
        path, digest = write_frozen(args.frozen, args.season, document)
    except FrozenError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(f"frozen: {path}  sha256 {digest}")
    return 0


def _snapshot(args: argparse.Namespace) -> int:
    from datetime import UTC, datetime

    import polars as pl

    from cfp.snapshot.build import build_snapshot
    from cfp.snapshot.data import load_forfeits, load_title_games, load_unplayed
    from cfp.store.lake import Lake

    cutoff = datetime.fromisoformat(args.cutoff)
    if cutoff.tzinfo is None:
        raise SystemExit("--cutoff needs a UTC offset")
    data = Path(args.data)
    view = Lake(args.lake).open_ranking_view(cutoff.astimezone(UTC), args.mode)
    result = build_snapshot(
        view,
        args.season,
        title_games=load_title_games(data / "title_games.csv"),
        forfeits=load_forfeits(data / "forfeits.csv"),
        unplayed=load_unplayed(data / "unplayed_games.csv"),
    )
    games = result.games
    print(f"snapshot {args.season} at {result.cutoff.isoformat()} ({result.mode}): {games.height} games")
    print(f"  ordinary FBS: {games['ordinary_fbs'].sum()}  title: {games['title_game'].sum()}", end="")
    latest = games.select(pl.col("start_utc").max().dt.strftime("%Y-%m-%dT%H:%MZ")).item()
    print(f"  forfeits: {games['forfeit'].sum()}  latest kickoff: {latest}")
    for reason, count in result.omissions.group_by("reason").len().sort("reason").iter_rows():
        print(f"  omitted {reason}: {count}")
    print(f"  hash {result.snapshot_hash}")
    return 0


def _markets(args: argparse.Namespace) -> int:
    from cfp.ingest.run import public_fetcher
    from cfp.markets.snapshot import (
        KALSHI,
        POLYMARKET_CLOB,
        POLYMARKET_GAMMA,
        Venues,
        history,
        load_events,
        snapshot,
    )
    from cfp.store.lake import Lake

    lake, data = Lake(args.lake), Path(args.data)
    if args.kind in ("contest", "coverage"):
        return _markets_contest(args)
    venues = Venues(
        kalshi=public_fetcher(lake, "kalshi", KALSHI, rate=8.0),
        gamma=public_fetcher(lake, "polymarket_gamma", POLYMARKET_GAMMA, rate=4.0),
        clob=public_fetcher(lake, "polymarket_clob", POLYMARKET_CLOB, rate=8.0),
    )
    events = load_events(data / "market_events.csv")
    if args.kind == "settlement":
        from cfp.markets.archive import capture_settlements

        if not args.john_said_run:
            print(
                "refused: the settlement capture runs only on John's word (--john-said-run)", file=sys.stderr
            )
            return 1

        print(f"settled listings archived: {capture_settlements(venues, events)}")
        return 0
    if args.kind == "snapshot":
        report = snapshot(lake, venues, events, data, depth=not args.no_depth)
        print(
            f"catalogue new={report.catalogue_new} changed={report.catalogue_changed}; quotes {report.quotes}"
        )
    else:
        report = history(lake, venues, events, args.hours)
        print(f"history rows: {report.quotes}")
    if report.unmapped:
        print(f"no team for {len(report.unmapped)} names: {sorted(report.unmapped)}")
    if report.closed:
        print(f"listed events whose contracts have all settled (not an error): {report.closed}")
    if report.empty:
        print(f"listed events that returned no contract: {report.empty}")
    return 0 if report.clean else 1


def _markets_contest(args: argparse.Namespace) -> int:
    """The contest report and the coverage counts. Neither reaches a venue."""
    from cfp.common.timeutil import require_utc, utc_now
    from cfp.ingest.errors import SourceError
    from cfp.markets import archive
    from cfp.markets.outcomes import BracketError, NotSelectionDay
    from cfp.markets.prereg import NOT_RUN
    from cfp.markets.report import summary
    from cfp.markets.snapshot import load_events
    from cfp.release.edition import canonical
    from cfp.store.lake import Lake

    lake, data = Lake(args.lake), Path(args.data)
    if args.kind == "coverage":
        try:
            cutoff = require_utc(datetime.fromisoformat(args.cutoff), "--cutoff")
        except ValueError as error:
            print(f"refused: {error}", file=sys.stderr)
            return 1
        events = load_events(data / "market_events.csv")
        found = archive.coverage_report(lake, cutoff, events, Path(args.prereg).read_text())
        print(f"coverage at {cutoff.isoformat()}: counts only; no score is computed")
        print(
            f"  appendix contracts {found['appendix_contracts']}; listings archived by the cutoff "
            f"{found['listings_archived_by_the_cutoff']}"
        )
        for name, row in found["coverage"].items():
            print(f"  {name}: " + "; ".join(f"{k} {v}" for k, v in row.items()))
        print("rows by qualifying venue (a team and event with an appendix contract at either venue)")
        for name, row in found["rows_by_qualifying_venue"].items():
            print(f"  {name}: " + "; ".join(f"{k} {v}" for k, v in row.items()))
        print("the capture behind each venue's last books")
        for venue, held in found["last_books"].items():
            low, high = held["minutes_before_cutoff"]
            print(
                f"  {venue}: {held['contracts_with_a_book']} contracts; listing at {held['listing_utc']}; "
                f"books {low} to {high} minutes before the cutoff"
            )
        print("rules text in each book's own capture")
        for venue, states in found["rules_text_in_the_book_s_capture"].items():
            print(f"  {venue}: " + "; ".join(f"{k} {v}" for k, v in states.items()))
        for odd in found["rules_text_not_matching"]:
            print(f"    {odd['venue']} {odd['ticker']}: {odd['state']}")
        for c in found["rules_text_seen_to_differ"]:
            print(
                f"  differs: {c['venue']} {c['contract']}: last the same {c['last_same_utc']}; first seen "
                f"to differ {c['first_seen_utc']}"
            )
        extra = found["contracts_not_in_the_appendix"]
        print(
            f"listed by a venue but not in the appendix, left out: {len(extra)}"
            + (f" ({', '.join(extra)})" if extra else "")
        )
        return 0
    out = Path(args.out).resolve()
    if any(part in ("lake", "frozen") for part in out.parts):
        print("refused: --out must be outside the store and the frozen parameters", file=sys.stderr)
        return 1
    token, note_token = Path(args.token), Path(args.clarifications_token)
    try:
        now = require_utc(datetime.fromisoformat(args.as_of), "--as-of") if args.as_of else utc_now()
        report = archive.contest_report(
            lake,
            data,
            season=args.season,
            prereg_text=Path(args.prereg).read_bytes(),
            token=token.read_bytes() if token.is_file() else None,
            events=load_events(data / "market_events.csv"),
            now=now,
            clarifications_text=Path(args.clarifications).read_bytes(),
            clarifications_token=note_token.read_bytes() if note_token.is_file() else None,
        )
    except (BracketError, NotSelectionDay, SourceError, ValueError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    out.mkdir(parents=True, exist_ok=True)
    (out / "contest_report.json").write_bytes(canonical(report))
    text = summary(report)
    (out / "contest_summary.txt").write_text(text)
    print(text, end="")
    print(f"written: {out / 'contest_report.json'}")
    return 1 if report["status"] == NOT_RUN else 0


def _identity_build(args: argparse.Namespace) -> int:
    from cfp.common.env import load_env
    from cfp.common.timeutil import utc_now
    from cfp.identity.run import build_identity
    from cfp.ingest.cfbd import Cfbd
    from cfp.ingest.run import ESPN, LIVE_SEASON, public_fetcher
    from cfp.store.lake import Lake

    load_env()
    lake = Lake(args.lake)
    cfbd = Cfbd.from_env(lake, utc_now())
    espn = public_fetcher(lake, "espn", ESPN).get("/teams", {"limit": 1000, "groups": 80}, reuse=True)
    seasons = list(range(FIRST_SEASON, LIVE_SEASON + 1))
    report = build_identity(lake, cfbd, Path(args.data), seasons, espn)
    for result in report.results:
        if result.new or result.corrected:
            print(f"  {result.table}: new={result.new} corrected={result.corrected}")
    for line in report.unconfirmed_espn:
        print(f"  ESPN id not confirmed, left empty: {line}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
    elif args.command == "ingest" and args.kind == "releases":
        return _ingest_releases(args)
    elif args.command == "ingest" and args.kind == "odds":
        return _ingest_odds(args)
    elif args.command == "ingest" and args.kind == "ap-others":
        return _ingest_ap_others(args)
    elif args.command == "forecast" and args.kind == "fit-calibration":
        return _forecast_fit_calibration(args)
    elif args.command == "forecast" and args.kind == "fit-noise":
        return _forecast_fit_noise(args)
    elif args.command == "forecast" and args.kind == "adopt-weekly-model":
        return _forecast_adopt_weekly_model(args)
    elif args.command == "forecast" and args.kind == "draw":
        return _forecast_draw(args)
    elif args.command == "forecast" and args.kind == "title-week":
        return _forecast_title_week(args)
    elif args.command == "forecast" and args.kind == "pairings":
        return _forecast_pairings(args)
    elif args.command == "forecast" and args.kind == "due":
        return _forecast_due(args)
    elif args.command == "forecast" and args.kind == "issue":
        return _forecast_issue(args)
    elif args.command == "ingest" and args.kind == "cfbd":
        return _ingest_cfbd(args)
    elif args.command == "open-ranking" and args.kind == "sensitivity":
        return _open_ranking_sensitivity(args)
    elif args.command == "open-ranking":
        return _open_ranking_build(args)
    elif args.command == "score":
        return _score(args)
    elif args.command == "score-replay":
        return _score_replay(args)
    elif args.command == "gate":
        return _gate(args)
    elif args.command == "publish":
        return _publish(args)
    elif args.command == "gap":
        return _gap(args)
    elif args.command == "calibrate":
        return _calibrate(args)
    elif args.command == "snapshot":
        return _snapshot(args)
    elif args.command == "markets":
        return _markets(args)
    elif args.command == "identity":
        return _identity_build(args)
    elif args.command == "budget":
        path = Path(args.lake) / "budget.json"
        print(json.dumps(json.loads(path.read_text()) if path.is_file() else {}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
