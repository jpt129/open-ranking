"""The named weekly model beside Baseline 2 (SC-06): off by default, and additive when on."""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from cfp import cli
from cfp.forecast.calibration import load_calibration, write_calibration
from cfp.forecast.noise_params import fit_noise, load_noise, write_noise
from cfp.forecast.weekly_model import (
    WeeklyModel,
    WeeklyModelError,
    load_weekly_model,
    model_document,
    write_weekly_model,
)
from cfp.release.edition import canonical

from .test_calibration import noise_examples
from .test_issue import PRIOR, REVEAL, issue, world
from .test_issue_field import field_world, title_files

WEEKLY = [PRIOR, REVEAL, REVEAL + timedelta(days=5)]
LABEL = "passes under John's post-result ruling"
NAME = "Fitted loss penalty"
VERSION = "weekly-penalty-2026.p1"
ADOPTED = datetime(2026, 11, 21, 15, 0, tzinfo=UTC)  # before every cutoff the tests issue at


def same_bytes(on: dict[str, Any], off: dict[str, Any], sha: str) -> bool:
    """The edition with the model, less its block and its one input line, is the edition without it, byte
    for byte: 8 and 8.0 are different bytes and a different hash."""
    rest = copy.deepcopy(on)
    del rest["forecasts"]["named_model"]
    rest["inputs"].remove(f"weekly-model:{sha}")
    return canonical(rest) == canonical(off)


# Edition hashes of three fixed issues, recorded from the issue build as it stands on main (6bd21d0) and
# rebuilt from main's own source on 29 Nov. With no weekly model the build must reproduce them byte for byte.
ON_MAIN = {
    "plain": "86101ab750e26fc4155d4cc2a522dd7c7edbb9a4c6d893e208438df68491c7a9",
    "final": "66b9f84e9623cee324af46883dc49ef0c37b10d2e87f68d9b9be4a7ed835f1eb",
    "weekly": "21a636655d33a758ec4a6dc5b02c5584ace6dd93d05de303daf66dd2c71a7f9d",
}


PINNED = Path(__file__).parents[1] / "fixtures" / "weekly_model"


def fitted(root: Path) -> dict[str, Any]:
    """Rank noise and maps from checked-in files: `fit_noise(noise_examples(), 2026)` and `tuned(0.0)` as
    fitted on the machine that recorded ON_MAIN. A fit made in the test differs in its last digits from
    one platform to another (seen on CI, 30 Nov), and the pinned hashes would then compare the fitter,
    not the issue build."""
    write_noise(root / "p", 2026, json.loads((PINNED / "pinned_noise_2026.json").read_text()))
    write_calibration(root / "p", 2026, json.loads((PINNED / "pinned_calibration_2026.json").read_text()))
    return {"noise": load_noise(root / "p", 2026), "calibration": load_calibration(root / "p", 2026)}


FIXTURES = Path(__file__).parents[1] / "fixtures" / "weekly_model"
PARTS = {
    "penalty": "weekly_penalty_2026.p1.json",
    "rank_noise": "rank_noise_2026.weekly_penalty.p1.json",
    "calibration": "calibration_2026.weekly_penalty.p1.json",
}


@pytest.fixture(scope="module")
def refit() -> dict[str, dict[str, Any]]:
    """Three proposal files as the replay track's refit writes them, from made-up seasons in which losers
    fell seven places at the Sunday cutoff: the fitted penalty is 8 there and 6 an hour before."""
    return {part: json.loads((FIXTURES / name).read_text()) for part, name in PARTS.items()}


