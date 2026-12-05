#!/usr/bin/env python3
"""Run the fixed B01b-001 population calibration and preserve all scheduled windows."""

import argparse
import json
from pathlib import Path
import subprocess
import time

from check_b01_population import audit
from run_segments import FILES, registration_at, require, sha256, staged_json, start, verified_chain

REGISTRATION = Path(__file__).resolve().parents[1] / "protocols/B01b-001.json"


def config_text(seed, protocol):
    return (
        f'schema_version = 1\nseed = {seed}\nfounder_program = 2\nticks = {protocol["checkpoint_ticks"][-1]}\n'
        "[world]\n" + "".join(f"{name} = {value}\n" for name, value in protocol["world"].items())
    )


def collect(binary, folder, commit, protocol, seed):
    folder.mkdir()
    state = commit.checkpoint
    digest = sha256(state)
    require(digest == commit.manifest["sha256"][FILES[0]], "source checkpoint hash mismatch")
    count, edits = protocol["entities"], protocol["edits_per_operator"]
    started = time.monotonic()
    with (folder / "probe.json").open("xb") as raw, (folder / "probe.stderr").open("xb") as err:
        subprocess.run([binary, "b01-population", "--checkpoint", state, "--entities", str(count),
                        "--edits-per-operator", str(edits), "--seed", str(seed)],
                       stdout=raw, stderr=err, check=True, timeout=protocol["probe_timeout_seconds"])
    report = audit(state, json.loads((folder / "probe.json").read_bytes()), count, edits, seed)
    require(sha256(state) == digest, "probe altered the source checkpoint")
    row = {**report, "status": "verified" if report["live_entities"] else "extinct",
           "probe_seed": seed, "commit_sha256": commit.digest, "checkpoint_sha256": digest,
           "probe_wall_seconds": time.monotonic() - started}
    staged_json(folder / "result.json", row)
    return row


def run(binary, out, protocol):
    rows = []
    ticks = protocol["checkpoint_ticks"]
    require(ticks == list(range(ticks[0], ticks[-1] + 1, ticks[0])),
            "calibration requires evenly spaced published ticks")
    for block, seed in enumerate(protocol["world_seeds"]):
        folder = out / f"seed-{seed}"
        folder.mkdir()
        config = folder / "world.toml"
        config.write_text(config_text(seed, protocol), encoding="utf-8")
        trajectory = folder / "trajectory"
        commits = {}
        failure = None
        try:
            start(trajectory, binary, config, ticks[-1], ticks[0])
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            failure = str(error)
            (folder / "trajectory.error.txt").write_text(failure + "\n", encoding="utf-8")
        try:
            registration, digest = registration_at(trajectory)
            chain, _ = verified_chain(trajectory, registration, digest)
            commits = {entry.manifest["end_tick"]: entry for entry in chain}
        except (OSError, ValueError, KeyError) as error:
            failure = str(error)
        for tick in ticks:
            base = {"world_seed": seed, "tick": tick}
            if tick not in commits:
                rows.append({**base, "status": "missing", "detail": failure})
                continue
            folder_out = folder / f"tick-{tick}"
            try:
                probe_seed = protocol["probe_seed_base"] + 4096 * block + tick
                row = collect(binary, folder_out, commits[tick], protocol, probe_seed)
            except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as error:
                row = {"status": "failed", "detail": str(error)}
            rows.append({**base, **row})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    binary, out = args.binary.resolve(), args.out.resolve()
    protocol = json.loads(REGISTRATION.read_bytes())
    out.mkdir(parents=True)
    (out / "registration.json").write_bytes(REGISTRATION.read_bytes())
    staged_json(out / "provenance.json", {"binary_sha256": sha256(binary),
                                         "registration_sha256": sha256(REGISTRATION)})
    rows = run(binary, out, protocol)
    staged_json(out / "windows.json", rows)
    valid = [row for row in rows if row["status"] in ("verified", "extinct")]
    fields = ("sampled", "attempts_with_viable_parent_and_headroom", "viable_edits_with_headroom",
              "retained_gains_with_headroom", "valid_attempts", "invalid_attempts", "arena_ticks")
    totals = {name: sum(row[name] for row in valid) for name in fields}
    print(json.dumps({"verified_windows": len(valid), "scheduled_windows": len(rows), **totals},
                     sort_keys=True))
    return int(len(valid) != len(rows))


if __name__ == "__main__":
    raise SystemExit(main())
