#!/usr/bin/env python3
"""Run or audit the B05l-001 full processing-retention census."""

import argparse
from bisect import bisect_right
from collections import Counter
from fractions import Fraction
import hashlib
from itertools import accumulate, product
import json
from math import comb
from pathlib import Path

from calibrate_b05 import measurable_loss, observe, read_processing_checkpoint
from calibrate_b05_population import ARMS, OBSERVATIONS, SAMPLE, SEEDS, SITES, evaluate as verify_parent, probe_seed
from calibrate_b05_transition import run_command
from run_segments import FILES, read_json, require, sha256, staged_json

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols" / "B05l-001.md"
INVENTORY_SHA256 = "970dd8c6ab3c9afbafd00e268d638854a883ac02440774818da99f399158624b"
CENSUS_SIZE = 256


def sampling_weights(window, *, reference=False):
    population = window["population"]
    viable = window["direct_viable"]
    retained = window["retained_processing"]
    loss, nonviable = viable - retained, population - viable
    sample = min(SAMPLE, population)
    weights = Counter()
    for viable_draw in range(max(16, sample - nonviable), min(viable, sample) + 1):
        for retained_draw in range(max(0, viable_draw - loss), min(retained, viable_draw) + 1):
            share = Fraction(retained_draw, viable_draw)
            if reference and share < Fraction(3, 4):
                continue
            weights[share] += (comb(retained, retained_draw) * comb(loss, viable_draw - retained_draw) *
                               comb(nonviable, sample - viable_draw))
    return weights, comb(population, sample)


def sampled_pass_probability(windows):
    reference, endpoint = windows[0], windows[-1]
    if not (all(row["status"] == "observed" for row in windows) and
            min(reference["descendant_births"], endpoint["descendant_births"]) >= 16):
        return Fraction(0)
    before, total_before = sampling_weights(reference, reference=True)
    after, total_after = sampling_weights(endpoint)
    shares = sorted(after)
    cumulative = [0, *accumulate(after[share] for share in shares)]
    passes = sum(weight * cumulative[bisect_right(shares, share - Fraction(1, 4))]
                 for share, weight in before.items())
    return Fraction(passes, total_before * total_after)


def summarize_loss(rows, genomes, alleles, phenotypes):
    loss = Counter()
    exact_loss = dict.fromkeys(SITES, 0)
    split = 0
    for row in rows:
        genome = genomes[row["entity"]]
        trials = row["trials"]
        require(phenotypes.setdefault(genome, trials) == trials, "same genome produced different arena observations")
        if all(trial["direct_grandchild_tick"] > 0 for trial in trials):
            raw_positive = sum(trial["raw_derived_uptake"] > 0 for trial in trials)
            split += raw_positive == 1
            if raw_positive == 0:
                loss[genome] += 1
                if genome in alleles:
                    exact_loss[alleles[genome]] += 1
    return {"both_raw_loss": sum(loss.values()), "raw_split": split, "exact_deletion_loss_carriers": exact_loss,
            "loss_genotypes": [{"genome_sha256": hashlib.sha256(genome).hexdigest(), "carriers": count}
                               for genome, count in sorted(loss.items())]}


def assess_census(census, checkpoint, sampling_seed, alleles, phenotypes):
    counts = observe(census, checkpoint, CENSUS_SIZE, sampling_seed, uptake_cap=48)
    require(counts["sampled"] == counts["population"], "incomplete census")
    genomes = read_processing_checkpoint(checkpoint).genomes
    loss = summarize_loss(census["rows"], genomes, alleles, phenotypes)
    require(counts["direct_viable"] == counts["retained_processing"] + loss["both_raw_loss"] + loss["raw_split"],
            "viable census categories do not reconcile")
    return counts, loss