def write_proposal(path: Path, document: dict[str, Any]) -> tuple[Path, str]:
    """A proposal file with its hash beside it, as the refit writes one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = (json.dumps(document, sort_keys=True, indent=1) + "\n").encode()
    digest = hashlib.sha256(body).hexdigest()
    path.write_bytes(body)
    path.with_suffix(".sha256").write_text(f"{digest}  {path.name}\n")
    return path, digest


def proposals(root: Path, refit: dict[str, dict[str, Any]]) -> dict[str, Path]:
    out = root / "proposals"
    if not out.exists():
        shutil.copytree(FIXTURES, out)
    return {part: out / name for part, name in PARTS.items()}


def model(root: Path, refit: dict[str, dict[str, Any]], *, maps: bool = True) -> WeeklyModel:
    files = proposals(root, refit)
    doc = model_document(
        2026,
        name=NAME,
        label=LABEL,
        version=VERSION,
        adopted=ADOPTED,
        penalty=files["penalty"],
        rank_noise=files["rank_noise"],
        calibration=files["calibration"] if maps else None,
    )
    write_weekly_model(root / "params", 2026, doc)
    found = load_weekly_model(root / "params", 2026)
    assert found is not None
    return found


def test_with_no_weekly_model_the_edition_is_byte_identical_to_main(tmp_path: Path) -> None:
    extra = fitted(tmp_path)
    assert load_weekly_model(tmp_path / "p", 2026) is None  # no file: the setting is off
    assert issue(world(tmp_path / "a")).sha256 == ON_MAIN["plain"]
    assert issue(world(tmp_path / "c"), **extra).sha256 == ON_MAIN["final"]
    weekly = issue(world(tmp_path / "d"), reveals=WEEKLY, **extra, weekly_model=None)
    assert weekly.sha256 == ON_MAIN["weekly"]
    assert "named_model" not in weekly.doc["forecasts"]
    assert not any(line.startswith("weekly-model:") for line in weekly.doc["inputs"])


def test_the_named_model_is_published_beside_an_unchanged_baseline_2(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    extra, named = fitted(tmp_path), model(tmp_path, refit)
    off = issue(world(tmp_path / "a"), reveals=WEEKLY, **extra).doc
    on = issue(world(tmp_path / "b"), reveals=WEEKLY, **extra, weekly_model=named).doc
    block = on["forecasts"]["named_model"]
    # Baseline 2 with five places is still computed and published, to the byte; so is everything else
    assert same_bytes(on, off, named.sha256)
    assert on["headline_forecast"] == "baseline2"
    assert on["rank_noise"]["pairwise"] == off["rank_noise"]["pairwise"]  # the bubble cohort and pairs
    base = {row["team_id"]: row for row in on["forecasts"]["baseline2"]["rows"]}
    assert base["T03"]["adjusted"] == 3 + 5
    # the model: the same starting order and losses, its own penalty and temperature at this cutoff
    assert (block["name"], block["label"]) == (NAME, LABEL)
    assert block["applies"] is True
    assert block["places_per_loss"] == 8.0
    assert block["tau"] == pytest.approx(refit["penalty"]["cutoffs"]["sun0200"]["tau"])
    rows = {row["team_id"]: row for row in block["rows"]}
    assert rows["T03"]["adjusted"] == 3 + 8
    assert rows["T03"]["position"] > base["T03"]["position"]
    assert {t: (r["initial"], r["losses"]) for t, r in rows.items()} == {
        t: (r["initial"], r["losses"]) for t, r in base.items()
    }
    assert block["top25"] == [row["team_id"] for row in block["rows"][:25]]
    assert all(0.0 < row["p_top25"] < 1.0 for row in block["rows"])
    assert block["seed"] != on["rank_noise"]["seeds"]["baseline2"]  # its own recorded seed
    assert block["ap_votes_outside_25_present"] is True
    # the edition records the parameter file hashes and the referee's label, word for word
    assert block["params_sha256"] == named.sha256
    assert block["sources"] == named.document["sources"]
    assert all(block["sources"].values())
    assert block["calibration"]["sha256"] == block["sources"]["calibration_sha256"]
    assert "Baseline 2 (five places per loss) is published unchanged" in block["unchanged"]
    late = REVEAL - timedelta(minutes=30)
    hour = issue(
        world(tmp_path / "c", ingested=REVEAL - timedelta(minutes=61)),
        reveals=WEEKLY,
        **extra,
        weekly_model=named,
        issue="tminus60",
        now=late,
    ).doc
    assert hour["forecasts"]["named_model"]["places_per_loss"] == 6.0  # each cutoff its own


def test_the_model_says_when_the_votes_it_was_fitted_with_are_missing(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    named = model(tmp_path, refit, maps=False)
    doc = issue(world(tmp_path / "a", others=False), reveals=WEEKLY, weekly_model=named).doc
    block = doc["forecasts"]["named_model"]
    assert block["ap_votes_outside_25_present"] is False
    assert block["calibration"] is None  # no maps adopted: P(top 25) is raw
    assert block["sources"]["calibration_sha256"] is None


def test_the_model_is_for_weekly_releases_only(tmp_path: Path, refit: dict[str, dict[str, Any]]) -> None:
    extra, named = fitted(tmp_path), model(tmp_path, refit)
    off = issue(world(tmp_path / "a"), **extra).doc
    on = issue(world(tmp_path / "b"), **extra, weekly_model=named).doc  # the season's last release
    block = on["forecasts"]["named_model"]
    assert block["applies"] is False
    assert "final release" in block["reason"]
    assert "rows" not in block
    assert on["forecasts"]["baseline2"] == off["forecasts"]["baseline2"]
    assert on["rank_noise"] == off["rank_noise"]


def test_the_field_section_of_a_final_issue_is_the_same_with_the_setting_on(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    """On the final release the model does not apply and the field is built: on and off give the same
    bytes. The weekly case, with the model applied and a field built, is
    `test_the_field_is_the_same_with_the_model_applied`."""
    named = model(tmp_path, refit)
    write_noise(tmp_path / "n", 2026, fit_noise(noise_examples(), 2026))
    noise = load_noise(tmp_path / "n", 2026)
    files = title_files(tmp_path)
    reveals = [PRIOR, REVEAL]
    off = issue(field_world(tmp_path / "a"), noise=noise, pairing_files=files, reveals=reveals).doc
    on = issue(
        field_world(tmp_path / "b"), noise=noise, pairing_files=files, reveals=reveals, weekly_model=named
    ).doc
    assert off["final_field"] is not None  # the field was built
    assert on["forecasts"]["named_model"]["applies"] is False
    assert same_bytes(on, off, named.sha256)


def test_the_model_file_is_made_only_from_matching_proposals(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    files = proposals(tmp_path, refit)
    args: dict[str, Any] = {
        "penalty": files["penalty"],
        "rank_noise": files["rank_noise"],
        "calibration": files["calibration"],
    }
    with pytest.raises(WeeklyModelError, match="not a baseline"):
        model_document(2026, name="Baseline 2", label=LABEL, version=VERSION, adopted=ADOPTED, **args)
    with pytest.raises(WeeklyModelError, match="label"):
        model_document(2026, name=NAME, label=" ", version=VERSION, adopted=ADOPTED, **args)
    with pytest.raises(WeeklyModelError, match="2026, not 2027"):
        model_document(2027, name=NAME, label=LABEL, version=VERSION, adopted=ADOPTED, **args)
    # temperatures fitted with another penalty file
    other = write_proposal(tmp_path / "x" / "noise.json", refit["rank_noise"] | {"penalty_sha256": "0" * 64})
    with pytest.raises(WeeklyModelError, match="was not fitted with"):
        model_document(
            2026,
            name=NAME,
            label=LABEL,
            version=VERSION,
            adopted=ADOPTED,
            **(args | {"rank_noise": other[0]}),
        )
    # maps whose check held the penalty fixed
    loose = copy.deepcopy(refit["calibration"])
    loose["verification"] = loose["verification_with_penalty_held"]
    digest = files["penalty"].with_suffix(".sha256").read_text().split()[0]
    held = write_proposal(tmp_path / "x" / "maps.json", loose | {"penalty_sha256": digest})
    with pytest.raises(WeeklyModelError, match="refitted per season"):
        model_document(
            2026,
            name=NAME,
            label=LABEL,
            version=VERSION,
            adopted=ADOPTED,
            **(args | {"calibration": held[0]}),
        )
    # a changed proposal file
    files["penalty"].chmod(0o644)
    files["penalty"].write_text(files["penalty"].read_text() + " ")
    with pytest.raises(WeeklyModelError, match="recorded hash"):
        model_document(2026, name=NAME, label=LABEL, version=VERSION, adopted=ADOPTED, **args)


def test_the_model_file_is_written_once_and_checked_on_load(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    named = model(tmp_path, refit)
    path = tmp_path / "params" / "weekly_model_2026.json"
    assert json.loads(path.read_text())["label"] == LABEL
    assert not path.stat().st_mode & 0o222
    with pytest.raises(WeeklyModelError, match="never rewritten"):
        write_weekly_model(tmp_path / "params", 2026, named.document)
    with pytest.raises(ValueError, match="2026, not 2027"):
        issue(world(tmp_path / "a"), season=2027, weekly_model=named)
    path.chmod(0o644)
    path.write_text(path.read_text() + " ")
    with pytest.raises(WeeklyModelError, match="recorded hash"):
        load_weekly_model(tmp_path / "params", 2026)


def test_adopt_command_writes_the_file_from_committed_code_only(
    tmp_path: Path,
    refit: dict[str, dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    files = proposals(tmp_path, refit)
    argv = ["forecast", "adopt-weekly-model", "--season", "2026", "--frozen", str(tmp_path / "params")]
    argv += ["--name", NAME, "--version", VERSION, "--label", LABEL, "--penalty", str(files["penalty"])]
    argv += ["--rank-noise", str(files["rank_noise"])]
    monkeypatch.setattr(cli, "_code_hash", lambda: "abc1234-dirty")
    assert cli.main(argv) == 1
    assert "committed code" in capsys.readouterr().err
    monkeypatch.setattr(cli, "_code_hash", lambda: "abc1234")
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert "sun0200: 8 places per loss" in out
    assert "P(top 25): raw" in out
    found = load_weekly_model(tmp_path / "params", 2026)
    assert found is not None
    assert found.calibration is None
    assert cli.main(argv) == 1  # never rewritten


def test_a_fault_in_the_model_never_costs_the_issue(
    tmp_path: Path, refit: dict[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Like the field section: the model is left out with its reason, and the rest goes out unchanged."""
    extra, named = fitted(tmp_path), model(tmp_path, refit)
    off = issue(world(tmp_path / "a"), reveals=WEEKLY, **extra).doc

    def broken(*args: object, **kwargs: object) -> object:
        raise RuntimeError("a map is missing")

    monkeypatch.setattr("cfp.release.issue._calibrate_named", broken)
    on = issue(world(tmp_path / "b"), reveals=WEEKLY, **extra, weekly_model=named).doc
    block = on["forecasts"]["named_model"]
    assert block["applies"] is False
    assert "RuntimeError: a map is missing" in block["error"]
    assert block["params_sha256"] == named.sha256
    assert "rows" not in block
    assert same_bytes(on, off, named.sha256)
    # a hand-made model object with holes in it is no different
    holed = WeeklyModel(2026, "0" * 64, {"season": 2026, "cutoffs": {}})
    doc = issue(world(tmp_path / "c"), reveals=WEEKLY, weekly_model=holed).doc
    assert doc["forecasts"]["named_model"]["applies"] is False
    assert "error" in doc["forecasts"]["named_model"]


