#!/usr/bin/env python3
"""Run or audit the B05f-001 paired uptake ceiling fixture."""

import argparse
from fractions import Fraction
import json
from pathlib import Path

from calibrate_b05_supply import BOUNDARY_DOSE, assess_phase, comparisons, label
from check_b05_bypass import read_rows
from diagnose_b05_feeding import audit_trace, summarize
from run_segments import require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05f-001.md"
SEEDS = range(70001, 70005)
CAPS = (32, 48)
MIXED_BYPASS = label(comparisons(BOUNDARY_DOSE)["mixed_bypass"])


def audit_arm(root, cap, binary):
    name = f"cap-{cap}"
    trace = root / f"{name}.feeding.csv"
    phase = assess_phase(root, name, SEEDS, (BOUNDARY_DOSE,), binary,
                         fixture_args=("uptake-panel", str(cap), trace))
    rows = read_rows(root / f"{name}.csv", ("seed", "food", "swapped"))
    counts = audit_trace(trace, rows, uptake_cap=cap)
    phase["feeding"] = summarize(rows, counts)
    phase["files"][trace.name] = sha256(trace)
    return phase


def change_in_share(before, after):
    before_total = before["processor_births"] + before["other_births"]
    after_total = after["processor_births"] + after["other_births"]
    if before_total == 0 or after_total == 0:
        return None
    return Fraction(after["processor_births"], after_total) - Fraction(before["processor_births"], before_total)


def evaluate(root, fixture_sha256, binary=None):
    arms = {str(cap): audit_arm(root, cap, binary) for cap in CAPS}
    current, raised = (arms[str(cap)] for cap in CAPS)
    baseline_blocks, raised_blocks = (arm["doses"][str(BOUNDARY_DOSE)]["blocks"] for arm in (current, raised))
    above_original = {(w["seed"], w["swapped"]): w["lineages"]["processor"]["absorb"].get("above_32", 0)
                      for w in raised["feeding"] if w["food"] == MIXED_BYPASS}
    blocks = []
    for before, after in zip(baseline_blocks, raised_blocks, strict=True):
        seed = before["seed"]
        require(seed == after["seed"], "uptake arms use different layout blocks")
        contrasts = {key: change_in_share(before["comparisons"][key], after["comparisons"][key])
                     for key in ("mixed_bypass", "yield_sham")}
        mixed, sham = (contrasts[key] for key in ("mixed_bypass", "yield_sham"))
        exercised = [above_original[seed, placement] for placement in (0, 1)]
        blocks.append({
            "seed": seed,
            "mixed_change_pp": None if mixed is None else float(100 * mixed),
            "sham_change_pp": None if sham is None else float(100 * sham),
            "mixed_minus_sham_change_pp": None if mixed is None or sham is None else float(100 * (mixed - sham)),
            "processor_uptake_above_32_by_placement": exercised,
            "higher_cap_gates": after["gates"],
            "eligible": mixed is not None and mixed > 0 and min(exercised) > 0 and after["eligible"],
        })
    return {"id": REGISTRATION.stem, "protocol_sha256": sha256(REGISTRATION), "fixture_sha256": fixture_sha256,
            "nominated": all(block["eligible"] for block in blocks), "blocks": blocks, "arms": arms}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture", type=Path)
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report_path = args.out / "report.json"
    if args.verify:
        saved = json.loads(report_path.read_text(encoding="utf-8"))
        report = evaluate(args.out, saved["fixture_sha256"])
        require(report == saved, "recomputed uptake report differs from archive")
    else:
        binary = args.fixture.resolve(strict=True)
        args.out.mkdir(parents=True)
        report = evaluate(args.out, sha256(binary), binary)
        staged_json(report_path, report)
    print(json.dumps({"id": report["id"], "nominated": report["nominated"],
                      "worlds": sum(arm["worlds"] for arm in report["arms"].values())}, sort_keys=True))


if __name__ == "__main__":
    main()
