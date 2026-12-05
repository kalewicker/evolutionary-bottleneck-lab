#!/usr/bin/env python3
"""Exercise a full engineering fork-to-report path and the registered missingness rule."""

import argparse
from pathlib import Path
import tempfile
import time

from check_segment_recovery import registration_config
from e04_b01 import Ancestor, REGISTRATION, contrast, execute, summarize
from run_segments import read_json, registration_at, require, sha256, start, verified_chain


def check(binary, root):
    settings = root / "world.toml"
    registration_config(settings)
    source = root / "ancestor"
    protocol = read_json(REGISTRATION)
    protocol.update(ticks=[128, 192, 256], segment_ticks=64, sample_size=4, draws=8,
                    worker_sha256=sha256(binary))
    start(source, binary, settings, 128, 64)
    reg, digest = registration_at(source)
    chain, _ = verified_chain(source, reg, digest)
    last = chain[-1]
    parent = Ancestor(source, last.checkpoint, last.digest, sha256(last.checkpoint))
    seed = 47001
    block = root / f"seed-{seed}"
    block.mkdir()
    started = time.monotonic()
    for code, policy in protocol["arms"].items():
        execute(binary, block / code, parent, protocol, seed, policy)
    observed = summarize(root, {seed: parent}, protocol)
    arms = observed["blocks"][0]["arms"]
    for name, arm in arms.items():
        statuses = [row["status"] if "detail" not in row else row["detail"] for row in arm["observations"]]
        require(arm["committed_through"] == 256 and all(
            row["status"] == "observed" for row in arm["observations"]),
            f"fixture arm {name} did not complete: {arm['launch']}, {statuses}")
    require(observed["contrasts"]["D-S"]["mean"] == arms["D"]["endpoint"] - arms["S"]["endpoint"],
            "fixture paired contrast disagrees with endpoint counts")
    missing = [
        {"arms": {"D": {"endpoint": 0.0}, "S": {"endpoint": 0.25}}},
        {"arms": {"D": {"endpoint": None}, "S": {"endpoint": 0.25}}},
    ]
    result = contrast(missing, "D", "S", protocol["bootstrap"])
    require(result == {"differences": [-0.25, None], "mean": None, "interval": None,
                       "identified_bounds": [-0.25, 0.25]},
            "missing observation was confused with a measured zero")
    print(f"Verified engineering fork-to-report path and missingness in {time.monotonic()-started:.3f} seconds.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ebl-e04-check-") as folder:
        check(args.binary.resolve(), Path(folder))


if __name__ == "__main__":
    main()