def test_the_model_does_not_apply_to_the_opening_release(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    named = model(tmp_path, refit, maps=False)
    lake = world(tmp_path / "a", prior=False)  # rebuilt later: the hour-before issue for the first release
    doc = issue(lake, reveal=PRIOR, issue="tminus60", mode="replay", now=REVEAL, weekly_model=named).doc
    block = doc["forecasts"]["named_model"]
    assert (block["applies"], block["kind"]) == (False, "opening")


@pytest.mark.parametrize(
    "damage",
    ["empty_hash", "not_json", "empty_document", "no_penalty", "zero_tau", "no_sources", "no_label"],
)
def test_a_damaged_model_file_is_refused_on_load_with_one_kind_of_error(
    tmp_path: Path, refit: dict[str, dict[str, Any]], damage: str
) -> None:
    """Whatever is wrong with the file, the loader says so in its own error: the issue command catches
    that one error and goes out without the model."""
    from cfp.common.hashing import sha256_hex

    good = dict(model(tmp_path, refit).document)
    folder = tmp_path / damage
    folder.mkdir()
    doc: Any = copy.deepcopy(good)
    if damage == "empty_document":
        doc = {}
    elif damage == "no_penalty":
        del doc["cutoffs"]["sun0200"]["penalty"]
    elif damage == "zero_tau":
        doc["cutoffs"]["tminus60"]["tau"] = 0
    elif damage == "no_sources":
        del doc["sources"]
    elif damage == "no_label":
        doc["label"] = " "
    body = b"not json" if damage == "not_json" else json.dumps(doc).encode()
    (folder / "weekly_model_2026.json").write_bytes(body)
    side = "" if damage == "empty_hash" else f"{sha256_hex(body)}  weekly_model_2026.json\n"
    (folder / "weekly_model_2026.sha256").write_text(side)
    with pytest.raises(WeeklyModelError):
        load_weekly_model(folder, 2026)


def test_the_field_is_the_same_with_the_model_applied(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    """A weekly issue whose field section is built: the same section with the model on and off."""
    from .test_issue_field import examples

    fit = fit_noise(examples(), 2026)
    for cells in fit["temperatures"]["baseline2"].values():  # a temperature for the list seen from two back
        cells["final_two_back"] = dict(cells["final"])
    write_noise(tmp_path / "n", 2026, fit)
    named, noise, files = model(tmp_path, refit), load_noise(tmp_path / "n", 2026), title_files(tmp_path)
    off = issue(field_world(tmp_path / "a"), noise=noise, pairing_files=files, reveals=WEEKLY).doc
    on = issue(
        field_world(tmp_path / "b"), noise=noise, pairing_files=files, reveals=WEEKLY, weekly_model=named
    ).doc
    assert on["forecasts"]["named_model"]["applies"] is True
    assert off["final_field_error"] is None
    assert off["final_field"] is not None
    assert on["final_field"] == off["final_field"]


def test_the_headline_stays_baseline_2_and_the_model_does_move_the_loser(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    extra, named = fitted(tmp_path), model(tmp_path, refit)
    on = issue(world(tmp_path / "a"), reveals=WEEKLY, **extra, weekly_model=named).doc
    assert on["headline_forecast"] == "baseline2"
    base = [row["team_id"] for row in on["forecasts"]["baseline2"]["rows"]]
    assert base[:25] == on["forecasts"]["baseline2"]["top25"]
    assert on["forecasts"]["named_model"]["top25"] != base[:25]  # the model did move the loser


def test_a_write_that_stops_part_way_leaves_nothing_behind(
    tmp_path: Path, refit: dict[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    files = proposals(tmp_path, refit)
    doc = model_document(
        2026,
        name=NAME,
        label=LABEL,
        version=VERSION,
        adopted=ADOPTED,
        penalty=files["penalty"],
        rank_noise=files["rank_noise"],
        calibration=None,
    )
    real = Path.rename

    def fails_on_the_document(self: Path, target: Path) -> Path:
        if str(target).endswith(".json"):
            raise OSError("disk full")
        return real(self, target)

    monkeypatch.setattr(Path, "rename", fails_on_the_document)
    with pytest.raises(WeeklyModelError, match="could not be written"):
        write_weekly_model(tmp_path / "params", 2026, doc)
    assert list((tmp_path / "params").iterdir()) == []
    assert load_weekly_model(tmp_path / "params", 2026) is None  # the setting is still off
    monkeypatch.setattr(Path, "rename", real)
    write_weekly_model(tmp_path / "params", 2026, doc)  # and nothing blocks the second run
    assert load_weekly_model(tmp_path / "params", 2026) is not None


def test_the_issue_command_carries_the_model_and_goes_out_without_a_damaged_one(
    tmp_path: Path, refit: dict[str, dict[str, Any]], capsys: pytest.CaptureFixture[str]
) -> None:
    from .test_issue import CUTOFF, run_cli

    def edition(root: Path) -> dict[str, Any]:
        (found,) = (root / "lake" / "editions").glob("*/edition.json")
        return json.loads(found.read_text())

    files = proposals(tmp_path, refit)
    doc = model_document(
        2026,
        name=NAME,
        label=LABEL,
        version=VERSION,
        adopted=ADOPTED,
        penalty=files["penalty"],
        rank_noise=files["rank_noise"],
        calibration=None,
    )
    now = CUTOFF + timedelta(minutes=5)
    for case in ("none", "good", "damaged"):
        root = tmp_path / case
        root.mkdir()
        world(root)
        params = root / "params"
        if case != "none":
            path, _ = write_weekly_model(params, 2026, doc)
            if case == "damaged":
                path.chmod(0o644)
                path.write_text(path.read_text() + " ")
        assert run_cli(root, now, "--frozen", str(params)) == 0
        err = capsys.readouterr().err
        forecasts = edition(root)["forecasts"]
        if case == "good":
            assert forecasts["named_model"]["name"] == NAME
            assert forecasts["named_model"]["label"] == LABEL
            assert "named weekly model is left out" not in err
        else:
            assert "named_model" not in forecasts
            assert ("named weekly model is left out" in err) == (case == "damaged")
    assert edition(tmp_path / "none")["forecasts"] == edition(tmp_path / "damaged")["forecasts"]


def test_the_block_states_the_model_version_and_that_it_is_a_candidate(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    extra, named = fitted(tmp_path), model(tmp_path, refit)
    assert named.version == VERSION
    for case, reveals in (("weekly", WEEKLY), ("final", None)):
        over = {"reveals": reveals} if reveals else {}
        doc = issue(world(tmp_path / case), **over, **extra, weekly_model=named).doc
        block = doc["forecasts"]["named_model"]
        assert block["applies"] is (case == "weekly")
        assert block["model_version"] == VERSION
        assert block["role"] == "candidate, not the headline"
        assert doc["headline_forecast"] == "baseline2"
    files = proposals(tmp_path / "v", refit)
    with pytest.raises(WeeklyModelError, match="version"):
        model_document(
            2026,
            name=NAME,
            label=LABEL,
            version=" ",
            adopted=ADOPTED,
            penalty=files["penalty"],
            rank_noise=files["rank_noise"],
            calibration=None,
        )


@pytest.mark.parametrize("mode", ["live", "replay"])
def test_the_model_reads_nothing_the_baseline_does_not(
    tmp_path: Path, refit: dict[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Every store read of an issue with the model is a read the issue makes without it: the same calls
    to `as_of`, `scan`, `get_raw` and `open_ranking_view`, with the same arguments. So no market table and
    no later input can reach the block through the store. (The parameter file is the model's one other
    input; the adoption tests below date it.)"""
    from cfp.store.lake import Lake

    extra, named = fitted(tmp_path), model(tmp_path, refit)
    seen: list[tuple[Any, ...]] = []
    for method in ("as_of", "scan", "get_raw", "open_ranking_view"):
        real = getattr(Lake, method)

        def spy(self: Lake, *args: Any, _real: Any = real, _name: str = method, **more: Any) -> Any:
            seen.append((_name, args, tuple(sorted(more.items()))))
            return _real(self, *args, **more)

        monkeypatch.setattr(Lake, method, spy)
    first, second = world(tmp_path / "a"), world(tmp_path / "b")
    seen.clear()  # building the two stores is not the issue's reading
    issue(first, reveals=WEEKLY, mode=mode, **extra)
    off, seen[:] = list(seen), []
    built = issue(second, reveals=WEEKLY, mode=mode, **extra, weekly_model=named)
    assert built.doc["forecasts"]["named_model"]["applies"] is True
    assert seen == off
    tables = {str(read[1][0]) for read in seen if read[0] in ("as_of", "scan")}
    assert tables
    assert not any("market" in t or "price" in t or "futures" in t or "lines" in t for t in tables)


def changed(
    root: Path, refit: dict[str, dict[str, Any]], changes: dict[str, dict[str, Any]]
) -> dict[str, Path]:
    """The three proposals with some fields changed, the hash chain kept intact."""
    docs = {name: copy.deepcopy(doc) | changes.get(name, {}) for name, doc in refit.items()}
    out: dict[str, Path] = {}
    out["penalty"], digest = write_proposal(root / "penalty.json", docs["penalty"])
    for name in ("rank_noise", "calibration"):
        out[name], _ = write_proposal(root / f"{name}.json", docs[name] | {"penalty_sha256": digest})
    return out


def adopt(files: dict[str, Path], **over: Any) -> dict[str, Any]:
    args: dict[str, Any] = {"name": NAME, "label": LABEL, "version": VERSION, "adopted": ADOPTED}
    return model_document(
        2026,
        **(args | over),
        penalty=files["penalty"],
        rank_noise=files["rank_noise"],
        calibration=files["calibration"],
    )


def test_adoption_refuses_a_fit_that_saw_the_season(tmp_path: Path, refit: dict[str, dict[str, Any]]) -> None:
    saw = {"trained_on": [2014, 2025, 2026]}
    with pytest.raises(WeeklyModelError, match="saw 2026"):
        adopt(changed(tmp_path, refit, dict.fromkeys(refit, saw)))


@pytest.mark.parametrize("part", ["rank_noise", "calibration"])
@pytest.mark.parametrize(
    "change",
    [
        {"trained_on": [2014, 2015]},
        {"code_hash": "another"},
        {"store_read_as_of": "2026-11-19T00:00:00+00:00"},
    ],
)
def test_the_three_proposals_must_come_from_one_fit(
    tmp_path: Path, refit: dict[str, dict[str, Any]], part: str, change: dict[str, Any]
) -> None:
    with pytest.raises(WeeklyModelError, match="one fit"):
        adopt(changed(tmp_path, refit, {part: change}))


def test_the_model_file_records_when_it_was_fitted_and_adopted(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    doc = adopt(proposals(tmp_path, refit))
    assert doc["fit"] == {"code_hash": "fixture", "store_read_as_of": "2026-11-20T00:00:00+00:00"}
    assert doc["adopted_utc"] == ADOPTED.isoformat()
    with pytest.raises(WeeklyModelError, match="before it was fitted"):
        adopt(proposals(tmp_path, refit), adopted=datetime(2026, 11, 19, tzinfo=UTC))


def test_a_model_adopted_after_the_cutoff_is_left_out_of_a_live_issue(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    from .test_issue import CUTOFF

    extra = fitted(tmp_path)
    doc = adopt(proposals(tmp_path, refit), adopted=CUTOFF + timedelta(minutes=1))
    write_weekly_model(tmp_path / "late", 2026, doc)
    late = load_weekly_model(tmp_path / "late", 2026)
    assert late is not None
    off = issue(world(tmp_path / "a"), reveals=WEEKLY, **extra).doc
    on = issue(world(tmp_path / "b"), reveals=WEEKLY, **extra, weekly_model=late).doc
    block = on["forecasts"]["named_model"]
    assert block["applies"] is False
    assert "after this issue's cutoff" in block["reason"]
    assert "rows" not in block
    assert f"weekly-model:{late.sha256}" not in on["inputs"]  # written after the cutoff: not an input
    rest = copy.deepcopy(on)
    del rest["forecasts"]["named_model"]
    assert canonical(rest) == canonical(off)
    # a replay may build it, and says so
    again = issue(world(tmp_path / "c"), reveals=WEEKLY, mode="replay", **extra, weekly_model=late).doc
    assert again["forecasts"]["named_model"]["applies"] is True
    assert again["forecasts"]["named_model"]["adopted_after_cutoff"] is True


@pytest.mark.parametrize("bad", ["Infinity", "NaN", "-Infinity"])
def test_a_number_that_is_not_finite_is_refused_on_load(
    tmp_path: Path, refit: dict[str, dict[str, Any]], bad: str
) -> None:
    path, _ = write_weekly_model(tmp_path / "params", 2026, adopt(proposals(tmp_path, refit)))
    text = path.read_text().replace('"penalty": 8.0', f'"penalty": {bad}', 1)
    assert text != path.read_text()
    for file, content in (
        (path, text),
        (path.with_suffix(".sha256"), hashlib.sha256(text.encode()).hexdigest()),
    ):
        file.chmod(0o644)
        file.write_text(content)
    with pytest.raises(WeeklyModelError, match=r"finite|usable"):
        load_weekly_model(tmp_path / "params", 2026)


def test_without_the_ap_votes_the_block_says_it_is_outside_its_fit(
    tmp_path: Path, refit: dict[str, dict[str, Any]]
) -> None:
    extra, named = fitted(tmp_path), model(tmp_path, refit)
    with_votes = issue(world(tmp_path / "a"), reveals=WEEKLY, **extra, weekly_model=named).doc
    assert "caution" not in with_votes["forecasts"]["named_model"]
    without = issue(world(tmp_path / "b", others=False), reveals=WEEKLY, **extra, weekly_model=named).doc
    block = without["forecasts"]["named_model"]
    assert block["ap_votes_outside_25_present"] is False
    assert "outside its fit" in block["caution"]


def real_model(root: Path, adopted: datetime) -> WeeklyModel:
    folder = Path(__file__).parents[2] / "proposals"
    doc = model_document(
        2026,
        name=NAME,
        label=LABEL,
        version="weekly-penalty-2026.p2",
        adopted=adopted,
        penalty=folder / "weekly_penalty_2026.p2.json",
        rank_noise=folder / "rank_noise_2026.weekly_penalty.p2.json",
        calibration=folder / "calibration_2026.weekly_penalty.p2.json",
    )
    write_weekly_model(root, 2026, doc)
    found = load_weekly_model(root, 2026)
    assert found is not None
    return found


def test_the_2026_proposal_files_make_a_model_that_applies(tmp_path: Path) -> None:
    """The real files Track A would adopt: nine places per loss at both cutoffs, fitted on 2014 to 2025."""
    named = real_model(tmp_path / "p28", datetime(2026, 11, 28, 4, 0, tzinfo=UTC))
    assert named.document["trained_on"] == list(range(2014, 2026))
    assert named.document["fit"]["code_hash"].startswith("d1096296")
    assert (named.penalty("sun0200"), named.penalty("tminus60")) == (9.0, 9.0)
    extra = fitted(tmp_path)
    off = issue(world(tmp_path / "a"), reveals=WEEKLY, **extra).doc
    on = issue(world(tmp_path / "b"), reveals=WEEKLY, **extra, weekly_model=named).doc
    block = on["forecasts"]["named_model"]
    assert (block["applies"], block["places_per_loss"]) == (True, 9.0)
    assert same_bytes(on, off, named.sha256)
    # adopted on the evening of 29 Nov, it is too late for the issue whose cutoff was 02:00 ET that morning
    late = real_model(tmp_path / "p29", datetime(2026, 11, 30, 2, 0, tzinfo=UTC))
    block = issue(world(tmp_path / "c"), reveals=WEEKLY, **extra, weekly_model=late).doc["forecasts"][
        "named_model"
    ]
    assert block["applies"] is False
