"""A named weekly forecast model published beside Baseline 2 (SC-06).

Baseline 2 is the proposal's: five places per loss. This model is Baseline 2's starting order with a fitted
number of places per loss, per cutoff, and its own rank-noise temperatures. It applies to weekly releases
only. It never replaces Baseline 2, and the bubble cohort, the pairwise bubble probabilities and the field
forecast do not read it.

The setting is a parameter file. With no file for the season, an issue is built exactly as before. The
file is written once by the `cfp` command from three proposal files, and carries their hashes and the
referee's label word for word.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from cfp.common.hashing import sha256_hex
from cfp.forecast.calibration import Calibration
from cfp.forecast.cutoffs import ISSUES

KIND: Final = "weekly"
ROLE: Final = "candidate, not the headline"
UNCHANGED: Final = (
    "Baseline 2 (five places per loss) is published unchanged beside this model. The bubble cohort, the "
    "pairwise bubble probabilities and the field forecast use Baseline 2's order and do not read this model."
)


class WeeklyModelError(RuntimeError):
    """The weekly model's parameters cannot be made, written or read."""


@dataclass(frozen=True)
class WeeklyModel:
    season: int
    sha256: str
    document: Mapping[str, Any]

    @property
    def name(self) -> str:
        return str(self.document["name"])

    @property
    def label(self) -> str:
        return str(self.document["label"])

    @property
    def version(self) -> str:
        return str(self.document["version"])

    @property
    def adopted(self) -> datetime:
        """When the parameters were written. An issue whose cutoff is earlier cannot have used them."""
        return datetime.fromisoformat(str(self.document["adopted_utc"]))

    def penalty(self, issue: str) -> float:
        return float(self.document["cutoffs"][issue]["penalty"])

    def tau(self, issue: str) -> float:
        return float(self.document["cutoffs"][issue]["tau"])

    @property
    def calibration(self) -> Calibration | None:
        """The maps fitted to this model's forecasts, or None when its probabilities are published raw."""
        maps = self.document.get("calibration")
        if maps is None:
            return None
        return Calibration(self.season, str(self.document["sources"]["calibration_sha256"]), maps)


def _hashed(path: Path | str) -> tuple[dict[str, Any], str]:
    """A proposal file and its SHA-256, checked against the hash written beside it."""
    path = Path(path)
    side = path.with_suffix(".sha256")
    if not path.is_file() or not side.is_file():
        raise WeeklyModelError(f"{path} or its recorded hash is missing")
    body = path.read_bytes()
    digest = sha256_hex(body)
    if side.read_text().split()[0] != digest:
        raise WeeklyModelError(f"{path} does not match its recorded hash")
    return json.loads(body), digest


def model_document(
    season: int,
    *,
    name: str,
    label: str,
    version: str,
    adopted: datetime,
    penalty: Path | str,
    rank_noise: Path | str,
    calibration: Path | str | None,
) -> dict[str, Any]:
    """The parameter document, from the proposal files. `label` is the referee's, kept word for word.

    Without `calibration` the model's probabilities are published raw.
    """
    if not name.strip() or name.strip().lower().startswith("baseline"):
        raise WeeklyModelError("the model needs a name of its own; it is not a baseline")
    if not label.strip():
        raise WeeklyModelError("the model needs the referee's label")
    if not version.strip():
        raise WeeklyModelError("the model needs a version, as announced")
    fitted, penalty_hash = _hashed(penalty)
    noise, noise_hash = _hashed(rank_noise)
    for doc, what in ((fitted, penalty), (noise, rank_noise)):
        if int(doc["season"]) != season:
            raise WeeklyModelError(f"{what} is for {doc['season']}, not {season}")
    if noise.get("penalty_sha256") != penalty_hash:
        raise WeeklyModelError(f"{rank_noise} was not fitted with {penalty}")
    cutoffs: dict[str, dict[str, float]] = {}
    for issue in ISSUES:
        try:
            chosen = float(fitted["cutoffs"][issue]["penalty"])
            tau = float(noise["temperatures"]["baseline2"][issue][KIND]["tau"])
        except KeyError as error:
            raise WeeklyModelError(f"no penalty or temperature for {issue}") from error
        if float(noise["weekly_penalty"][issue]) != chosen:
            raise WeeklyModelError(f"the temperature for {issue} was fitted with another penalty")
        if chosen < 0 or tau <= 0:
            raise WeeklyModelError(f"the penalty or temperature for {issue} is not usable")
        cutoffs[issue] = {"penalty": chosen, "tau": tau}
    maps, maps_hash = None, None
    if calibration is not None:
        maps, maps_hash = _hashed(calibration)
        if int(maps["season"]) != season or maps.get("penalty_sha256") != penalty_hash:
            raise WeeklyModelError(f"{calibration} was not fitted with {penalty} for {season}")
        if maps["weekly_penalty"] != {issue: cell["penalty"] for issue, cell in cutoffs.items()}:
            raise WeeklyModelError(f"{calibration} was fitted with another penalty")
        if not maps["verification"].get("penalty_refitted_per_left_out_season"):
            raise WeeklyModelError(f"{calibration} was not checked with the penalty refitted per season")
    # One fit: the same seasons, code and store read behind all three files, and none of it the season
    # the model is for or a later one (SC-06: each feature is dated).
    parts: list[tuple[Any, dict[str, Any]]] = [(penalty, fitted), (rank_noise, noise)]
    if maps is not None:
        parts.append((calibration, maps))
    for what, doc in parts:
        if any(int(s) >= season for s in doc["trained_on"]):
            raise WeeklyModelError(f"{what} saw {season} or a later season; it cannot forecast {season}")
        for key in ("trained_on", "code_hash", "store_read_as_of"):
            if doc.get(key) != fitted.get(key):
                raise WeeklyModelError(f"{what} and {penalty} are not from one fit: {key} differs")
    if adopted.tzinfo is None:
        raise WeeklyModelError("the adoption time needs a time zone")
    read = fitted.get("store_read_as_of")
    if not read or adopted < datetime.fromisoformat(str(read)):
        raise WeeklyModelError(f"the model cannot be adopted before it was fitted ({read})")
    return {
        "season": season,
        "name": name.strip(),
        "label": label,
        "version": version.strip(),
        "role": ROLE,
        "applies_to": "weekly releases only",
        "unchanged": UNCHANGED,
        "trained_on": list(fitted["trained_on"]),
        "fit": {"code_hash": fitted.get("code_hash"), "store_read_as_of": read},
        "adopted_utc": adopted.isoformat(),
        "cutoffs": cutoffs,
        "calibration": maps,
        "needs": ["AP votes outside the top 25 ingested before the cutoff (`cfp ingest ap-others`)"],
        "sources": {
            "penalty_sha256": penalty_hash,
            "rank_noise_sha256": noise_hash,
            "calibration_sha256": maps_hash,
        },
    }


