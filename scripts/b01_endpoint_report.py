#!/usr/bin/env python3
"""Verify seeded B01 endpoint draws and aggregate raw per-genome observations."""

import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from check_b01_accessibility import phenotype, require
from check_b01_population import Pcg, checkpoint_genomes

DEPTHS = (1, 2, 4)


def common_draw(parent, k, cap, rng):
    mutant = parent.copy()
    valid = True
    for _ in range(k):
        op = rng.bounded(3)
        length = len(mutant)
        if (op, length) in ((1, cap), (2, 4)):
            valid = False
            continue
        site = rng.bounded(length + (op == 1))
        if op == 0:
            word = rng.word()
            while word == mutant[site]:
                word = rng.word()
            mutant[site] = word
        elif op == 1:
            mutant.insert(site, rng.word())
        else:
            del mutant[site]
    return mutant, k, valid


def native_draw(parent, cap, ppm, policy, rng):
    mutant = parent.copy()
    attempts = 0
    for site in range(len(mutant)):
        if ppm[0] and rng.bounded(1_000_000) < ppm[0]:
            mutant[site] = rng.word()
            attempts += 1
    if ppm[1] and rng.bounded(1_000_000) < ppm[1]:
        attempts += 1
        if policy == 0:
            mutant.insert(rng.bounded(len(mutant) + 1), rng.word())
        else:
            size = 2 + rng.bounded(min(len(mutant), 8) - 1)
            gap = rng.bounded(len(mutant) + 1)
            source = rng.bounded(len(mutant) - size + 1)
            payload_rng = Pcg(rng.next(), 1, derived=False)
            payload = mutant[source:source + size] if policy == 2 else [
                payload_rng.word() for _ in range(size)
            ]
            mutant[gap:gap] = payload
    if ppm[2] and rng.bounded(1_000_000) < ppm[2]:
        attempts += 1
        del mutant[rng.bounded(len(mutant))]
    return mutant, attempts, 4 <= len(mutant) <= cap


def score(counts, row, expected, parent, parent_trial):
    mutant, edits, valid = expected
    changed = mutant != parent
    result = row["phenotype"]
    require((row["edits"], row["final_length"], row["changed"], result is not None) ==
            (edits, len(mutant), changed, valid), "endpoint draw disagrees with its seeded mutation")
    counts["draws"] += 1
    counts["changed"] += changed
    if not valid:
        counts["structurally_invalid"] += 1
        return
    require(changed or parent_trial == result, "unchanged candidate disagrees with its parent")
    viable, observed = phenotype(result)
    _, baseline = phenotype(parent_trial)
    gained = bool(observed - baseline)
    retained = baseline <= observed
    counts["viable"] += viable
    counts["viable_retained"] += viable and retained
    counts["viable_gain"] += viable and gained
    counts["viable_retained_gain"] += viable and gained and retained


def tally():
    return Counter({key: 0 for key in ("draws", "changed", "structurally_invalid", "viable",
                                      "viable_retained", "viable_gain", "viable_retained_gain")})


def audit_endpoint(checkpoint, report, entities, draws, seed):
    tick, genomes = checkpoint_genomes(checkpoint)
    data = checkpoint.read_bytes()
    cap, = struct.unpack_from("<I", data, 32)
    ppm = struct.unpack_from("<III", data, 68)
    version, = struct.unpack_from("<I", data, 8)
    policy = struct.unpack_from("<I", data, len(data) - 8)[0] if version == 2 else 0
    require((report["schema"], report["catalogue"], report["common_kernel"], report["native_kernel"]) ==
            (1, "b01-v1", "uniform-unit-edit-v1", "birth-mutation-v1"), "unknown endpoint protocol")
    require((report["source_tick"], report["live_entities"], report["requested_entities"],
             report["draws"], report["seed"], report["arena_horizon"], report["max_genome"],
             report["insertion_policy"], report["mutation_ppm"]) ==
            (tick, len(genomes), entities, draws, seed, 256, cap, policy, list(ppm)),
            "endpoint input differs from checkpoint or requested observation")
    selected, common_rng, native_rng = Pcg(seed, 4), Pcg(seed, 6), Pcg(seed, 7)
    expected = sorted(genomes)
    count = min(entities, len(genomes))
    for i in range(count):
        j = i + selected.bounded(len(expected) - i)
        expected[i], expected[j] = expected[j], expected[i]
    require([sample["entity"] for sample in report["samples"]] == expected[:count], "wrong endpoint sample")
    common = {str(k): tally() for k in DEPTHS}
    native = {key: tally() for key in ("0", "1", "2", "4", "other", "all")}
    edit_counts = Counter()
    viable_parents = 0
    viable_with_headroom = 0
    for sample in report["samples"]:
        parent = genomes[sample["entity"]]
        base = sample["parent"]
        require(sample["parent_words"] == parent, "wrong genome in endpoint sample")
        viable, observed = phenotype(base)
        viable_parents += viable
        viable_with_headroom += viable and len(observed) < 2
        require([bin["k"] for bin in sample["common"]] == list(DEPTHS), "wrong common edit depths")
        for bin in sample["common"]:
            k = bin["k"]
            require(len(bin["draws"]) == draws, "common sample count differs")
            for row in bin["draws"]:
                score(common[str(k)], row, common_draw(parent, k, cap, common_rng), parent, base)
        require(len(sample["native"]) == draws, "native sample count differs")
        for row in sample["native"]:
            expected_draw = native_draw(parent, cap, ppm, policy, native_rng)
            k = str(expected_draw[1])
            edit_counts[k] += 1
            score(native[k if k in native else "other"], row, expected_draw, parent, base)
    for name, counts in native.items():
        if name != "all":
            native["all"].update(counts)
    for counts in (*common.values(), *native.values()):
        counts["J"] = counts["viable_retained_gain"] / counts["draws"] if counts["draws"] else None
    return {"sampled": count, "viable_parents": viable_parents, "viable_parents_with_headroom": viable_with_headroom,
            "common": common, "native": native, "native_edit_count": edit_counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--entities", required=True, type=int)
    parser.add_argument("--draws", required=True, type=int)
    parser.add_argument("--seed", required=True, type=int)
    args = parser.parse_args()
    result = audit_endpoint(args.checkpoint, json.loads(args.report.read_bytes()),
                            args.entities, args.draws, args.seed)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
