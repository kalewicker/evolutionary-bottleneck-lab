#!/usr/bin/env python3
"""Audit a B01 population report against its checkpoint and seeded challenge."""

import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import tempfile

from check_b01_accessibility import phenotype, require, run, successful

MASK = (1 << 64) - 1
OPERATIONS = ("substitution", "insertion", "deletion")


class Pcg:
    def __init__(self, seed, domain, *, derived=True):
        if derived:
            mix = (seed + domain * 0x9E3779B97F4A7C15) & MASK
            mix = ((mix ^ (mix >> 30)) * 0xBF58476D1CE4E5B9) & MASK
            mix = ((mix ^ (mix >> 27)) * 0x94D049BB133111EB) & MASK
            seed = mix ^ (mix >> 31)
        self.state = 0
        self.increment = (domain << 1) | 1
        self.next()
        self.state = (self.state + seed) & MASK
        self.next()

    def next(self):
        old = self.state
        self.state = (old * 6364136223846793005 + self.increment) & MASK
        bits = (((old >> 18) ^ old) >> 27) & 0xFFFFFFFF
        shift = old >> 59
        return ((bits >> shift) | (bits << ((-shift) & 31))) & 0xFFFFFFFF

    def bounded(self, bound):
        threshold = (1 << 32) % bound
        draw = self.next()
        while draw < threshold:
            draw = self.next()
        return draw % bound

    def word(self):
        return [self.bounded(bound) for bound in (21, 256, 256, 256)]


def checkpoint_genomes(path):
    data = path.read_bytes()
    signature, version, vm = struct.unpack_from("<8sII", data)
    require(signature == b"EBLSTATE" and version in (1, 2) and vm == 1,
            "unexpected checkpoint format")
    width, height = struct.unpack_from("<II", data, 16)
    tick, = struct.unpack_from("<Q", data, 80)
    offset = 216 + 16 * width * height
    count, = struct.unpack_from("<I", data, offset)
    offset += 4
    genomes = {}
    for _ in range(count):
        entity, = struct.unpack_from("<Q", data, offset)
        offset += 80
        for field in ("memory", "stack", "genome", "buffer"):
            length, = struct.unpack_from("<I", data, offset)
            offset += 4
            if field == "genome":
                genomes[entity] = [list(data[i:i + 4]) for i in range(offset, offset + 4 * length, 4)]
            offset += 4 * length
    if version == 2:
        require(struct.unpack_from("<I", data, offset)[0] in (1, 2), "invalid checkpoint treatment")
        offset += 4
    require(offset == len(data) - 4 and len(genomes) == count, "checkpoint inventory mismatch")
    return tick, genomes


def expected_edits(genome, per_operator, rng):
    size = len(genome)
    for operation in OPERATIONS:
        for _ in range(per_operator):
            if (operation, size) in (("insertion", 1024), ("deletion", 4)):
                yield operation, None, None
                continue
            site = rng.bounded(size + (operation == "insertion"))
            word = None if operation == "deletion" else rng.word()
            while operation == "substitution" and word == genome[site]:
                word = rng.word()
            yield operation, site, word