def _paths(root: Path | str, season: int) -> tuple[Path, Path]:
    folder = Path(root)
    return folder / f"weekly_model_{season}.json", folder / f"weekly_model_{season}.sha256"


def write_weekly_model(root: Path | str, season: int, document: Mapping[str, Any]) -> tuple[Path, str]:
    """Write the season's weekly model once. Returns the file and its SHA-256."""
    if int(document["season"]) != season:
        raise WeeklyModelError(f"the document is for {document['season']}, not {season}")
    path, side = _paths(root, season)
    if path.exists() or side.exists():
        raise WeeklyModelError(f"{path} exists; fitted parameters are never rewritten")
    text = json.dumps(dict(document), sort_keys=True, indent=1, ensure_ascii=True, allow_nan=False)
    body = (text + "\n").encode()
    digest = sha256_hex(body)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Both files are made under temporary names and then renamed, the document last: a run that stops
    # part-way leaves no file the loader would read, and nothing that blocks a second run.
    parts = ((side, f"{digest}  {path.name}\n".encode()), (path, body))
    made: list[Path] = []
    try:
        for target, content in parts:
            temporary = target.with_name(target.name + ".part")
            temporary.write_bytes(content)
            temporary.chmod(0o444)
            made.append(temporary)
        for (target, _), temporary in zip(parts, made, strict=True):
            temporary.rename(target)
    except OSError as error:
        for temporary in made:
            temporary.unlink(missing_ok=True)
        side.unlink(missing_ok=True)
        raise WeeklyModelError(f"{path} could not be written: {error}") from error
    return path, digest


def load_weekly_model(root: Path | str, season: int) -> WeeklyModel | None:
    """The season's weekly model, or None when there is no file: the issue is then built as before."""
    path, side = _paths(root, season)
    if not path.exists() and not side.exists():
        return None
    if not path.exists() or not side.exists():
        raise WeeklyModelError(f"{path} or its recorded hash is missing")
    try:
        body = path.read_bytes()
        digest = sha256_hex(body)
        if side.read_text().split()[:1] != [digest]:
            raise WeeklyModelError(f"{path} does not match its recorded hash")
        document = json.loads(body)
        if int(document["season"]) != season:
            raise WeeklyModelError(f"{path} is for season {document['season']}")
        found = WeeklyModel(season, digest, document)
        if not found.name.strip() or not found.label.strip() or not found.version.strip():
            raise WeeklyModelError(f"{path} has no name, no label or no version")
        if found.adopted.tzinfo is None or any(int(s) >= season for s in document["trained_on"]):
            raise WeeklyModelError(f"{path} is undated or was fitted on {season} or later")
        for issue in ISSUES:
            if not (math.isfinite(found.penalty(issue)) and math.isfinite(found.tau(issue))):
                raise WeeklyModelError(f"{path}: the penalty or temperature for {issue} is not finite")
            if found.penalty(issue) < 0 or not found.tau(issue) > 0:
                raise WeeklyModelError(f"{path}: the penalty or temperature for {issue} is not usable")
        for part in ("penalty_sha256", "rank_noise_sha256", "calibration_sha256"):
            if part not in document["sources"]:
                raise WeeklyModelError(f"{path} does not record {part}")
        if not isinstance(document["trained_on"], list):
            raise WeeklyModelError(f"{path} does not list its training seasons")
        maps = found.calibration
        if maps is not None:
            for issue in ISSUES:  # every map an issue may ask for is there and can be applied
                for quantity in maps.document["maps"][issue]:
                    maps.value(issue, quantity, 0.5)
            _ = (maps.document["label"], maps.document["verification"]["cells"], maps.document["floor"])
    except WeeklyModelError:
        raise
    except (
        OSError,
        ArithmeticError,
        LookupError,
        ValueError,
        TypeError,
        AttributeError,
        RuntimeError,
    ) as error:
        # whatever is wrong with the file, the caller hears one kind of error and can go on without it
        raise WeeklyModelError(f"{path} cannot be read: {type(error).__name__}: {error}") from error
    return found
