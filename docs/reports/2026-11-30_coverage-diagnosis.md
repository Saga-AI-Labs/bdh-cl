# Coverage diagnosis: structure of the 2 GB host mixture

- Date: 2026-11-30
- Status: **diagnosis complete.** The frozen rule routes to arm **(d) modest
  depth (D4)**, with caveats recorded in section 7. No training run is
  authorized by this record.
- Plan: `docs/plans/2026-11-29_coverage-diagnosis-plan.md` (frozen 2026-11-29,
  `4a52816`), thresholds `L >= 0.50`, `S >= 0.30` high / `0.25-0.30` borderline.

## 1. Object and reproduction

The diagnosis measures the **exact 2 GB the host model trained on**, not the
carve text file. Documents were reconstructed from the source parquet with the
builder's own hash / dedupe / split / cap logic (`build_host_corpus`), because
the carve joins documents with `\n\n` and FineWeb-Edu documents contain internal
blank lines: splitting the text file would over-split documents and bias the
length and structure metrics.

| field | value |
|---|---|
| train documents | 417,864 |
| train doc bytes (sum of texts) | 1,999,164,156 |
| separators (`\n\n` x 417,863) | 835,726 |
| total = frozen carve bytes | 1,999,999,882 |
| cross-check vs `carve_manifest.json` | documents equal, bytes equal |

The byte reconciliation is exact: 1,999,164,156 + 835,726 = 1,999,999,882.

## 2. Length and shape

| measure | value |
|---|---|
| length p10 / p50 / p90 / p99 | 979 / 2,958 / 9,031 / 35,387 B |
| length min / max | 198 / 604,920 B |
| byte share in docs < 512 B | 0.12 % |
| byte share in docs < 1 KB | 1.73 % |
| byte share in docs < 2 KB | 8.98 % |
| byte share in docs > 8 KB | 44.6 % |

The "the mixture is mostly tiny documents" hypothesis is rejected: the median
document is ~3 KB and almost half the bytes are in documents over 8 KB.

## 3. Low-structure share L (question 1)

Byte-weighted, over the full train set:

| category | docs | byte share | doc share |
|---|---|---|---|
| short (< 512 B) | 5,881 | 0.12 % | 1.41 % |
| list-like | 10,285 | 1.36 % | 2.46 % |
| table-like | 6,801 | 1.31 % | 1.63 % |
| boilerplate-heavy | 0 | 0.00 % | 0.00 % |
| **L_core (union)** | **21,543** | **2.70 %** | **5.16 %** |
| near-duplicate templated (sample) | 4 / 40,000 | 0.01 % | 0.01 % |
| **L (L_core + near-dup)** | - | **~2.6-2.7 %** | - |

Only 5 distinct short lines recur in >= 0.1 % of documents, so boilerplate
carries no measurable share. Near-duplicate templated text, the category that
exact dedupe cannot see, is 0.01 % of bytes. The combined sample estimate
(2.58 %) matches the full-set `L_core` (2.70 %); the sample was checked against
the full set and is not biased (even-40k `L_core` 2.56 %, random-40k 2.55 %).

**L is ~2.7 %, not >= 50 %.** Arm (a), "cleaner / higher-structure mixture", is
not supported by this measurement. This is the main result of the diagnosis: it
rules out the most-expected hypothesis before spending a multi-day cleaning run
on it.

## 4. Structure signal S (question 2)

`S` is the byte share of documents >= 1 KB whose novel-4-gram curve does not
saturate: `late >= 0.5 * e` and `late >= 0.10`, where `e` is the 0-128 B novelty
and `late` is the >1024 B novelty (or 512-1024 B if the document has no >1024 B
content).

| measure | value |
|---|---|
| byte share in docs >= 1 KB | 98.27 % |
| docs >= 1 KB | 371,766 |
| non-saturating docs | 235,978 |
| non-saturating byte share = **S** | **0.343** |
| non-saturating doc share | 56.47 % |

At the frozen ratio 0.5, **S = 0.343 >= 0.30**, i.e. "high" by the frozen rule.

**The S metric is length-confounded, and this matters for reading it.** 4-gram
novelty falls as a document grows, because common 4-grams recur:

| length bucket | byte share | non-saturating frac | distinct-4 |
|---|---|---|---|
| 1-2 KB | 7.3 % | 0.90 | 0.689 |
| 2-4 KB | 19.8 % | 0.81 | 0.598 |
| 4-8 KB | 26.6 % | 0.43 | 0.511 |
| 8-16 KB | 18.6 % | 0.08 | 0.416 |
| > 16 KB | 26.0 % | 0.01 | 0.299 |

So 44.6 % of the bytes are in documents > 8 KB that the 4-gram test calls
"saturating" almost entirely. That is a property of the proxy, not necessarily
of the documents: long, structured documents still reuse common 4-grams. The
consequence is that **S = 0.343 is if anything a conservative under-estimate of
long-range structure**, which pushes toward the same arm as the threshold does.

Sensitivity to the frozen ratio constant (same data, floor 0.10):

| ratio | 0.3 | 0.4 | 0.5 (frozen) | 0.6 | 0.7 |
|---|---|---|---|---|---|
| S | 0.809 | 0.621 | **0.343** | 0.111 | 0.028 |

