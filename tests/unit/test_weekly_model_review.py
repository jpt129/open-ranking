"""Faults found in the issue track's review of the weekly challenger (SC-06), 30 Nov 2026."""

from __future__ import annotations

import copy
import hashlib
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from cfp.forecast.weekly_model import WeeklyModel, WeeklyModelError, load_weekly_model, write_weekly_model
from cfp.release.edition import canonical
from cfp.scoring.scorecard import NOTES, fitted_status, score_edition

from .test_issue import CUTOFF, issue, world
from .test_weekly_model import (  # noqa: F401  (refit is a fixture)
    NAME,
    WEEKLY,
    adopt,
    fitted,
    model,
    proposals,
    refit,
)


def rewrite(path: Path, text: str) -> None:
    for file, content in (
        (path, text),
        (path.with_suffix(".sha256"), hashlib.sha256(text.encode()).hexdigest()),
    ):
        file.chmod(0o644)
        file.write_text(content)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('"penalty": 8.0', '"penalty": 1' + "0" * 400),  # an integer too large for a float
        ('\n "season": 2026', '\n "season": Infinity'),  # the document's own season,
    ],
)
def test_a_number_the_loader_cannot_convert_is_one_kind_of_error(
    tmp_path: Path,
    refit: dict[str, dict[str, Any]],  # noqa: F811
    old: str,
    new: str,
) -> None:
    path, _ = write_weekly_model(tmp_path / "params", 2026, adopt(proposals(tmp_path, refit)))
    text = path.read_text().replace(old, new, 1)
    assert text != path.read_text()
    rewrite(path, text)
    with pytest.raises(WeeklyModelError):
        load_weekly_model(tmp_path / "params", 2026)


def test_a_block_that_cannot_be_written_never_costs_the_issue(
    tmp_path: Path,
    refit: dict[str, dict[str, Any]],  # noqa: F811
) -> None:
    """A number that is not finite anywhere in the block is caught with the block, not when the edition is
    written."""
    extra, named = fitted(tmp_path), model(tmp_path, refit)
    document = copy.deepcopy(dict(named.document))
    document["sources"]["penalty_sha256"] = float("nan")
    holed = WeeklyModel(2026, named.sha256, document)
    off = issue(world(tmp_path / "a"), reveals=WEEKLY, **extra).doc
    on = issue(world(tmp_path / "b"), reveals=WEEKLY, **extra, weekly_model=holed).doc
    block = on["forecasts"]["named_model"]
    assert block["applies"] is False
    assert "error" in block
    rest = copy.deepcopy(on)
    del rest["forecasts"]["named_model"]
    rest["inputs"] = [line for line in rest["inputs"] if not line.startswith("weekly-model:")]
    assert canonical(rest) == canonical(off)


def test_a_model_adopted_after_a_live_cutoff_is_not_among_the_inputs(
    tmp_path: Path,
    refit: dict[str, dict[str, Any]],  # noqa: F811
) -> None:
    """No input is newer than the issue: a file written after the cutoff is named in the block's reason and
    is not listed as an input. At the cutoff exactly, it is in."""
    extra = fitted(tmp_path)
    for name, adopted, applies in (("late", CUTOFF + timedelta(seconds=1), False), ("edge", CUTOFF, True)):
        write_weekly_model(tmp_path / name, 2026, adopt(proposals(tmp_path / name, refit), adopted=adopted))
        found = load_weekly_model(tmp_path / name, 2026)
        assert found is not None
        doc = issue(world(tmp_path / f"w-{name}"), reveals=WEEKLY, **extra, weekly_model=found).doc
        assert doc["forecasts"]["named_model"]["applies"] is applies
        assert (f"weekly-model:{found.sha256}" in doc["inputs"]) is applies


def test_a_challenger_that_did_not_apply_was_not_issued(
    tmp_path: Path,
    refit: dict[str, dict[str, Any]],  # noqa: F811
) -> None:
    extra, named = fitted(tmp_path), model(tmp_path, refit)
    on = issue(world(tmp_path / "b"), reveals=WEEKLY, **extra, weekly_model=named).doc
    actual = on["forecasts"]["baseline2"]["top25"]
    for block in (
        {"name": NAME, "applies": False, "reason": "the model is for weekly releases"},
        {"applies": False, "error": "RuntimeError: x", "role": "candidate, not the headline"},
    ):
        idle = copy.deepcopy(on)
        idle["forecasts"]["named_model"] = block
        card = score_edition(idle, actual, prior=None)
        assert card["challenger"]["scored"] is False
        assert fitted_status([card]) == ("not issued", list(NOTES))
    damaged = copy.deepcopy(on)
    damaged["forecasts"]["named_model"]["rows"] = ["not a row"]
    card = score_edition(damaged, actual, prior=None)  # a damaged block never costs the baselines their cards
    assert card["challenger"]["scored"] is False
    assert sorted(card["models"]) == ["baseline1", "baseline2"]
