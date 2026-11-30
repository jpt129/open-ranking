"""The named weekly model as a graded challenger (SC-06, VT-11): scored and shown beside the baselines."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from cfp.release.forecast_page import forecast_section
from cfp.scoring.scorecard import score_edition

from .test_issue import issue, world
from .test_weekly_model import LABEL, NAME, WEEKLY, fitted, model, refit  # noqa: F401  (refit is a fixture)


@pytest.fixture
def docs(tmp_path: Path, refit: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:  # noqa: F811
    """(edition without the model, the same edition with it): a weekly issue in which T03 has lost."""
    extra, named = fitted(tmp_path), model(tmp_path, refit)
    off = issue(world(tmp_path / "a"), reveals=WEEKLY, **extra).doc
    on = issue(world(tmp_path / "b"), reveals=WEEKLY, **extra, weekly_model=named).doc
    return off, on


def test_without_the_model_the_scorecard_is_what_it_was(docs: tuple[dict[str, Any], dict[str, Any]]) -> None:
    off, on = docs
    actual = off["forecasts"]["baseline2"]["top25"]
    plain = score_edition(off, actual, prior=None)
    assert "challenger" not in plain
    assert sorted(plain["models"]) == ["baseline1", "baseline2"]
    with_model = score_edition(on, actual, prior=None)
    assert {
        k: v for k, v in with_model.items() if k != "challenger"
    } == plain  # the baselines' cards, unmoved


def test_the_challenger_is_scored_against_the_reveal_with_the_same_rank_score(
    docs: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    _, on = docs
    block = on["forecasts"]["named_model"]
    actual = block["top25"]  # the committee dropped the loser as far as the model said
    got = score_edition(on, actual, prior=on["forecasts"]["baseline2"]["top25"])
    card = got["challenger"]
    assert card["scored"] is True
    assert card["role"] == "challenger"
    assert (card["name"], card["referee_label"]) == (NAME, LABEL)
    assert card["params_sha256"] == block["params_sha256"]
    assert card["label"] == f"challenger: {NAME}"
    assert card["exact_slots"] == 25
    base = got["models"]["baseline2"]
    assert base["exact_slots"] < 25
    assert card["score"] < base["score"]
    assert set(card) >= set(base)  # the same card: score, secondary, exact slots, rank error, movement
    assert card["teams"] == base["teams"]
    assert card["movement"] is not None
    assert sorted(got["models"]) == ["baseline1", "baseline2"]  # it is not counted among the baselines
    # and when the committee moves the loser only five places, it is Baseline 2 that has every slot
    other = score_edition(on, on["forecasts"]["baseline2"]["top25"], prior=None)
    assert other["models"]["baseline2"]["exact_slots"] == 25
    assert other["challenger"]["exact_slots"] < 25


def test_a_challenger_that_did_not_apply_or_cannot_be_scored_is_reported_not_scored(
    docs: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    off, on = docs
    actual = off["forecasts"]["baseline2"]["top25"]
    plain = score_edition(off, actual, prior=None)
    idle = copy.deepcopy(on)
    idle["forecasts"]["named_model"] = {"name": NAME, "label": LABEL, "applies": False, "reason": "final"}
    card = score_edition(idle, actual, prior=None)["challenger"]
    assert (card["scored"], card["why"]) == (False, "final")
    broken = copy.deepcopy(on)
    del broken["forecasts"]["named_model"]["rows"][0]["rank_counts"]
    got = score_edition(broken, actual, prior=None)
    assert got["challenger"]["scored"] is False
    assert "KeyError" in got["challenger"]["why"]
    assert got["models"] == plain["models"]  # a fault in the challenger never costs the baselines their score
    short = copy.deepcopy(on)
    short["forecasts"]["named_model"]["rows"].pop()
    assert "same teams" in score_edition(short, actual, prior=None)["challenger"]["why"]


def test_the_page_shows_the_challenger_beside_the_baselines_and_says_what_it_is(
    docs: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    off, on = docs
    plain = forecast_section(off)
    assert "Baseline 2" in plain
    assert "AP as issued" in plain
    assert "hallenger" not in plain
    page = forecast_section(on)
    assert f"Challenger: {NAME}" in page
    assert "passes under John&#x27;s post-result ruling" in page  # the referee's label, word for word
    assert "Baseline 2 is the headline forecast" in page
    assert "9" not in NAME  # the places per loss come from the edition, not the name
    assert "8 places per loss" in page
    assert page.count("<tr>") == plain.count("<tr>")  # one more column, the same 25 rows
    assert "School T03" in page
    first = page.index("Baseline 2")
    assert first < page.index(f"Challenger: {NAME}")  # the baseline comes first
    idle = copy.deepcopy(on)
    idle["forecasts"]["named_model"] = {
        "name": "<b>x</b>",
        "label": LABEL,
        "applies": False,
        "reason": "final",
    }
    quiet = forecast_section(idle)
    assert "<b>x</b>" not in quiet
    assert "not issued for this release" in quiet


def test_a_scorecard_with_a_challenger_says_one_was_issued(
    docs: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    from cfp.scoring.scorecard import NOTES, fitted_status

    off, on = docs
    actual = off["forecasts"]["baseline2"]["top25"]
    plain = [score_edition(off, actual, prior=None)]
    assert fitted_status(plain) == ("not issued", list(NOTES))  # as it always was
    status, notes = fitted_status([*plain, score_edition(on, actual, prior=None)])
    assert status == "not issued as the headline; a challenger was issued beside the baselines"
    assert not any("so the comparison is between the two baselines" in note for note in notes)
    assert any(NAME in note and "challenger" in note and "not the headline" in note for note in notes)
    assert len(notes) == len(NOTES)
