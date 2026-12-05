# B01 insertion arms

The fork runner accepts `--insertion-policy random-block` for the length-matched sham and `--insertion-policy duplication` for block duplication. A fork of an ordinary ancestor with no flag uses ordinary single-word insertion. Assignment takes effect on the first step after the ancestral commit. Treated checkpoints persist their policy, and their descendants inherit it. A treated checkpoint rejects a second assignment.

```sh
python3 scripts/run_segments.py fork --binary build/release/ebl \
  --ancestor runs/ordinary --at-tick 128 --ticks 384 --segment-ticks 64 \
  --insertion-policy duplication --out runs/duplication
```

The three arms use ordinary point edits and deletion, in the existing point-insertion-deletion order. Each treated insertion uses the existing insertion probability. On that gate, the treated arms draw a uniform length from 2 through the smaller of 8 and the copied buffer length, a uniform insertion gap, and a uniform valid source span of that length. The duplication arm copies that span from the point-edited buffer. The sham draws independent instruction words through the standard random-word generator. Both consume the same payload seed from the main mutation RNG. The sham uses that seed for its private payload draws.

For equal pre-insertion buffer length and matched RNG state, the two arms therefore have the same insertion gate, length, gap, source draw and final main mutation RNG state. Their genome content can cause birth opportunities to diverge during an actual trajectory. Later deletion may remove one inserted word. Length caps and energy affordability apply to the final child, using the ordinary division cost.

Each treated insertion attempt emits a `block_insertion` event. The record includes the policy, pre-insertion length, attempted length, gap, source, inserted words retained after deletion, final length, paid division dissipation and outcome. A successful event precedes its birth record. A rejected event reports zero division dissipation. The base instruction cost and the child energy endowment follow the ordinary rules. Unchanged branches keep their ordinary event format.

The [engineering gate](B01c-001-closeout.md) covers matched edits, same-worker forks and read-only replay of the archived ordinary cohort. The [worker transition](segment-commits.md#archived-worker-handoff) and [endpoint assays](b01-accessibility.md#e04-endpoint-assays) passed their fixtures. E04 treatment runs require a separate campaign registration.
