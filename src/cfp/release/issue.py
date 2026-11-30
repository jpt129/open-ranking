"""Build one weekly forecast issue at its cutoff (SC-02, SC-03; P23).

Every table is read through as_of at the cutoff. A live issue must be run between its cutoff and the reveal;
a replay is never a prospective forecast. The document carries no wall-clock time.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl

from cfp.common.hashing import sha256_hex
from cfp.common.timeutil import require_utc
from cfp.forecast.baselines import FINAL_LAG, ap_order, baseline1, baseline2, initial_order, losses_since
from cfp.forecast.calibration import CUT as CALIBRATED_CUTS
from cfp.forecast.calibration import Calibration
from cfp.forecast.cutoffs import ET, ISSUES, issue_time
from cfp.forecast.designations import Designations, designated_for, needs_designation
from cfp.forecast.final_field import FieldError, Setup, field_today
from cfp.forecast.noise_params import MODEL, Noise, NoiseError, release_kind
from cfp.forecast.observations import (
    RANKED,
    ObservationError,
    fbs_field,
    label_leaked,
    open_points_feature,
    strength_estimator,
)
from cfp.forecast.pairings import PairingError, resolve_pairings
from cfp.forecast.pl import (
    BUBBLE_WIDTH,
    Ints,
    bubble_places,
    pairwise_counts,
    published_probability,
    rank_frequencies,
    rank_summary,
    sample_orders,
)
from cfp.forecast.weekly_model import KIND as MODEL_KIND
from cfp.forecast.weekly_model import ROLE as MODEL_ROLE
from cfp.forecast.weekly_model import UNCHANGED, WeeklyModel
from cfp.ingest.public_time import tuesday_after
from cfp.open_ranking.band import BandError
from cfp.open_ranking.frozen import Frozen
from cfp.open_ranking.ledger import LedgerError
from cfp.open_ranking.strength import StrengthError
from cfp.release.edition import canonical, input_id
from cfp.release.field import build_field
from cfp.rules.engine import RulesError, load_rules
from cfp.snapshot.build import SnapshotBlocked
from cfp.store.lake import Lake
from cfp.store.types import Mode

PRODUCT = "shadow_committee_weekly"
RULE_VERSION = "sc-baselines-1"
STALE_WINDOW = timedelta(days=7)
TABLES = ("teams", "membership", "eligibility", "committee_releases", "polls", "games")
PATHS = 10_000  # sampled orders per public forecast (SC-05)
# Measured leave-one-season-out on the 2014-2025 weekly releases (docs/DECISIONS.md, 25 Nov 2026).
CALIBRATION_NOTES = (
    "The path counts show sampling precision, not model error.",
    "P(top 25) is too confident near the ends: on 2014-2025, forecasts near 0.95 came in near 0.77, "
    "forecasts near 0.998 near 0.93, and forecasts near 0.002 near 0.02.",
    "P(rank at most 4 or 12) errs the other way: the committee moves its top teams less than one "
    "temperature allows, so middling probabilities there understate the favourite.",
    "The main cause is the fixed five-place drop for a loss; ranked teams that lose usually fall further.",
)
CUTS = (4, 8, 12, 25)  # bye, first-round host, field size by rank alone, the published list


class IssueRefused(RuntimeError):
    """The issue cannot be built: wrong time, or a required input is missing."""


class TooEarly(IssueRefused):
    """The cutoff has not passed yet; the same command will work once it has."""


class Unresolved(IssueRefused):
    """Games that should be final by the cutoff are still listed as scheduled: results look stale."""


@dataclass(frozen=True)
class Issue:
    edition_id: str
    doc: dict[str, Any]
    body: bytes
    sha256: str
    cutoff: datetime
    reveal: datetime


def _calibrate(
    maps: Calibration | None, season: int, issue: str, kind: str, rows: Sequence[dict[str, Any]]
) -> dict[str, Any] | None:
    """Add the labelled calibrated column to Baseline 2's rows where a verified map exists.

    The maps are fitted on weekly releases, so an opening or final forecast gets none. The raw values are
    never changed.
    """
    if maps is None:
        return None
    if maps.season != season:
        raise ValueError(f"the calibration maps are for {maps.season}, not {season}")
    block: dict[str, Any] = {
        "sha256": maps.sha256,
        "label": maps.document["label"],
        "trained_on": list(maps.document["trained_on"]),
        "criterion": maps.document["verification"]["criterion"],
    }
    fitted_on = str(maps.document["fitted_on_kind"])
    low, high = (float(v) for v in maps.document.get("bounds_near_rank", (0.0, 1.0)))
    if kind != fitted_on:
        return block | {
            "published": [],
            "left_out": f"the maps are fitted on {fitted_on} releases only; this issue forecasts "
            f"the {kind} release, so only the raw column is published",
        }
    left_out: dict[str, str] = {}
    columns: dict[str, dict[str, float]] = {}  # quantity -> team -> calibrated value
    for quantity, cut in CALIBRATED_CUTS.items():
        if not maps.verified(issue, quantity):
            cell = maps.document["verification"]["cells"].get(issue, {}).get(quantity, {})
            why = "its map did not pass the leave-one-season-out check"
            if cell.get("near_in_bounds") is False:
                seen = cell["near_values"]
                why = (
                    f"its map failed the pass rule: held-out values for teams within "
                    f"{maps.document['near_width']} places of the rank ran from {seen['min']:.4f} to "
                    f"{seen['max']:.4f}, outside {low}-{high}"
                )
            left_out[quantity] = f"{why}; raw only"
            continue
        values: dict[str, float] = {}
        outside: list[str] = []
        for row in rows:
            place = int(row["initial"])
            if not maps.covers(quantity, place):
                continue
            raw = row["p_top25"] if quantity == "top25" else row["p_rank_at_most"][str(cut)]
            values[str(row["team_id"])] = maps.value(issue, quantity, raw)
            if maps.near(quantity, place) and not low <= values[str(row["team_id"])] <= high:
                outside.append(str(row["team_id"]))
        if outside:
            left_out[quantity] = (
                f"a value for a team within {maps.document['near_width']} places of the rank fell outside "
                f"{low}-{high} ({', '.join(outside)}); raw only"
            )
            continue
        columns[quantity] = values
    for row in rows:
        team = str(row["team_id"])
        column: dict[str, Any] = {}
        if team in columns.get("top25", {}):
            column["p_top25"] = columns["top25"][team]
        column["p_rank_at_most"] = {
            str(CALIBRATED_CUTS[q]): columns[q][team] for q in columns if q != "top25" and team in columns[q]
        }
        row["calibrated"] = column
    return block | {
        "published": list(columns),
        "left_out": left_out or None,
        "scores": {
            q: {k: maps.document["verification"]["cells"][issue][q][k] for k in ("before", "after")}
            for q in columns
        },
        "notes": [
            "Each value is mapped on its own, so the calibrated column need not add up to 25 teams.",
            "P(top 25) uses a step map of the raw value: teams with nearby raw values can share one "
            "calibrated value, and a small change in the raw value can cross a step. Its lowest and highest "
            "steps pool every past forecast in which the event never, or always, happened.",
            "P(rank at most 4 or 12) uses a smooth map fitted on teams within ten places of that rank in "
            "the prior release, and is published only for those teams.",
        ],
    }


def _bubble_pairs(
    season: int, rows: Sequence[Mapping[str, Any]], membership: pl.DataFrame, orders: Ints
) -> tuple[dict[str, Any] | None, str | None]:
    """Pairwise probabilities for the bubble (SC-05), or the reason there are none.

    The bubble is fixed before sampling (VT-12): teams within five places, in Baseline 2's order, of the
    last at-large team in the field as it would stand today under the season's rules.
    """
    order = [str(row["team_id"]) for row in rows]
    members: dict[str, str] = dict(
        membership.sort("valid_from").select("team_id", "conference_id").drop_nulls().iter_rows()
    )
    eligible = {str(row["team_id"]): bool(row["cfp_eligible"]) for row in rows}
    try:
        today = field_today(
            Setup(season, order, members, eligible, {}, {}, {}, {}, frozenset()), load_rules(season)
        )
    except (FieldError, RulesError) as error:
        return None, f"{type(error).__name__}: {error}"
    at_large = [e.team_id for e in today.entries if e.qualifier and e.route in ("at_large", "top_four")]
    if not at_large:
        return None, "the field today has no at-large team"
    last = max(order.index(team) for team in at_large)
    places = bubble_places(last, len(order))
    ahead = pairwise_counts(orders, places)
    paths = int(orders.shape[0])
    return {
        "definition": f"teams within {BUBBLE_WIDTH} Baseline 2 places of the last at-large team in the "
        "field as it stands today",
        "last_at_large": order[last],
        "last_at_large_place": last + 1,
        "stand_ins": dict(sorted(today.stand_ins.items())),
        "teams": [order[place] for place in places],
        "ahead_paths": [[int(c) for c in line] for line in ahead],
        "p_ahead": [
            [None if i == j else published_probability(int(c), paths) for j, c in enumerate(line)]
            for i, line in enumerate(ahead)
        ],
        "reading": "row team ranked ahead of column team",
    }, None


def _calibrate_named(
    model: WeeklyModel, season: int, issue: str, release: str, rows: Sequence[dict[str, Any]]
) -> dict[str, Any] | None:
    """The model's own maps on the model's own rows; Baseline 2's rows are never passed here."""
    return _calibrate(model.calibration, season, issue, release, rows)