The arm boundary is `S = 0.30`: the frozen ratio lands at 0.343 (high), but a
stricter 0.6 lands at 0.111 (low). The (d) vs (b)/(c) call therefore rests on a
threshold-sensitive proxy. This is the one place the diagnosis is not robust and
is recorded as a caveat, not smoothed.

## 5. Internal repetition: the data vs the model

This is the sharpest single result. Same statistic (longest repeated substring,
distinct-4) on three populations:

| population | longest repeat, median | longest repeat, p99 | distinct-4, mean |
|---|---|---|---|
| **training data** (this census) | **28 B** | 153 B | **0.593** |
| host generations (256 B) | 116 B | - | 0.269 |
| positive band (256 B) | 9 B | - | 0.913 |

The training data repeats 28 B at the median and has distinct-4 0.593. The
model's output repeats 116 B (4x more) and has distinct-4 0.269 (less than half
the data's diversity), on a 256 B sample that is far shorter than the median
document the model trained on.

**The data does not teach this repetition.** A model that reproduced the data's
own statistics would loop at ~28 B, not ~116 B. The looping is a model behavior
that amplifies repetition well beyond what the corpus contains, which is why the
low-structure and near-duplicate measures are low yet the model collapsed.

## 6. Decision-rule outcome

Frozen rule, byte-weighted:

| condition | holds? |
|---|---|
| `L >= 0.50` | no (L ~ 0.027) |
| `L < 0.50` and `S < 0.25` | no (S = 0.343) |
| `L < 0.50` and `0.25 <= S < 0.30` | no |
| `L < 0.50` and `S >= 0.30` | **yes** |

**The rule selects arm (d): modest depth (D4), 8 layers at the same 100M
parameters.** The reading is "the data is fine; 100M capacity/composition is the
limit". Section 7 states where that reading is soft.

## 7. Robustness and caveats

1. **S is threshold-sensitive.** At the frozen ratio 0.5, S = 0.343 (high). At
   0.6, S = 0.111 (low) and the rule would select (b)/(c). The (d) call is not
   robust to the ratio constant. The length confound in section 4 biases S
   *down*, so the true long-range structure is plausibly higher than 0.343; that
   argues that (d) is the defensible side of the boundary, not a lucky one.
2. **Data-volume hypothesis is not excluded.** The model is byte-level
   (`vocab_size = 256`), so 2 GB is ~2 B byte-tokens for 100M parameters = **20
   bytes/parameter**. That is Chinchilla compute-optimal, but low against modern
   small-model practice, which uses far more. D4 keeps parameters fixed and does
   not add data, so it does not test the data-volume hypothesis. A 2-epoch pass
   over the same 2 GB (arm (c)) would test it but costs ~9.15 d at the measured
   0.8097 s/step (976,562 steps), i.e. about the same as D4, so it was declined
   on cost, not evidence. The hypothesis is recorded as unresolved.
3. **What (d) actually tests.** D4 is 8 layers at fixed 100M parameters: a
   composition change, not more capacity. If repetition is a depth/composition
   artifact in BDH at 100M, D4 can show it. If it is a data-volume or
   optimization effect, D4 will not, and will cost the most expensive arm.
4. **The rejection of (a) is the robust part.** L = 2.7 % and near-dup = 0.01 %
   are far from any threshold; cleaning the mixture is not the lever. This
   conclusion does not depend on the S constant.

## 8. What this does not establish

- That arm (d) works, or that any arm works.
- That the data has enough long-range structure for 100M specifically. S is a
  proxy, and it is length-confounded.
- A direct capacity measurement. "S high + failure" is consistent with a
  capacity limit; it is not proof of one (plan section 7).
- Anything about val/test. They are untouched by this diagnosis.

## 9. Artifacts

| artifact | sha256 | note |
|---|---|---|
| `scripts/quinn/coverage_census.py` | `1600f8c579bfcc46` | full-set census |
| `scripts/quinn/coverage_near_dup.py` | `7ed4bd1a81dc30b6` | MinHash near-dup + combined L |
| `out/coverage/coverage_census.json` | `460d11ae67cd9e4a` | summary |
| `out/coverage/coverage_near_dup.json` | `0617cc5dd76ebd1f` | sample estimate |
| `out/coverage/census_per_doc.jsonl` | `58120d4850e25389` | 122 MB, 417,864 rows, gitignored |

Both scripts are deterministic CPU-only. `coverage_near_dup.py` reads
`census_per_doc.jsonl` and fails loudly if a sampled document is absent from it.

## 10. Decision (resolved 2026-11-30)

The frozen rule selected **(d) D4**, and that is the arm being taken. A
deviation to arm (c) two-epochs over the same 2 GB was considered and declined:
the clean 2-epoch cost is ~9.15 GPU-days at the measured 0.8097 s/step, not the
~1-2 days first assumed, so it is not materially cheaper than D4 (~9.15 d
estimated). The full reasoning, the corrected cost arithmetic, and the D4
specification are in `docs/notes/2026-11-30_arm-choice-after-coverage.md`.

**The data-volume hypothesis is unresolved, not ruled out.** This diagnosis
shows the data is not low-structure and that the model amplifies repetition
beyond the corpus; it does not show that 2 GB is enough data for 100M. That
question stayed open when the (c) probe was declined on cost.