def census_window(folder, source, original_counts, seed, alleles, phenotypes, binary):
    tick = original_counts["tick"]
    checkpoint = source / FILES[0]
    archived = source / "probe.json"
    output = folder / "census.json"
    errors = folder / "probe.stderr"
    before = sha256(checkpoint)
    sampling_seed = probe_seed(seed, tick)
    if binary is not None:
        folder.mkdir(parents=True)
        run_command(binary, ["b05-probe", "--checkpoint", checkpoint, "--entities", str(CENSUS_SIZE),
                             "--seed", str(sampling_seed), "--uptake-cap", "48"], output, errors)
    require(sha256(checkpoint) == before, "census changed its source checkpoint")
    census = read_json(output)
    original = read_json(archived)
    require(census["rows"][:len(original["rows"])] == original["rows"], "census disagrees with the archived sample")
    counts, loss = assess_census(census, checkpoint, sampling_seed, alleles, phenotypes)
    require(counts["population"] == original_counts["population"], "census coverage differs from archived sample")
    return {"tick": tick, "status": original_counts["status"], "descendant_births": original_counts["descendant_births"],
            **counts, **loss, "archived_sample": {key: original_counts[key] for key in counts},
            "files": {"checkpoint": before, "archived_probe": sha256(archived), "census": sha256(output),
                      "stderr": sha256(errors)}}


def retention_drop(windows):
    before, after = windows[0], windows[-1]
    if not before["direct_viable"] or not after["direct_viable"]:
        return None
    shares = [Fraction(row["retained_processing"], row["direct_viable"]) for row in (before, after)]
    return float(100 * (shares[0] - shares[1]))


def evaluate(root, archive, worker_digest, binary=None):
    previous_path = archive / "report.json"
    previous = read_json(previous_path)
    require(previous == verify_parent(archive, previous["worker_sha256"]), "parent B05k archive did not verify")
    sources = previous["worlds"]
    inventory = []
    for key, world in sorted(sources.items()):
        require(world["status"] == "complete" and tuple(row["tick"] for row in world["windows"]) == OBSERVATIONS,
                "parent observation inventory differs")
        for tick in OBSERVATIONS:
            files = world["files"][str(tick)]
            inventory.append(f"{key} {tick} {files[FILES[0]]} {files['probe.json']}\n")
    require(hashlib.sha256("".join(inventory).encode("ascii")).hexdigest() == INVENTORY_SHA256,
            "census requires the registered B05k observation inventory")
    plan = {"source_report_sha256": sha256(previous_path), "source_inventory_sha256": INVENTORY_SHA256,
            "checkpoints": len(inventory), "requested": CENSUS_SIZE, "uptake_cap": 48, "worker_sha256": worker_digest}
    if binary is not None:
        staged_json(root / "plan.json", plan)
    require(read_json(root / "plan.json") == plan, "census plan differs")
    worlds, phenotypes = {}, {}
    for seed, arm in product(SEEDS, ARMS):
        name = f"{seed}-{arm}"
        source = archive / name
        parent = read_processing_checkpoint(source / "anchor.state").genomes[1]
        alleles = {parent[:4 * site] + parent[4 * (site + 1):]: label for label, site in SITES.items()}
        sample = sources[name]["windows"]
        windows = [census_window(root / name / str(row["tick"]), source / str(row["tick"]), row,
                                 seed, alleles, phenotypes, binary) for row in sample]
        probability = sampled_pass_probability(windows)
        worlds[name] = {"windows": windows, "archived_sample_passed": sources[name]["measurable_loss"],
                        "census_crosses_threshold": measurable_loss(windows), "sample_loss_pp": retention_drop(sample),
                        "census_loss_pp": retention_drop(windows),
                        "fresh_sample_pass_probability": float(probability),
                        "fresh_sample_pass_fraction": [probability.numerator, probability.denominator]}
    return {"id": REGISTRATION.stem, "protocol_sha256": sha256(REGISTRATION), "worker_sha256": worker_digest,
            "plan_sha256": sha256(root / "plan.json"), "checkpoints": len(inventory),
            "organisms_assayed": sum(row["sampled"] for world in worlds.values() for row in world["windows"]),
            "unique_genomes_assayed": len(phenotypes),
            "native_censuses_crossing_threshold": sum(world["census_crosses_threshold"] for name, world in worlds.items()
                                                      if name.endswith("-native")), "worlds": worlds}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--binary", type=Path)
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report_path = args.out / "report.json"
    if args.verify:
        saved = read_json(report_path)
        report = evaluate(args.out, args.archive, saved["worker_sha256"])
        require(report == saved, "recomputed census differs from archive")
    else:
        binary = args.binary.resolve(strict=True)
        args.out.mkdir(parents=True)
        report = evaluate(args.out, args.archive, sha256(binary), binary)
        staged_json(report_path, report)
    keys = ("id", "checkpoints", "organisms_assayed", "native_censuses_crossing_threshold")
    print(json.dumps({key: report[key] for key in keys}, sort_keys=True))


if __name__ == "__main__":
    main()
