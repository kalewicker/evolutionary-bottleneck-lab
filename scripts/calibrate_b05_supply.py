#!/usr/bin/env python3
"""Run or audit the B05d-001 screen and its prospective confirmation."""

import argparse
from itertools import product
import json
from pathlib import Path
import subprocess

from check_b05_bypass import audit_contest, read_rows
from run_segments import require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05d-001.md"
DOSES = (1, 2, 3, 4, 6, 8)
SCREEN_SEEDS = range(68001, 68005)
CONFIRMATION_SEEDS = range(68005, 68009)
DESCENDANT_FLOOR = 8


def comparisons(direct):
    raw = 16 - direct
    return {
        "mixed_bypass": (direct, raw, "bypass"),
        "mixed_mask": (direct, raw, "mask"),
        "same_direct": (direct, 0, "bypass"),
        "yield_sham": (direct + (raw + 1) // 2, 0, "bypass"),
    }


def label(offer):
    direct, raw, opponent = offer
    return f"r0-{direct}-r1-{raw}-{opponent}"


def schedule(seeds, doses):
    offers = sorted({offer for dose in doses for offer in comparisons(dose).values()})
    return {(seed, label(offer), swap): offer for seed, offer, swap in product(seeds, offers, (0, 1))}


def schedule_text(plan):
    return "".join(f"{seed} {food} {direct} {raw} {opponent} {swap}\n"
                   for (seed, food, swap), (direct, raw, opponent) in plan.items())


def summarize_pair(pair):
    fields = ("processor_births", "other_births", "admitted_r0", "rejected_r0", "admitted_r1", "rejected_r1",
              "stage_two_batches", "absorbed_r0")
    summary = {field: sum(row[field] for row in pair) for field in fields}
    for lineage in ("processor", "other"):
        summary[f"{lineage}_descendant_births_by_placement"] = [
            row[f"{lineage}_descendant_births"] for row in pair
        ]
    summary["conversion_both_placements"] = all(row["stage_two_batches"] > 0 for row in pair)
    return summary


def reproduced(pair, *lineages):
    return all(min(pair[f"{lineage}_descendant_births_by_placement"]) >= DESCENDANT_FLOOR for lineage in lineages)


def assess_block(rows, direct, seed):
    pairs = {key: summarize_pair([rows[seed, label(offer), swap] for swap in (0, 1)])
             for key, offer in comparisons(direct).items()}
    mixed, mask, sham = (pairs[key] for key in ("mixed_bypass", "mixed_mask", "yield_sham"))
    processor, bypass = mixed["processor_births"], mixed["other_births"]
    gates = {
        "mixed_bypass": (100 * processor >= 55 * (processor + bypass) and
                         reproduced(mixed, "processor", "other") and mixed["conversion_both_placements"]),
        "mixed_mask": (mask["processor_births"] > mask["other_births"] and reproduced(mask, "processor") and
                       mask["conversion_both_placements"]),
        "yield_sham": sham["other_births"] > sham["processor_births"] and reproduced(sham, "processor", "other"),
    }
    return {"seed": seed, "comparisons": pairs, "gates": gates, "eligible": all(gates.values())}


def assess_phase(root, name, seeds, doses, binary=None):
    plan = schedule(seeds, doses)
    plan_path, csv_path, stderr_path = (root / f"{name}.{extension}" for extension in ("plan", "csv", "stderr"))
    expected_schedule = schedule_text(plan)
    if binary is not None:
        with plan_path.open("x", encoding="utf-8") as planned:
            planned.write(expected_schedule)
        with plan_path.open("rb") as planned, csv_path.open("xb") as data, stderr_path.open("xb") as errors:
            subprocess.run([binary, "panel"], check=True, stdin=planned, stdout=data, stderr=errors, timeout=60)
    require(plan_path.read_text(encoding="utf-8") == expected_schedule, "schedule differs from registration")
    rows = read_rows(csv_path, ("seed", "food", "swapped"))
    require(rows.keys() == plan.keys(), "contest inventory differs from registration")
    for index, row in rows.items():
        require(all(value >= 0 for key, value in row.items() if key != "food"), "negative contest counter")
        audit_contest(row, plan[index][:2])
    blocks = {dose: [assess_block(rows, dose, seed) for seed in seeds] for dose in doses}
    return {
        "worlds": len(rows),
        "files": {file.name: sha256(file) for file in (plan_path, csv_path, stderr_path)},
        "doses": {str(dose): {"eligible": all(row["eligible"] for row in block), "blocks": block}
                  for dose, block in blocks.items()},
    }


def evaluate(root, fixture_sha256, binary=None):
    screen = assess_phase(root, "screen", SCREEN_SEEDS, DOSES, binary)
    selected = max((dose for dose in DOSES if screen["doses"][str(dose)]["eligible"]), default=None)
    confirmation = None
    status = "no_screen_candidate"
    if selected is not None:
        confirmation = assess_phase(root, "confirmation", CONFIRMATION_SEEDS, (selected,), binary)
        status = "confirmed" if confirmation["doses"][str(selected)]["eligible"] else "confirmation_failed"
    else:
        require(not any(root.glob("confirmation.*")), "unexpected confirmation artifacts")
    return {"id": REGISTRATION.stem, "protocol_sha256": sha256(REGISTRATION), "fixture_sha256": fixture_sha256,
            "status": status, "screen_selected_r0": selected, "screen": screen, "confirmation": confirmation}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture", type=Path, help="launch the registration using this fixture")
    mode.add_argument("--verify", action="store_true", help="audit existing artifacts without executing the fixture")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report_path = args.out / "report.json"
    if args.verify:
        archived = json.loads(report_path.read_text(encoding="utf-8"))
        report = evaluate(args.out, archived["fixture_sha256"])
        require(report == archived, "recomputed report differs from archived report")
    else:
        binary = args.fixture.resolve(strict=True)
        args.out.mkdir(parents=True)
        report = evaluate(args.out, sha256(binary), binary)
        staged_json(report_path, report)
    print(json.dumps({key: report[key] for key in ("id", "status", "screen_selected_r0")}, sort_keys=True))


if __name__ == "__main__":
    main()
