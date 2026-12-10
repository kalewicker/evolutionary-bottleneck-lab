#!/usr/bin/env python3
"""Run or audit the B05i-001 native mutation accessibility assay."""

import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import hashlib
from itertools import chain, product
import json
from pathlib import Path
import subprocess

from check_b01_population import Pcg
from run_segments import read_json, require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05i-001.md"
PARENT_SHA256 = "cef8fdbc17f3a8f97fe0c1e1c4126f6b63c153fab40da254645cb4c39820c4b6"
SEEDS = range(72001, 72005)
DRAWS = 8192
ARENA_SEEDS = (62001, 62002)
GATE = 19
POINT_PPM = 5000
STRUCTURAL_PPM = 50000
CONTROL_NAMES = ("processor", "bypass", "mask")
FIELDS = ("raw_ticks", "stage_one_batches", "stage_two_batches", "raw_derived_uptake", "direct_grandchild_tick")
TRIAL_COLUMNS = tuple(f"{key}_{seed}" for seed in ARENA_SEEDS for key in FIELDS)
HEADER = ("kind", "seed", "slot", "attempts", "genome", *TRIAL_COLUMNS)


def instruction(rng):
    opcode = rng.bounded(22)
    return bytes((23 if opcode == 21 else opcode, *(rng.bounded(256) for _ in range(3))))


def native_proposal(parent, rng):
    words = list(parent)
    points = 0
    for site in range(len(words)):
        if rng.bounded(1_000_000) < POINT_PPM:
            words[site] = instruction(rng)
            points += 1
    insertion = rng.bounded(1_000_000) < STRUCTURAL_PPM
    if insertion:
        site = rng.bounded(len(words) + 1)
        words.insert(site, instruction(rng))
    deletion = rng.bounded(1_000_000) < STRUCTURAL_PPM
    if deletion:
        del words[rng.bounded(len(words))]
    return b"".join(words), points + insertion + deletion, deletion and points == 0 and not insertion


def replace_gate(parent, register, immediate):
    words = list(parent)
    words[GATE] = bytes((1, register, immediate >> 8, immediate & 255))
    return b"".join(words)


def assignments(parent):
    yield "processor", 0, 0, 0, b"".join(parent), False
    yield "bypass", 0, 0, 0, replace_gate(parent, 5, 1), False
    mask = b"".join(bytes((0,)) + word[1:] if word[0] == 23 else word for word in parent)
    yield "mask", 0, 0, 0, mask, False
    for site in range(len(parent)):
        yield "deletion", 0, site, 1, b"".join(parent[:site] + parent[site + 1:]), True
    for slot, (register, immediate) in enumerate(product(range(5, 256, 8), (1, 255, 256, 65535))):
        yield "gate-replacement", 0, slot, 1, replace_gate(parent, register, immediate), False
    for seed in SEEDS:
        rng = Pcg(seed, 3)
        for slot in range(DRAWS):
            genome, attempts, deletion_only = native_proposal(parent, rng)
            yield "native", seed, slot, attempts, genome, deletion_only


def trials(row):
    result = []
    for seed in ARENA_SEEDS:
        values = tuple(int(row[f"{key}_{seed}"]) for key in FIELDS)
        raw_ticks, first, second, uptake, grandchild = values
        require(0 < raw_ticks <= 256 and 0 <= grandchild <= 256 and
                0 <= uptake <= 2 * second <= 2 * first, "impossible arena observation")
        result.append(values)
    return tuple(result)


def phenotype(observed, parent):
    viable = all(row[4] > 0 for row in observed)
    raw_positive = sum(row[3] > 0 for row in observed)
    loss = viable and raw_positive == 0
    faster = loss and all(trial[4] < control[4] for trial, control in zip(observed, parent, strict=True))
    return {"viable": viable, "retained": viable and raw_positive == 2, "raw_split": viable and raw_positive == 1,
            "loss": loss, "faster_loss": faster}


def proposal_mass(words, deletion_losses, deletion_faster):
    point = Fraction(POINT_PPM, 1_000_000)
    structural = Fraction(STRUCTURAL_PPM, 1_000_000)
    gate = point * (1 - point) ** (words - 1) * (1 - structural) ** 2 * Fraction(32 * 65535, 22 * 256**3)
    deletion = (1 - point) ** words * (1 - structural) * structural / words
    return {"gate_replacement_only": float(gate), "single_deletion_loss_only": float(deletion * deletion_losses),
            "single_deletion_faster_loss_only": float(deletion * deletion_faster)}