def audit(path, report, count, per_operator, seed):
    tick, genomes = checkpoint_genomes(path)
    require((report["schema"], report["catalogue"], report["kernel"]) ==
            (1, "b01-v1", "stratified-one-edit-v1"), "unexpected population assay")
    require((report["source_tick"], report["live_entities"], report["requested_entities"],
             report["per_operator"], report["seed"], report["arena_horizon"]) ==
            (tick, len(genomes), count, per_operator, seed, 256), "source or registration mismatch")
    expected_size = min(count, len(genomes))
    selection = Pcg(seed, 4)
    edits = Pcg(seed, 5)
    ids = sorted(genomes)
    for i in range(expected_size):
        j = i + selection.bounded(len(ids) - i)
        ids[i], ids[j] = ids[j], ids[i]
    samples = report["samples"]
    require([s["entity"] for s in samples] == ids[:expected_size], "entity sample disagrees")
    categories = Counter({name: 0 for name in ("parent_nonviable", "catalogue_exhausted",
                                              "accessible", "no_retained_gain_observed")})
    pooled = Counter({name: 0 for name in ("attempts_with_viable_parent_and_headroom",
                                          "viable_edits_with_headroom", "retained_gains_with_headroom",
                                          "invalid_attempts_with_headroom",
                                          "valid_attempts", "invalid_attempts", "arena_ticks")})
    union = set()
    sampled_genotypes = set()
    for sample in samples:
        genome = genomes[sample["entity"]]
        require(sample["parent_words"] == genome, "sampled parent genome disagrees with checkpoint")
        sampled_genotypes.add(tuple(tuple(word) for word in genome))
        viable_parent, parental = phenotype(sample["parent"])
        pooled["arena_ticks"] += sum(t["ticks"] for t in sample["parent"]["trials"])
        if viable_parent:
            union |= parental
        attempts = sample["edits"]
        expected = list(expected_edits(genome, per_operator, edits))
        require([(r["operation"], r["site"], r["word"]) for r in attempts] == expected,
                "seeded mutation inventory disagrees")
        counts = Counter({key: 0 for key in ("viable", "viable_retained", "viable_gain",
                                              "viable_retained_gain")})
        invalid = 0
        for attempt in attempts:
            trial = attempt["phenotype"]
            if attempt["site"] is None:
                require(trial is None, "invalid structural attempt was scored")
                invalid += 1
                continue
            viable, found = phenotype(trial)
            pooled["valid_attempts"] += 1
            pooled["arena_ticks"] += sum(t["ticks"] for t in trial["trials"])
            gained = bool(found - parental)
            kept = parental <= found
            counts["viable"] += viable
            counts["viable_retained"] += viable and kept
            counts["viable_gain"] += viable and gained
            counts["viable_retained_gain"] += viable and kept and gained
        headroom = 2 - len(parental)
        pooled["invalid_attempts"] += invalid
        if viable_parent and headroom:
            pooled["attempts_with_viable_parent_and_headroom"] += len(attempts)
            pooled["invalid_attempts_with_headroom"] += invalid
            pooled["viable_edits_with_headroom"] += counts["viable"]
            pooled["retained_gains_with_headroom"] += counts["viable_retained_gain"]
        status = ("parent_nonviable" if not viable_parent else
                  "catalogue_exhausted" if headroom == 0 else
                  "accessible" if counts["viable_retained_gain"] else "no_retained_gain_observed")
        categories[status] += 1
        require(sample["summary"] == dict(counts, tested=len(attempts), headroom=headroom,
                                          diagnosis=status), "accessibility totals disagree")
    return {"sampled": len(samples), "live_entities": len(genomes),
            "distinct_sampled_genotypes": len(sampled_genotypes), "parent_categories": categories,
            "viable_parent_catalogue": sorted(union), **pooled}


def probe(binary, path, count, per_operator, seed):
    return successful(binary, "b01-population", "--checkpoint", path, "--entities", str(count),
                      "--edits-per-operator", str(per_operator), "--seed", str(seed))


def check(binary, root):
    config = Path(__file__).resolve().parents[1] / "configs/fixtures/replication.toml"
    source = root / "source.state"
    successful(binary, "checkpoint", "--config", config, "--out", source, "--ticks", "0")
    before = source.read_bytes()
    raw = probe(binary, source, 16, 4, 151)
    summary = audit(source, json.loads(raw), 16, 4, 151)
    require(summary["sampled"] == 4 and summary["valid_attempts"] == 48,
            "small population probe changed the denominator")
    require(probe(binary, source, 16, 4, 151) == raw and source.read_bytes() == before,
            "probe changed input or its deterministic output")
    require(run(binary, "b01-population", "--checkpoint", source, "--entities", "0",
                "--edits-per-operator", "4", "--seed", "151").returncode == 2,
            "zero sample request was accepted")

    dry_config = root / "dry.toml"
    dry_config.write_text("schema_version = 1\nticks = 256\n[world]\ninflux = 0\n", encoding="utf-8")
    dry = root / "dry.state"
    successful(binary, "checkpoint", "--config", dry_config, "--out", dry)
    extinct = audit(dry, json.loads(probe(binary, dry, 16, 4, 151)), 16, 4, 151)
    require(extinct["sampled"] == extinct["live_entities"] == extinct["valid_attempts"] == 0,
            "extinct checkpoint produced assay attempts")
    print("Verified entity sampling, seeded edits, fixed denominators and extinct checkpoint handling.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ebl-b01-population-") as folder:
        check(args.binary.resolve(), Path(folder))


if __name__ == "__main__":
    main()
