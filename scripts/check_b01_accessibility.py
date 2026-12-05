#!/usr/bin/env python3
"""Audit the B01 one-edit probe from its raw trials and saved world."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

WORDS = ((0, 0, 0, 0), (18, 4, 1, 0), (7, 0, 0, 0))
SEEDS = (51001, 51002)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(binary, *args):
    return subprocess.run([binary, *args], capture_output=True, timeout=60)


def successful(binary, *args):
    result = run(binary, *args)
    require(result.returncode == 0 and not result.stderr,
            f"{args[0]} failed: {result.stderr.decode(errors='replace')}")
    return result.stdout


def phenotype(raw):
    trials = raw["trials"]
    require(tuple(trial["seed"] for trial in trials) == SEEDS, "arena seeds disagree")
    for trial in trials:
        require(0 <= trial["grandchild_tick"] <= trial["ticks"] <= 256 and
                trial["uptake_quanta"] >= 0 and trial["peak_signal"] >= 0,
                "invalid trial range")
    flags = {property_name: all(trial[field] > 0 for trial in trials)
             for property_name, field in (("viable", "grandchild_tick"), ("uptake", "uptake_quanta"),
                                          ("emission", "peak_signal"))}
    require(all(raw[name] is value for name, value in flags.items()),
            "raw arena observations disagree with phenotype")
    return flags["viable"], {name for name in ("uptake", "emission") if flags[name]}


def audit(report):
    require(report["schema"] == 1 and report["kernel"] == "explicit-words-v1" and
            report["catalogue"] == "b01-v1" and report["arena_horizon"] == 256, "unexpected assay")
    genome = report["parent_words"]
    viable_parent, parental = phenotype(report["parent"])
    expected = [(index, word) for index, old in enumerate(genome)
                for word in WORDS if tuple(old) != word]
    observed = [(row["site"], tuple(row["replacement"])) for row in report["candidates"]]
    require(expected == observed, "one-edit inventory has missing, extra, or reordered entries")
    results = [phenotype(row["phenotype"]) for row in report["candidates"]]
    headroom = 2 - len(parental)
    viable = sum(v for v, _ in results)
    retained = sum(v and parental <= found for v, found in results)
    gain = sum(v and bool(found - parental) for v, found in results)
    joint = sum(v and parental <= found and bool(found - parental) for v, found in results)
    diagnosis = ("parent_nonviable" if not viable_parent else
                 "catalogue_exhausted" if not headroom else
                 "accessible" if joint else "no_retained_gain_observed")
    expected_summary = dict(headroom=headroom, tested=len(expected), viable=viable,
                            viable_retained=retained, viable_gain=gain, viable_retained_gain=joint,
                            diagnosis=diagnosis)
    require(report["summary"] == expected_summary, "J1 denominator or classification disagrees")
    return dict(zip(observed, results)), expected_summary


def check(binary, root):
    reports = {}
    for name in ("accessible", "exhausted"):
        raw = successful(binary, "b01-probe", "--fixture", name)
        (root / f"{name}.json").write_bytes(raw)
        reports[name] = json.loads(raw)
    accessible, exhausted = reports["accessible"], reports["exhausted"]
    candidates, gain = audit(accessible)
    masked, full = audit(exhausted)
    require(gain["diagnosis"] == "accessible" and full["diagnosis"] == "catalogue_exhausted" and
            0 < full["viable"] < full["tested"], "the two controls were not distinguished")
    require(accessible["parent_words"][1] == list(WORDS[0]) and
            exhausted["parent_words"][1] == list(WORDS[1]) and
            accessible["parent_words"][:1] + accessible["parent_words"][2:] ==
            exhausted["parent_words"][:1] + exhausted["parent_words"][2:],
            "controls differ outside the matched instruction")
    require(candidates[(1, WORDS[1])] == (True, {"uptake", "emission"}) and
            masked[(1, WORDS[0])] == (True, {"uptake"}), "gain or matched ablation failed")
    require(candidates[(0, WORDS[2])] == (False, set()), "stalling mutation scored as viable")
    require(candidates[(0, WORDS[1])] == (True, {"uptake"}),
            "an emission instruction with a zero operand was scored as a new function")

    config = Path(__file__).resolve().parents[1] / "configs/fixtures/replication.toml"
    parent = root / "parent.state"
    successful(binary, "checkpoint", "--config", config, "--out", parent, "--ticks", "8")
    saved = parent.read_bytes()
    first, second = root / "reference.state", root / "after-probe.state"
    reference = successful(binary, "resume", "--checkpoint", parent, "--ticks", "64", "--out", first)
    raw = successful(binary, "b01-probe", "--checkpoint", parent, "--entity", "1")
    (root / "checkpoint-probe.json").write_bytes(raw)
    recovered = json.loads(raw)
    audit(recovered)
    require(recovered["source_tick"] == 8 and recovered["entity"] == 1, "wrong probe source")
    require(run(binary, "b01-probe", "--checkpoint", parent, "--entity", "9999").returncode == 2,
            "an absent entity received an assay")
    continuation = successful(binary, "resume", "--checkpoint", parent, "--ticks", "64", "--out", second)
    require(saved == parent.read_bytes() and first.read_bytes() == second.read_bytes() and
            reference == continuation, "probing changed the saved trajectory")
    summary = {
        "controls": {"accessible": gain, "exhausted": full},
        "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "parent_checkpoint_sha256": hashlib.sha256(saved).hexdigest(),
        "continuation_sha256": hashlib.sha256(first.read_bytes()).hexdigest(),
    }
    (root / "verification.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Verified B01 controls: {gain['viable_retained_gain']}/{gain['tested']} retained gains, "
          f"{full['viable_retained_gain']}/{full['tested']} at catalogue exhaustion. "
          "Checkpoint probe preserved state and replay.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        output = args.out.resolve()
        output.mkdir(parents=True)
        check(args.binary.resolve(), output)
    else:
        with tempfile.TemporaryDirectory(prefix="ebl-b01-check-") as folder:
            check(args.binary.resolve(), Path(folder))


if __name__ == "__main__":
    main()