def is_gate_only(parent, genome, attempts):
    offset = 4 * GATE
    if attempts != 1 or len(genome) != len(parent):
        return False
    opcode, register, high, low = genome[offset:offset + 4]
    return (opcode == 1 and register % 8 == 5 and high + low > 0 and
            genome[:offset] == parent[:offset] and genome[offset + 4:] == parent[offset + 4:])


def audit(path):
    cohorts = defaultdict(Counter)
    cached = {}
    controls = {}
    loss_sites, faster_sites = [], []
    native_losses, native_faster = set(), set()
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        require(tuple(reader.fieldnames or ()) == HEADER, "unexpected proposal header")
        first = next(reader)
        parent_bytes = bytes.fromhex(first["genome"])
        require(hashlib.sha256(parent_bytes).hexdigest() == PARENT_SHA256, "wrong processor parent genome")
        parent = tuple(parent_bytes[i:i + 4] for i in range(0, len(parent_bytes), 4))
        parent_trials = trials(first)
        for row, assignment in zip(chain((first,), reader), assignments(parent), strict=True):
            kind, seed, slot, attempts, genome, deletion_only = assignment
            require(set(row) == set(HEADER) and None not in row.values() and
                    (row["kind"], int(row["seed"]), int(row["slot"]), int(row["attempts"]), bytes.fromhex(row["genome"])) ==
                    (kind, seed, slot, attempts, genome), f"proposal differs at {kind} {seed}/{slot}")
            observed = trials(row)
            require(cached.setdefault(genome, observed) == observed, "repeated genome changed its phenotype")
            outcome = phenotype(observed, parent_trials)
            if kind in CONTROL_NAMES:
                controls[kind] = {"trials": [list(trial) for trial in observed], "phenotype": outcome}
            if kind == "gate-replacement":
                require(observed == tuple(map(tuple, controls["bypass"]["trials"])), "gate alias differs from bypass")
            cohort = str(seed) if kind == "native" else kind
            cohorts[cohort].update(draws=1, changed=int(genome != parent_bytes),
                                   deletion_only=int(deletion_only),
                                   deletion_only_loss=int(deletion_only and outcome["loss"]),
                                   gate_replacement_only=int(is_gate_only(parent_bytes, genome, attempts)),
                                   **{name: int(passed) for name, passed in outcome.items()})
            if kind == "deletion" and outcome["loss"]:
                loss_sites.append(slot)
                if outcome["faster_loss"]:
                    faster_sites.append(slot)
            if kind == "native" and outcome["loss"]:
                native_losses.add(genome)
                if outcome["faster_loss"]:
                    native_faster.add(genome)
    require(controls["processor"]["phenotype"]["retained"] and controls["bypass"]["phenotype"]["faster_loss"] and
            controls["mask"]["phenotype"]["loss"] and
            all(trial[4] == masked[4] for trial, masked in zip(parent_trials, controls["mask"]["trials"], strict=True)),
            "authored positive or negative control failed")
    native = {str(seed): dict(cohorts[str(seed)]) for seed in SEEDS}
    native_total = Counter()
    for summary in native.values():
        native_total.update(summary)
    return {"controls": controls, "native_by_seed": native, "native_total": dict(native_total),
            "native_distinct_loss": len(native_losses), "native_distinct_faster_loss": len(native_faster),
            "unique_evaluated_genomes": len(cached), "deletions": dict(cohorts["deletion"]),
            "loss_deletion_sites": loss_sites, "faster_loss_deletion_sites": faster_sites,
            "gate_replacements": dict(cohorts["gate-replacement"]),
            "nominal_proposal_probability": proposal_mass(len(parent), len(loss_sites), len(faster_sites))}


def evaluate(root, fixture_digest):
    observations = root / "proposals.csv"
    return {"id": REGISTRATION.stem, "protocol_sha256": sha256(REGISTRATION), "fixture_sha256": fixture_digest,
            "files": {name: sha256(root / name) for name in ("proposals.csv", "fixture.stderr")}, **audit(observations)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture", type=Path)
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report_path = args.out / "report.json"
    if args.verify:
        archived = read_json(report_path)
        report = evaluate(args.out, archived["fixture_sha256"])
        require(report == archived, "recomputed mutation report differs from archive")
    else:
        binary = args.fixture.resolve(strict=True)
        args.out.mkdir(parents=True)
        with (args.out / "proposals.csv").open("xb") as output, (args.out / "fixture.stderr").open("xb") as errors:
            subprocess.run([binary], check=True, stdout=output, stderr=errors, timeout=60)
        report = evaluate(args.out, sha256(binary))
        staged_json(report_path, report)
    counts = report["native_total"]
    print(json.dumps({"id": report["id"], "draws": counts["draws"], "loss": counts["loss"],
                      "faster_loss": counts["faster_loss"]}, sort_keys=True))


if __name__ == "__main__":
    main()
