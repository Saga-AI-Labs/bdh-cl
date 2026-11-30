# Decision: arm choice after coverage diagnosis - proceed to (d), data volume unresolved

- Date: 2026-11-30
- Status: **DECIDED. Arm (c) is declined; arm (d) D4 proceeds per the frozen
  rule.** This record documents the deviation that was considered and rejected,
  the corrected cost arithmetic, and the decision. It also corrects an earlier
  ~1-2 day cost estimate for (c) that was wrong by ~5x; that figure must not be
  quoted later.
- Relates to: `docs/plans/2026-11-29_coverage-diagnosis-plan.md` (`4a52816`),
  `docs/reports/2026-11-30_coverage-diagnosis.md`, host G0
  (`docs/notes/2026-11-24_host-g0-completion.md`).

## 1. Decision

The coverage diagnosis rejected arm (a) with margin (L ~2.7 %) and its frozen
rule routes `L < 0.50, S >= 0.30` to arm **(d) modest depth (D4)**. A deviation
to arm (c) two-epochs was considered and is **declined**, because:

- the clean 2-epoch cost is ~9.15 GPU-days, not the ~1-2 days first assumed
  (section 2), which is not "significantly cheaper" than D4;
- the data-volume hypothesis is weak enough that a 9-day probe is not worth it
  before the rule's own arm.

The data-volume hypothesis is recorded as **unresolved, not ruled out**. Nothing
here shows 2 GB is sufficient; it shows a 2-epoch probe was not the economical
way to find out now.

## 2. Cost correction (do not quote the old figure)

Measured on the completed host run: 395,302 s / 488,281 steps = **0.8097
s/step**. One epoch = 488,281 steps = 4.575 d. Two epochs = 976,562 steps =
790,700 s = **~9.15 d**.

The earlier "~1-2 days for 2 epochs" was wrong by ~5x and is retracted.

**The "resume from last for a second epoch (~4.5 d)" is not clean either.**
`_cfg_fingerprint` hashes every config field except `resume`, so a resume with a
larger `max_iters` or `lr_decay_iters` is refused. And even if forced, the LR
schedule reaches its minimum (1e-4) at step 488,281, so the second epoch would
run at stuck-min LR - a confounded experiment, not a 2-epoch schedule. The only
clean 2-epoch run is a fresh run with `max_iters = lr_decay_iters = 976,562`,
at ~9.15 d. The ~4.5 d figure is therefore not a cheap alternative; it is a
different (confounded) experiment.

## 3. Why (d) and not (c)

| option | clean cost | what it tests |
|---|---|---|
| (c) 2 epochs, fresh | ~9.15 d | more passes over the same 2 GB (data volume) |
| (c') resume + 1 epoch | ~4.6 d but LR stuck at min | not a clean 2-epoch schedule |
| (d) D4, 8 layers | ~9.15 d estimated (needs smoke) | depth/composition at fixed ~100M params |

(c) and (d) cost about the same when done cleanly. The frozen rule already
selects (d), and (d) tests the axis the diagnosis's fragile signal actually
points at. (c) would have been worth it only if materially cheaper.

## 4. D4 specification

BDH shares parameters across depth: `estimate_bdh_params` has no `n_layer`
term (`pipeline/config.py:103`), so 8 layers at `n_embd` 512 has the **same
~100.9M parameters** as the 4-layer host. D4 is the host config with exactly one
change.

| field | host e1 (actual) | D4 |
|---|---|---|
| model | bdh | bdh |
| n_embd / n_head / mult | 512 / 8 / 128 | 512 / 8 / 128 (unchanged) |
| **n_layer** | **4** | **8** |
| params | ~100.9M | ~100.9M (tied across depth) |
| data | same 2 GB carve | same |
| block / batch | 512 / 8 | 512 / 8 |
| steps | 488,281 | 488,281 (one epoch) |
| lr | 1e-3 -> 1e-4, warmup 2,000, decay 488,281 | unchanged |
| data order | shuffled-onepass, seed 1337 | unchanged |
| run-name / out | host100m-e1 / out/host | host100m-d4 / out/host |

**Cost was estimated, now measured.** Smoke (2026-11-30, 600 steps, same box):
steady-state **1.548 s/step** (interval 401-600, no eval inside it; the 1724
ms interval included the step-300 eval), params 100,925,440, peak **22.86 GiB
allocated / 23.19 GiB reserved** (the ~64 GiB figure in the planning table was
pessimistic). Applying the host's measured overhead factor (real run 0.8095 vs
smoke 0.799 s/step, +1.3 %), D4 is ~1.568 s/step -> 488,281 x 1.568 = **~765,600
s = ~8.86 d**.