def _model_is_input(model: WeeklyModel, cutoff: datetime, mode: str) -> bool:
    """A file written after a live cutoff is no input of that issue; the block says why it is left out."""
    try:
        return not (mode == "live" and model.adopted > cutoff)
    except Exception:  # a hand-made object with no date: the block reports the fault
        return True


def _named_model_or_reason(model: WeeklyModel, **inputs: Any) -> dict[str, Any]:
    """The named model's block, or why it is left out. Like the field section, a fault here must not
    cost the weekly forecast its deadline: Baseline 2 and the rest of the edition do not depend on it."""
    try:
        block = _named_model(model, **inputs)
        canonical(block)  # a block the edition could not be written with is a fault of the block
        return block
    except Exception as error:
        return {
            "applies": False,
            "error": f"{type(error).__name__}: {error}",
            "role": MODEL_ROLE,
            "params_sha256": model.sha256,
            "unchanged": UNCHANGED,
        }


def _named_model(
    model: WeeklyModel,
    *,
    season: int,
    issue: str,
    release: str,
    stem: str,
    start: Sequence[str],
    losses: Mapping[str, int],
    names: Mapping[str, str],
    votes_missing: bool,
    cutoff: datetime,
    mode: str,
) -> dict[str, Any]:
    """The named weekly model's block (SC-06): Baseline 2's starting order with the model's own penalty
    and temperature. Built from the same starting order and losses as Baseline 2, and read by nothing."""
    block: dict[str, Any] = {
        "name": model.name,
        "model_version": model.version,
        "role": MODEL_ROLE,
        "label": model.label,
        "params_sha256": model.sha256,
        "sources": dict(model.document["sources"]),
        "trained_on": list(model.document["trained_on"]),
        "kind": release,
        "unchanged": UNCHANGED,
    }
    if release != MODEL_KIND:
        return block | {
            "applies": False,
            "reason": f"the model is for weekly releases; this issue forecasts the {release} release",
        }
    late = model.adopted > cutoff
    if late and mode == "live":  # parameters written after the cutoff cannot be this issue's forecast
        return block | {
            "applies": False,
            "reason": f"the model was adopted at {model.adopted.isoformat()}, after this issue's cutoff",
        }
    if late:
        block["adopted_after_cutoff"] = True
    if votes_missing:
        block["caution"] = (
            "outside its fit: the temperature was fitted with the AP votes outside the top 25 present, "
            "and they are missing from this issue"
        )
    penalty, tau = model.penalty(issue), model.tau(issue)
    seed = int(sha256_hex(f"rank-noise|{stem}|named-model".encode())[:12], 16)
    placed = baseline2(start, losses, penalty)
    counts = rank_frequencies(sample_orders(len(placed), tau, PATHS, seed=seed), RANKED)
    rows: list[dict[str, Any]] = [
        {
            "team_id": p.team_id,
            "name": names[p.team_id],
            "position": p.position,
            "initial": p.initial,
            "losses": p.losses,
            "adjusted": p.adjusted,
        }
        | rank_summary([int(c) for c in counts[place]], PATHS, CUTS, RANKED)
        for place, p in enumerate(placed)
    ]
    return block | {
        "applies": True,
        "places_per_loss": penalty,
        "tau": tau,
        "paths": PATHS,
        "seed": seed,
        # the model was fitted on past issues that had these votes; say so when this one does not
        "ap_votes_outside_25_present": not votes_missing,
        "top25": [row["team_id"] for row in rows[:RANKED]],
        "calibration": _calibrate_named(model, season, issue, release, rows),
        "rows": rows,
    }


