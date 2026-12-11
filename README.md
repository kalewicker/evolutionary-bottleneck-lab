# Evolutionary Bottleneck Laboratory

A headless C++20 program ecology for paired experiments on artificial evolution. The initial implementation includes the VM, paid reproduction, deterministic scheduling, baseline mutation, and an exact resource ledger. The development fixture starts with a hand-authored replicator and checks that its descendants reproduce under the same instruction and energy rules.

## Build and run

From this directory, with CMake 3.24 or later, Make, and a C++20 compiler:

```sh
cmake --preset debug
cmake --build --preset debug --parallel
ctest --preset debug
build/debug/ebl validate --config configs/fixtures/replication.toml
build/debug/ebl fixture --config configs/fixtures/replication.toml
```

The `release` preset builds an optimized binary. The `sanitize` preset enables ASan and UBSan with Clang or GCC. The scaffold has no external library dependencies.

The fixture prints one CSV result and returns success if an offspring produces another generation, the population survives to the fixed horizon, and the ledger balances at every tick. The all-source food map is a development positive control.

## E01 calibration

The [original founder](docs/E01-001-closeout.md) failed the multigeneration viability gate on the sparse food map. The [foraging founder](docs/E01-002-closeout.md) sustained reproduction in all 36 runs, qualifying 8 quanta per source per tick as the candidate regime for E03.

To reproduce the fixed panel in a fresh output directory, use Python 3.10 or later with the Release build:

```sh
cmake --preset release
cmake --build --preset release --parallel
python3 scripts/run_e01.py --registration E01-002 --binary build/release/ebl --out runs/E01-002-replay
```

Select `E01-001` to replay the original founder panel in a separate results directory. The runner requires a fresh output directory and records every assigned case. `ebl calibrate --config PATH` returns zero for completed observations, including extinction and non-establishment.

- [VM and energy rules](docs/vm-spec.md)
- [Implementation gates and revised experimental contracts](docs/experimental-contracts.md)

## Checkpoint replay

Use `checkpoint`, `inspect`, and `resume` to save a world, read its final metrics, and fork an independent continuation. Each checkpoint and resume command streams per-tick metrics as CSV. See the [format and CLI examples](docs/checkpoint-v1.md).

The [E02a replay panel](docs/E02a-001-closeout.md) verified eight no-op forks over 10,000 continuation ticks each. To reproduce it with Python 3.10 or later and the Release binary:

```sh
python3 scripts/check_replay.py --full --binary build/release/ebl --out runs/E02a-001-replay
```

## Recoverable runs

The [segment runner](docs/segment-commits.md) publishes checkpoints, lifecycle events, and metrics in one commit per segment. Resume verifies the saved chain and continues from its last published tick. Fork creates an independent no-op branch from a pinned ancestral commit. [E02b](docs/E02b-001-closeout.md) verified nine process-termination cases, and [E02c](docs/E02c-001-closeout.md) verified shared ancestry and independent branch recovery.

## B01 accessibility

The [one-edit probe](docs/b01-accessibility.md) evaluates food uptake, signal emission and faithful reproduction on authored controls or a selected checkpoint entity. The [B01a report](docs/B01a-001-closeout.md) documents the retained-gain and catalogue-exhaustion checks.

The [population calibration](docs/B01b-001-closeout.md) verified the broader one-edit challenge on four baseline worlds and kept population eligibility pending a registered E03 rule.

The [registered E03 baseline panel](docs/E03-B01-001-closeout.md) qualified eight individual ancestors across three settings. No setting produced the eight required for a single-setting E04 cohort.

The [fresh half-rate panel](docs/E03-B01-002-closeout.md) qualified 12 of 24 worlds and nominated eight checkpoints in registered seed order for E04.

The [B01 insertion arms](docs/b01-treatments.md) support treatment assignment at a pinned fork. The readiness fixture verified matched birth attempts and replayed all eight nominated ancestors under the unchanged arm through their archived final segment.

The [E04 readiness report](docs/B01d-001-closeout.md) verifies the archived-worker handoff and the common and native endpoint probes.

The [E04 matched insertion pilot](docs/E04-B01-001-closeout.md) completed all 24 branches. Duplication produced four additional qualifying endpoint gains over the sham across 8,192 scheduled slots per arm.

## B05 processing

The [processing fixture](docs/B05a-001-closeout.md) verified paid two-stage resource conversion against masked founders and two direct-food controls. See the [recipe and accounting contract](docs/b05-processing.md).

The [B05 loss calibration](docs/B05b-001-closeout.md) verified the mixed-food transition and its direct-food sham. All dense direct-food worlds saturated before the endpoint.

The [fixed-lifespan follow-up](docs/B05b-002-closeout.md) restored reproductive turnover in all 12 worlds. No world cleared the registered processing-loss floor.

The [one-edit bypass fixture](docs/B05c-001-closeout.md) measured a reproductive advantage for bypassing processing on direct food and for retaining processing on raw-only food. The proposed late-phase mix produced the same birth counts as direct food.

The [mixed-food screen](docs/B05d-001-closeout.md) completed 176 worlds. No tested ration both supported bypass reproduction and gave the processor the required advantage over the bypass.

The [boundary test](docs/B05d-002-closeout.md) filled the gap at 5 direct + 11 raw. Both lineages reproduced, and processors accounted for 48.2–49.2% of births against the bypass across four fresh blocks.

The [feeding diagnosis](docs/B05e-001-closeout.md) replayed the boundary panel. Local raw stock limited about half of processor stage-one calls, while processors reached the uptake ceiling on 99.89% of calls against the bypass.

The [uptake ceiling test](docs/B05f-001-closeout.md) raised the cap from 32 to 48 and passed all four blocks at 5 direct + 11 raw. Processor birth share reached 58.1–59.2% by block, mainly because bypass births fell.

In the [staged transition](docs/B05g-001-closeout.md), mixed food raised the processor's late birth share by 2.1–5.4 percentage points over the yield sham. Its share reached 33.2–38.6%, below the 55% gate in all four blocks.

The [delayed reversal diagnosis](docs/B05h-001-closeout.md) continued every staged branch to 512 ticks at its final ration. Processor birth share reached 40.4–47.4% in the added window. The bypass stayed ahead in every block.

The [native mutation assay](docs/B05i-001-closeout.md) found 257 viable processing-loss proposals among 32,768 draws from the cap-48 processor. Of those, 109 reproduced faster in isolation. Two single-instruction deletions accounted for 89 of the faster draws.

In the [rare-founder competition](docs/B05j-001-closeout.md), each deletion established at all 16 tested positions on direct food. Late birth share exceeded the matched neutral lineage by 4.6–11.6 percentage points across layouts.

In the [native direct-food panel](docs/B05k-001-closeout.md), both deletions arose without seeding and survived to the endpoint. One of four native worlds met the processing-loss criterion, below the four-world requirement.

The full retention census found declines of 10.2–18.1 percentage points across those four native worlds. The layout with the passing 26.7-point sample had an 18.1-point census decline. [Census results](docs/B05l-001-closeout.md)

Continuing all eight worlds to tick 2560 brought three of four native worlds past the 25-point loss threshold. All four mutation-off controls passed. The extension fell short of the four-world requirement. [Continuation results](docs/B05m-001-closeout.md)