Memory is not a constraint: 23 GiB against a 97.35 GiB cap.

## 5. Ceiling

G0 ceiling: 14 GPU-days for this leg (host + one follow-up arm). Host actual
4.575 d. The D4 smoke measured ~8.86 d, so the leg is **~13.44 d**, about
0.56 d under the ceiling. The arm may start under the frozen ceiling rule
(measured wall clock does not cross 14 d).

The ceiling is an authorisation bound, not a kill rule. If the D4 smoke measures
a step time that would push the leg past 14 d (i.e. D4 > ~9.4 d), D4 is not
launched until the operator re-authorises. The running arm is never terminated
on the clock alone.

## 6. Pre-registered D4 evaluation

Evaluated on the `last` checkpoint after the run reports `done`, with the frozen
key-2 instrument (133 prompts, 256 B greedy, fp32, block 512) and the frozen
judges (Qwen coherence seat). Baselines are the host e1 numbers.

| metric | host e1 baseline | D4 success signal |
|---|---|---|
| key-2 coherence (Qwen mean, 100 gate items) | 1.20 | > 2.0 |
| median longest repeated substring (133 gens) | 116 B | <= 90 B |
| distinct-4 mean | 0.269 | reported |
| key-1 nats/byte vs 6-gram | passes (0.8552 vs 1.1877) | must still pass |
| frozen key-2 gate (mean/floor) | fail | reported (not expected to pass) |

Reading:

- D4 improves coherence and repetition materially -> depth/composition is part
  of the lever; report and plan the next arm accordingly.
- D4 is indistinguishable from the host -> depth at fixed 100M params is not
  the lever at 2 GB. Then the open axes are data volume (the unresolved
  hypothesis) and architecture, and the operator decides with this record in
  hand.

The 2.0 coherence / 90 B repetition bars are intermediate improvement signals,
not the frozen model gate (4.50). They match the bars proposed for the declined
(c) probe so the two would have been comparable.

## 7. What this does not do

- It does not rule out the data-volume hypothesis (section 1).
- It does not change the frozen key-2 instrument, rubric, prompts, thresholds,
  or the G0 record.
- It does not authorize the full D4 run until the smoke has measured D4's step
  time and peak memory and the ceiling position in section 5 is re-checked.

## 8. Next actions

1. Smoke D4 measured ~8.86 d and 23 GiB peak; the leg is ~13.44 d, inside the
   14 d ceiling. Done 2026-11-30.
2. Launch the full D4 run (`--n-layer 8`, run-name `host100m-d4`, out-dir
   `out/host/d4`).
3. Evaluate on `last` against the section 6 signals when it reports `done`.

### Launch record (2026-11-30)

| field | value |
|---|---|
| process | `setsid nohup scripts/quinn/launch_host.sh --n-layer 8 --run-name host100m-d4 --out-dir out/host/d4` |
| launcher pid | 430340 (python worker 430342) |
| started | 2026-11-30T05:27 CET |
| log | `out/host/d4.log` |
| checkpoints | `out/host/d4/`, every 5,000 steps |
| done marker | `out/host/d4/bdh_files_host100m-d4_done.json` |
| first interval | step 200 at **1,559 ms/step**, lr 1e-4 (warmup); the host 4-layer run was ~0.8 s/step, so this is the 8-layer rate and `--n-layer 8` took effect |
| ETA | 488,281 x 1.559 s = ~761,000 s = ~8.81 d, plus ~1.3 % overhead -> **~8.9 d, ~2026-12-09** |

The run is detached (setsid), so it survives session restarts. It writes
checkpoints every 5,000 steps and `--resume` continues from `out/host/d4`.