def build_issue(
    lake: Lake,
    *,
    season: int,
    issue: str,
    reveal: datetime,
    reveals: Sequence[datetime],
    mode: Mode,
    now: datetime,
    code_hash: str,
    draw: Mapping[str, int],
    revision: int = 1,
    dry_run: bool = False,
    allow_unresolved: bool = False,
    frozen: Frozen | None = None,
    lists: Mapping[str, Any] | None = None,
    open_points_note: str | None = None,
    noise: Noise | None = None,
    designations: Designations | None = None,
    pairing_files: tuple[Path, Path] | None = None,
    calibration: Calibration | None = None,
    weekly_model: WeeklyModel | None = None,
) -> Issue:
    """The forecast for the committee release revealed at `reveal`, from inputs public at the issue cutoff.

    `reveals` is the season's sourced reveal schedule; it says which release is being forecast and which
    earlier release must already be in the store.

    A live issue is refused when a game involving an FBS team should be final by the cutoff (kickoff plus
    4.5 hours, within the last week) and is still listed as scheduled, because that means results were not
    ingested. `allow_unresolved` issues anyway and lists those games in the document. A dry run (frozen
    clock) and a replay carry their own edition IDs and are never eligible for prospective scoring.

    With `frozen` parameters and the hand-kept `lists`, open points are built at the cutoff (SC-04a) and
    break ties among teams level on AP standing. If that build cannot be made, the issue still goes out:
    open points are listed as a missing input and the reason is in `open_points_error`.

    `weekly_model` is a setting (SC-06). Without it the edition is what it always was. With it, a named
    model is published beside Baseline 2 for weekly releases; nothing else in the edition reads it.
    """
    if weekly_model is not None and weekly_model.season != season:
        raise ValueError(f"the weekly model is for {weekly_model.season}, not {season}")
    if noise is not None and noise.season != season:
        raise ValueError(f"the rank-noise parameters are for {noise.season}, not {season}")
    if revision < 1:
        raise IssueRefused(f"revision must be 1 or more; got {revision}")
    if mode == "live" and not dry_run and (code_hash == "unknown" or code_hash.endswith("-dirty")):
        raise IssueRefused(f"refused: a live issue needs committed code; the code hash is {code_hash!r}")
    reveal, now = require_utc(reveal, "reveal"), require_utc(now, "now")
    schedule = sorted(require_utc(r, "reveals") for r in reveals)
    if reveal not in schedule:
        raise IssueRefused(f"{reveal.isoformat()} is not a scheduled reveal for {season}")
    cutoff = issue_time(issue, reveal)
    if mode == "live":
        if now >= reveal:
            raise IssueRefused(f"refused: it is {now.isoformat()}, after the reveal at {reveal.isoformat()}")
        if now < cutoff:
            raise TooEarly(f"refused: it is {now.isoformat()}, before the cutoff at {cutoff.isoformat()}")
    elif mode != "replay":
        raise IssueRefused(f"an issue is built in live or replay mode; got {mode!r}")

    read = {name: lake.as_of(name, cutoff, mode, season=season).frame for name in TABLES}
    names: dict[str, str] = dict(read["teams"].select("team_id", "name").iter_rows())
    try:
        field = fbs_field(read["membership"], read["eligibility"], season, cutoff.astimezone(ET).date())
    except ObservationError as error:
        raise IssueRefused(str(error)) from error
    teams: list[str] = field["team_id"].to_list()
    eligible: dict[str, bool] = dict(field.iter_rows())
    if not teams:
        raise IssueRefused(f"no FBS teams are on record for {season} at the cutoff")
    missing = [] if noise is not None else ["rank_noise_temperature"]
    feature = None
    feature_error: str | None = open_points_note  # why the caller could not supply parameters or lists
    if frozen is not None and lists is not None:
        try:
            feature = open_points_feature(lake.open_ranking_view(cutoff, mode), season, frozen, lists)
        except (SnapshotBlocked, LedgerError, BandError, StrengthError) as error:
            feature_error = f"{type(error).__name__}: {error}"  # the data cannot support a ledger yet
        except Exception as error:  # a fault in the feature build must not cost the forecast its deadline
            feature_error = f"unexpected {type(error).__name__}: {error}"
    if feature is None:
        missing.insert(0, "open_points")
    open_points = feature.points if feature is not None else None

    releases = read["committee_releases"]
    leaked = label_leaked(releases, reveal)
    earlier = [r for r in schedule if r < reveal]
    prior: list[str] | None = None
    anchor: dict[str, Any]
    ap = read["polls"].filter(pl.col("poll") == "ap")
    if ap.height == 0:
        raise IssueRefused("no AP poll is public at the cutoff")
    ap_week = ap_order(ap)[0][0]
    if not ap.filter((pl.col("week") == ap_week) & pl.col("others_votes")).height:
        # Disclosed, not fatal: teams outside the AP top 25 then fall to the draw (`cfp ingest ap-others`).
        missing.append("ap_votes_outside_25")
    games = read["games"]
    involved = pl.col("home_id").is_in(teams) | pl.col("away_id").is_in(teams)
    overdue = games.filter(
        involved
        & (pl.col("status") == "scheduled")
        & (pl.col("start_utc") + FINAL_LAG <= cutoff)
        & (pl.col("start_utc") >= cutoff - STALE_WINDOW)
    )
    unresolved: list[str] = sorted(overdue["game_id"].to_list())
    if unresolved and mode == "live" and not allow_unresolved:
        raise Unresolved(
            f"refused: {len(unresolved)} games should be final by the cutoff and are still scheduled "
            f"(first: {unresolved[0]}); ingest results, or pass --allow-unresolved to issue and disclose"
        )
    finals = games.filter((pl.col("status") == "final") & (pl.col("season_type") == "regular"))
    expected_ap = [
        int(week) + 1
        for week, start in finals.select("week", "start_utc").drop_nulls().iter_rows()
        if tuesday_after(start + FINAL_LAG) <= cutoff
    ]
    if expected_ap and ap_week < max(expected_ap):
        missing.append("latest_ap_poll")
    named = None
    try:
        if earlier:
            release_id = f"cfp-{season}-{len(earlier):02d}"
            last = releases.filter(pl.col("reveal_utc") == earlier[-1]).sort("rank")
            if last.height != RANKED or last["release_id"].unique().to_list() != [release_id]:
                raise IssueRefused(f"{release_id} (revealed {earlier[-1].isoformat()}) is not in the store")
            prior = last["team_id"].to_list()
            release_day = earlier[-1].astimezone(ET).date()
            if designations is not None:
                named = designated_for(designations, season, release_day, cutoff)
            try:
                group = load_rules(season).group
            except RulesError:
                group = ()
            league: dict[str, str] = dict(
                read["membership"]
                .filter(pl.col("team_id").is_in(teams))
                .sort("valid_from")
                .select("team_id", "conference_id")
                .iter_rows()
            )
            if named is None and needs_designation(prior, league, group):
                missing.append("designated_group_team")
            anchor = {"kind": "cfp_release", "release_id": release_id, "since_utc": earlier[-1].isoformat()}
            losses = losses_since(games, teams, since=earlier[-1])
        else:
            anchor = {"kind": "ap_poll", "ap_week": ap_week}
            losses = losses_since(games, teams, since_week=ap_week)
    except ValueError as error:
        raise IssueRefused(str(error)) from error

    try:
        first = baseline1(teams, ap, draw)
        start = initial_order(
            teams, prior, ap, open_points, draw, designated=named.team_id if named is not None else None
        )
        placed = baseline2(start, losses)
    except ValueError as error:
        raise IssueRefused(str(error)) from error
    second: list[dict[str, Any]] = [
        {
            "team_id": p.team_id,
            "name": names[p.team_id],
            "position": p.position,
            "initial": p.initial,
            "losses": p.losses,
            "adjusted": p.adjusted,
            "open_points_cp": open_points.get(p.team_id) if open_points is not None else None,
            "cfp_eligible": eligible[p.team_id],
        }
        for p in placed
    ]
    anchor["designated_team"] = named.team_id if named is not None else None
    anchor["designated_source"] = named.source_url if named is not None else None
    target = len(earlier) + 1
    kind = "-dry" if dry_run else ("-replay" if mode == "replay" else "")
    stem = f"scw-{season}-r{target:02d}-{issue}{kind}"
    edition_id = f"{stem}-e{revision}"
    first_block: dict[str, Any] = {"top25": first[:RANKED], "order": first}
    sampled: dict[str, Any] | None = None
    if noise is not None:
        release = release_kind(target, len(schedule))
        seed = int(sha256_hex(f"rank-noise|{stem}".encode())[:12], 16)
        try:
            taus = {name: noise.tau(name, issue, release) for name in ("baseline1", "baseline2")}
        except NoiseError as error:
            raise IssueRefused(str(error)) from error
        counts1 = rank_frequencies(sample_orders(len(first), taus["baseline1"], PATHS, seed=seed), RANKED)
        orders2 = sample_orders(len(second), taus["baseline2"], PATHS, seed=seed + 1)
        counts2 = rank_frequencies(orders2, RANKED)
        first_block["rank_counts"] = {
            team: [int(c) for c in counts1[place]]
            for place, team in enumerate(first)
            if counts1[place, RANKED] < PATHS
        }
        for place, row in enumerate(second):
            row.update(rank_summary([int(c) for c in counts2[place]], PATHS, CUTS, RANKED))
        pairwise, pairwise_error = _bubble_pairs(season, second, read["membership"], orders2)
        calibrated = _calibrate(calibration, season, issue, release, second)
        sampled = {
            "model": MODEL,
            "kind": release,
            "tau": taus,
            "paths": PATHS,
            "seed": seed,
            "seeds": {"baseline1": seed, "baseline2": seed + 1},
            "params_sha256": noise.sha256,
            "trained_on": list(noise.document["trained_on"]),
            "notes": list(CALIBRATION_NOTES),
            "pairwise": pairwise,
            "calibration": calibrated,
            "pairwise_error": pairwise_error,
            "note": "A count of no paths or every path is published half a path short of 0 or 1.",
        }
    named_model = (
        _named_model_or_reason(
            weekly_model,
            season=season,
            issue=issue,
            release=release_kind(target, len(schedule)),
            stem=stem,
            start=start,
            losses=losses,
            names=names,
            votes_missing="ap_votes_outside_25" in missing,
            cutoff=cutoff,
            mode=mode,
        )
        if weekly_model is not None
        else None
    )
    inputs = [input_id(name, read[name], lake.spec(name).key) for name in TABLES]
    field_section: dict[str, Any] | None = None
    field_error: str | None = None
    field_inputs: list[str] = []
    if noise is not None and pairing_files is not None:
        try:
            all_games = lake.as_of("games", cutoff, mode).frame
            all_lines = lake.as_of("lines", cutoff, mode).frame
            members: dict[str, str] = dict(
                read["membership"]
                .sort("valid_from")
                .select("team_id", "conference_id")
                .drop_nulls()
                .iter_rows()
            )
            found = resolve_pairings(
                pairing_files[0],
                pairing_files[1],
                season,
                cutoff,
                {name: team for team, name in names.items()},
                games.filter(pl.col("season") == season),
                members,
                load_rules(season).named,
            )
            estimate = None
            if frozen is not None and lists is not None and feature is not None:
                estimate = strength_estimator(lake.open_ranking_view(cutoff, mode), season, frozen, lists)
            field_section = build_field(
                season=season,
                issue=issue,
                cutoff=cutoff,
                target=target,
                total=len(schedule),
                boundary=schedule[-2] if len(schedule) > 1 else schedule[-1],
                final_reveal=schedule[-1],
                rows=second,
                names=names,
                conference_of=members,
                games=all_games,
                lines=all_lines,
                noise=noise,
                pairings=found,
                estimate=estimate,
                stem=stem,
                paths=PATHS,
                # live only: in a replay the store's ingest times are later than the cutoff and say nothing
                results_through=(
                    all_games.filter((pl.col("season") == season) & (pl.col("ingest_time") <= cutoff))[
                        "ingest_time"
                    ].max()  # type: ignore[arg-type]
                    if mode == "live" and "ingest_time" in all_games.columns
                    else None
                ),
            )
            field_inputs = [
                input_id("lines", all_lines, lake.spec("lines").key),
                "all-seasons-" + input_id("games", all_games, lake.spec("games").key),
                f"pairings:{found.sha256}",
            ]
        except (FieldError, PairingError, RulesError, ValueError) as error:
            field_error = f"{type(error).__name__}: {error}"
        except Exception as error:  # the field forecast must not cost the weekly forecast its deadline
            field_error = f"unexpected {type(error).__name__}: {error}"
    if field_error is not None:
        field_section = None
    inputs.extend(field_inputs if field_section is not None else [])
    if calibration is not None and noise is not None:
        inputs.append(f"calibration:{calibration.sha256}")
    inputs.append(f"draw:{len(draw)}:{sha256_hex(canonical(dict(sorted(draw.items()))))}")
    if noise is not None:
        inputs.append(f"rank-noise:{noise.sha256}")
    if weekly_model is not None and _model_is_input(weekly_model, cutoff, mode):
        inputs.append(f"weekly-model:{weekly_model.sha256}")
    if designations is not None:
        inputs.append(f"designations:{designations.sha256}")
    if feature is not None:
        inputs.append(f"feature:{feature.feature_build_id}")
        inputs.append(f"feature-snapshot:{feature.snapshot_hash}")
        inputs.append(f"feature-params:{feature.params_sha256}")
        inputs.append(f"feature-rule:{feature.rule_version_id}")
    doc: dict[str, Any] = {
        "schema": 4,
        "edition_id": edition_id,
        "product": PRODUCT,
        "public_name": "Open Ranking Models",
        "season": season,
        "issue": issue,
        "cutoff_utc": cutoff.isoformat(),
        "reveal_utc": reveal.isoformat(),
        "target_release_no": target,
        "mode": mode,
        "label_leaked": leaked,
        "dry_run": dry_run,
        "prospective_eligible": mode == "live" and not leaked and not dry_run,
        "supersedes": f"{stem}-e{revision - 1}" if revision > 1 else None,
        "unresolved_games": unresolved,
        "headline_forecast": "baseline2",
        "missing_inputs": missing,
        "open_ranking_feature": (
            {
                "feature_build_id": feature.feature_build_id,
                "snapshot_hash": feature.snapshot_hash,
                "lists_hash": feature.lists_hash,
                "params_sha256": feature.params_sha256,
                "formula_hash": feature.formula_hash,
                "rule_version_id": feature.rule_version_id,
            }
            if feature is not None
            else None
        ),
        "open_points_error": feature_error,
        "rank_noise": sampled,
        "final_field": field_section,
        "final_field_error": field_error,
        "ap_week": ap_week,
        "fbs_teams": len(teams),
        "forecasts": {
            "baseline1": first_block,
            "baseline2": {
                "anchor": anchor,
                "top25": [row["team_id"] for row in second[:RANKED]],
                "rows": second,
            },
        },
        "inputs": inputs,
        "code_hash": code_hash,
        "rule_version_id": RULE_VERSION,
    }
    if named_model is not None:  # only with the setting on: without it the document has no such key
        doc["forecasts"]["named_model"] = named_model
    body = canonical(doc)
    return Issue(edition_id, doc, body, sha256_hex(body), cutoff, reveal)


def due_issue(
    reveals: Sequence[datetime], now: datetime, lead: timedelta = timedelta(hours=3)
) -> tuple[str, datetime] | None:
    """The issue whose cutoff is within `lead` of now, or passed under an hour ago, and before its reveal."""
    now = require_utc(now, "now")
    due = []
    for reveal in reveals:
        for issue in ISSUES:
            cutoff = issue_time(issue, reveal)
            if cutoff - lead <= now < min(reveal, cutoff + timedelta(hours=1)):
                due.append((cutoff, issue, require_utc(reveal, "reveal")))
    if not due:
        return None
    _, issue, reveal = min(due)
    return issue, reveal
