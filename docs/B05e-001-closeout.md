# B05e-001 closeout

The [feeding diagnosis](../protocols/B05e-001.md) replayed all 32 B05d-002 worlds. The 32 contest rows matched the boundary archive byte for byte. The audit reconstructed 212,359 feeding actions and reconciled conversion and uptake totals with the material ledger.

At 5 R0 + 11 R1, local raw stock limited 52.0–52.9% of processor stage-one conversion calls per block against the bypass. Local R0 limited only four processor uptake calls per block. The measured constraints were similar against the mask.

| Processor action against bypass | Observed calls | Input limited | Output limited | Realized per call |
|---|---:|---:|---:|---:|
| R1 → R2 | 14,832 | 7,785 (52.49%) | 5,420 (36.54%) | 9.72 batches |
| R2 → R0 | 14,727 | 960 (6.52%) | 13,741 (93.30%) | 8.30 batches |
| Absorb R0 | 14,623 | 16 (0.11%) | 0 (0.00%) | 31.99 quanta |

Input and output can tie on the same underfilled call. This happened on 337 stage-one calls. Stage-two output room means available space in the local R0 stock. The uptake request and world cap both equal 32. The processor received 467,824 of 467,936 requested quanta, leaving 112 additional quanta of headroom across those observed uptake calls.

Without raw food at the same 5 R0 offer, R0 stock limited 65.02% of processor uptake calls. In the mixed offer, it still limited 62.11% of bypass uptake calls. Processor uptake was at the request ceiling almost every time in both mixed comparisons and at every call in the 11 R0 yield sham.

The registered diagnosis found a common conversion-input constraint and rare underfilled processor uptake. A higher raw offer at the same direct supply and uptake ceiling has weak support as the next intervention. A separate test could increase effective uptake headroom and retain the bypass, mask and yield controls. The trace describes the observed calls. It leaves the birth response to any change and the source of absorbed R0 unmeasured.

The protocol and instrumentation were committed as `a87d9af` before the replay. A read-only audit reconstructed the report, and the core test verified identical checkpoints with tracing enabled and disabled. All 17 CTest entries passed in Debug, Release and ASan/UBSan. Local evidence is under `runs/B05e-001/`. The SHA-256 of `report.json` is `f5a32c488dbfcb5b3755755c916456980a244c1a1b3aefebd080d2e9648592b0`.

```sh
python3 -B scripts/diagnose_b05_feeding.py --fixture build/release/ebl_b05_bypass \
  --boundary runs/B05d-002 --out runs/B05e-001-replay
python3 -B scripts/diagnose_b05_feeding.py --verify \
  --boundary runs/B05d-002 --out runs/B05e-001-replay
```
