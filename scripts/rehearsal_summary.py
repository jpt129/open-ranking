"""Print what a rehearsal's dry edition holds: missing inputs, the field section and the weekly challenger.

Usage: rehearsal_summary.py <lake copy>. Reads the one edition under it; writes nothing.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def main(lake: str) -> int:
    found = sorted((Path(lake) / "editions").glob("*/edition.json"))
    if len(found) != 1:
        print(f"SUMMARY: expected one edition under {lake}, found {len(found)}")
        return 1
    body = found[0].read_bytes()
    doc = json.loads(body)
    forecasts = doc["forecasts"]
    missing = doc["missing_inputs"]
    print(f"SUMMARY {doc['edition_id']} sha256 {hashlib.sha256(body).hexdigest()} code {doc['code_hash']}")
    print(f"  missing inputs: {missing or 'none'}")
    print(f"  open points: {'missing' if 'open_points' in missing else 'present'}")
    print(f"  AP votes outside the top 25: {'missing' if 'ap_votes_outside_25' in missing else 'present'}")
    delivered = "delivered" if doc.get("final_field") else "not delivered"
    print(f"  field section: {delivered}; error: {doc.get('final_field_error')}")
    print(f"  headline: {doc['headline_forecast']}")
    block = forecasts.get("named_model")
    if block is None:
        print("  weekly challenger: setting off (no block in the edition)")
        print(f"  the edition, re-serialised for comparison with a setting-on run: {_rest(doc)}")
        return 0
    print(
        f"  weekly challenger: applies={block.get('applies')} name={block.get('name')!r} "
        f"version={block.get('model_version')!r}"
    )
    print(f"    role: {block.get('role')}")
    print(f"    label: {block.get('label')}")
    print(f"    params_sha256: {block.get('params_sha256')}")
    for key in ("reason", "error", "caution"):
        if block.get(key):
            print(f"    {key}: {block[key]}")
    if block.get("applies"):
        print(
            f"    places per loss {block['places_per_loss']:g}, tau {block['tau']:.3f}, "
            f"AP votes outside the top 25 present: {block['ap_votes_outside_25_present']}"
        )
    # The edition without the block and its input line. This is not the edition's own hash: it is a hash of
    # the re-serialised remainder, to be compared with the same line from the setting-off run.
    forecasts.pop("named_model")
    doc["inputs"] = [line for line in doc["inputs"] if not line.startswith("weekly-model:")]
    print(f"  rest of the edition, block and its input line removed: {_rest(doc)}")
    return 0


def _rest(doc: dict[str, object]) -> str:
    text = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode()).hexdigest()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
