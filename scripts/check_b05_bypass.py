#!/usr/bin/env python3
"""Run and audit the registered B05 bypass cost fixture."""

import argparse
import csv
from itertools import product
import json
from pathlib import Path
import subprocess
import tempfile

from run_segments import require, sha256, staged_json

OFFERS = {"direct": (16, 0), "mixed": (8, 8), "raw": (0, 16), "direct-mask": (16, 0)}
SEEDS = range(67001, 67005)


def collect(binary, root, scenario, labels):
    csv_path = root / f"{scenario}.csv"
    with csv_path.open("xb") as data, (root / f"{scenario}.stderr").open("xb") as errors:
        subprocess.run([binary, scenario], check=True, stdout=data, stderr=errors, timeout=60)
    return read_rows(csv_path, labels)


def read_rows(csv_path, labels):
    rows = {}
    with csv_path.open(newline="") as stream:
        for parsed in csv.DictReader(stream):
            row = {key: value if key in ("food", "genotype") else int(value) for key, value in parsed.items()}
            index = tuple(row[label] for label in labels)
            require(index not in rows, "duplicate fixture row")
            rows[index] = row
    return rows


def isolate(rows):
    require(set(rows) == set(product(("processor", "bypass", "mask"), ("direct", "raw"))),
            "isolated inventory differs from registration")
    active, bypass, mask = (rows[name, "direct"] for name in ("processor", "bypass", "mask"))
    require(active["words"] == bypass["words"] == mask["words"], "genomes have different lengths")
    require(active["instructions"] == mask["instructions"] and active["dissipated"] == mask["dissipated"],
            "direct mask did not preserve the instruction and energy cost")
    instructions = active["instructions"] - bypass["instructions"]
    energy = active["dissipated"] - bypass["dissipated"]
    raw = rows["processor", "raw"]
    return {
        "direct_faithful_reproduction": all(row["faithful_birth"] == 1 and row["absorbed_r0"] > 0
                                           for row in (active, bypass, mask)),
        "matched_cost_gap": instructions == 2 * (active["words"] + 1) and energy == 2 * instructions,
        "instructions_saved": instructions,
        "energy_saved": energy,
        "raw_processing_required": raw["faithful_birth"] == 1 and raw["stage_two_batches"] > 0 and
        raw["absorbed_r0"] > 0 and all(rows[name, "raw"]["faithful_birth"] == rows[name, "raw"]["absorbed_r0"] == 0
                                      for name in ("bypass", "mask")),
    }


def audit_contest(row, offer):
    require(row["ticks"] == 512 and
            tuple(row[f"admitted_r{n}"] + row[f"rejected_r{n}"] for n in (0, 1)) ==
            tuple(rate * 256 * row["ticks"] for rate in offer), "offered food differs from registered schedule")
    require(4 + row["processor_births"] + row["other_births"] ==
            row["processor_live"] + row["other_live"] + row["deaths"] and
            row["processor_expiries"] + row["other_expiries"] <= row["deaths"],
            "contest population accounting disagrees")
    require(row["processor_descendant_births"] <= row["processor_births"] and
            row["other_descendant_births"] <= row["other_births"], "invalid descendant birth count")
    if offer[1] == 0:
        require(row["stage_two_batches"] == 0, "direct world unexpectedly converted material")


def competition(rows):
    require(set(rows) == set(product(SEEDS, OFFERS, (0, 1))), "contest inventory differs from registration")
    for (_, food, _), row in rows.items():
        audit_contest(row, OFFERS[food])
    blocks = {}
    for food in OFFERS:
        blocks[food] = []
        for seed in SEEDS:
            forward, reverse = (rows[seed, food, swap] for swap in (0, 1))
            processor = sum(row["processor_births"] for row in (forward, reverse))
            other = sum(row["other_births"] for row in (forward, reverse))
            blocks[food].append({"seed": seed, "processor_births": processor, "other_births": other})
    return {
        "blocks": blocks,
        "bypass_advantage_on_direct": all(r["other_births"] > r["processor_births"] for r in blocks["direct"]),
        "processing_advantage_on_raw": all(r["processor_births"] > r["other_births"] for r in blocks["raw"]) and
        all(rows[seed, "raw", swap]["processor_descendant_births"] > 0 for seed in SEEDS for swap in (0, 1)),
        "reciprocal_mask_parity": all(rows[seed, "direct-mask", swap]["processor_births"] ==
                                      rows[seed, "direct-mask", 1-swap]["other_births"]
                                      for seed in SEEDS for swap in (0, 1)),
    }


def run(binary, root, enforce):
    isolates = isolate(collect(binary, root, "isolated", ("genotype", "food")))
    contests = competition(collect(binary, root, "contest", ("seed", "food", "swapped")))
    gate = all(isolates[key] for key in ("direct_faithful_reproduction", "matched_cost_gap",
                                        "raw_processing_required")) and all(
        contests[key] for key in ("bypass_advantage_on_direct", "processing_advantage_on_raw",
                                  "reciprocal_mask_parity"))
    report = {"fixture_sha256": sha256(binary), "gate_passed": gate, "isolates": isolates, "contests": contests}
    staged_json(root / "verification.json", report)
    print(json.dumps({"isolates": 6, "contests": 32, "gate_passed": gate,
                      "instructions_saved": isolates["instructions_saved"]}, sort_keys=True))
    require(gate or not enforce, "cost fixture failed its registered gate")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--require-gate", action="store_true")
    args = parser.parse_args()
    binary = args.fixture.resolve(strict=True)
    if args.out:
        root = args.out.resolve()
        root.mkdir(parents=True)
        run(binary, root, args.require_gate)
    else:
        with tempfile.TemporaryDirectory(prefix="ebl-b05-bypass-") as temporary:
            run(binary, Path(temporary), args.require_gate)


if __name__ == "__main__":
    main()
