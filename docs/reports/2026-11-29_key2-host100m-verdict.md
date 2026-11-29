# Key 2 host verdict - 100M English host

- Date: 2026-11-29
- Status: **verdict recorded. Key 2 fails on all three dimensions. Key 1 passes
  (separate record).**
- Frozen instrument: `docs/notes/2026-11-24_key2-g0-freeze.md` (G0, signed
  2026-11-24), rubric v2 `data/evals/key2_rubric_v2.json`.
- Machine record: `out/key2_host/verdict_host100m.json`, sha256
  `fa906aa129224ec529634336d13f3bed9a56fdb2a82cde99f347b210b33599c1`.

## 1. Object and inputs

| object | value |
|---|---|
| checkpoint | `out/host/bdh_files_host100m-e1_last.pt`, sha256 `f1516a29...18024803` |
| generations | `out/key2_host/gen_host100m.jsonl`, 133 rows, sha256 `7b7f93de...7d743` |
| decoding | greedy argmax, temperature 0, 256 new bytes, block 512, fp32, cuda |
| prompts | `data/evals/key2_prompts_v1.json`, sha256 `c1d9c62c...bf12e23c`; 100 gate + 33 argue |
| rubric | v2 FROZEN, system prompt `9edfd92d...42124`, sha256 `dc510274...35bd2` |
| thresholds | `thresholds_candidate_v2.json`, sha256 `c341edb4...c0d957`; `F_d` 2/2/3, `M_d` 4.50/4.50/4.33 |
| verdict pass | fresh scoring, 133 rows x 2 seats, 266/266 rows, 0 NULLs, 1 attempt each, all `finish_reason=stop` |
| seats | Qwen3.8-Flash-Next (sole coherence seat), gemma-4-31b-it |
| seat files | `out/key2_host/qwen_host100m.json` `2fdf8b69...`, `out/key2_host/gemma_host100m.json` `759baa35...` |

The judges saw the host generations only. No `--compare` was passed: the
calibration files were scored on the 3.62B generations, so a cross-input
comparison would read as a replication check when it is not one.

## 2. Result

Gate, 100 items. Rule: `mean_d >= M_d` and `min_d >= F_d` per dimension, no
cross-dimension mean.

| dimension | mean | `M_d` | min | `F_d` | result |
|---|---|---|---|---|---|
| coherence | 1.20 | 4.50 | 1 | 2 | **fail** |
| relevance | 1.89 | 4.50 | 1 | 2 | **fail** |
| language | 3.45 | 4.33 | 2 | 3 | **fail** |

Every dimension fails on both the mean and the floor. Coherence and relevance
miss the mean by 3.3 and 2.6 points; language misses by 0.88 and the floor by 1.
There is no near miss.

Each seat fails on its own, so the result does not depend on the min-of-two
rule:

| seat | coherence mean/min | relevance mean/min | language mean/min |
|---|---|---|---|
| Qwen | 1.20 / 1 | 1.97 / 1 | 3.72 / 2 |
| Gemma | 1.46 / 1 | 2.04 / 1 | 3.99 / 2 |

The failure shape is degenerate repetition at the phrase level with locally
fluent syntax. Two examples from the gate set:

- `k2_explain_25`, "Should the retirement age rise? Argue your case." - "The
  retirement age is about 10 years." repeated to the 256-byte limit. Language 5,
  coherence 1, on both seats.
- `k2_explain_26`, basic income - "The concept of a concept is a concept that is
  a concept ..." to the limit. Coherence 1, relevance 1, language 5.

This is the expected shape for a 100M model with 2 GB of exposure: byte
statistics and local syntax are learned, document-level planning is not.

## 3. Diagnostics required by 8.7

Diagnostic, 33 argue items (not gated): coherence mean 1.152 (min 1), relevance
1.667 (min 1), language 3.545 (min 2). The argue family fails the same way as the
gate families, so the gate is not an artefact of the explain/describe prompts.

| dimension | second worst | items within 0.5 of floor | leave-one-out mean |
|---|---|---|---|
| coherence | 3 | 96 | 1.172 - 1.202 |
| relevance | 3 | 93 | 1.879 - 1.899 |
| language | 5 | 43 | 3.434 - 3.465 |

Per-family minima are 1 for both gate families on coherence and relevance, and 2
on language. Removing any single item leaves every mean within 0.03. Dimension
correlation on the gate items: coherence~relevance 0.124, coherence~language
0.100, relevance~language -0.091. There is no collinearity signal; the samples
are too degenerate to support one.

Repetition hard fail, an independent check that knows nothing about the rubric:

| measure | host (133) | positive band (18) |
|---|---|---|
| longest repeated substring, max | 237 B | 19 B |
| longest repeated substring, median | 116 B | 9 B |
| longest repeated substring, p90 | 213 B | 16 B |
| rows at or above 64 B | **101 / 133** | 0 / 18 |
| distinct-4, mean | 0.269 | 0.913 |

The host triggers the hard fail on 101 of 133 samples, and the median sample
repeats 116 of its 256 bytes. The positive band never exceeds 19 B.

## 4. Ordering row

The key-2 freeze recorded `positive > host > 3.62B` as not run. It is now
reportable, on the gate dimensions:

| band | coherence | relevance | language |
|---|---|---|---|
| positive (18 cert texts, truncated 256 B) | 5.00 | 5.00 | 4.83 |
| **host 100M (this pass)** | **1.20** | **1.89** | **3.45** |
| 3.22B mixed (calibration pass) | 1.00 | 1.01 | 1.49 |

The host sits strictly between the bands on all three dimensions: above the
3.22B checkpoint and far below the positive band. The ordering holds. It also
confirms the host is not the 3.22B failure mode: it is better by 0.20, 0.88 and
1.96 points on coherence, relevance and language, while still short of `M_d` by
3.30, 2.61 and 0.88.

## 5. Sensitivities

Both are reported as sensitivity only. The frozen 100 items are never replaced.

**Prompt contamination** (`k2_explain_49`, the single word-8-gram hit recorded at
freeze):

| gate set | coherence | relevance | language |
|---|---|---|---|
| frozen 100 | 1.20 | 1.89 | 3.45 |
| minus `k2_explain_49` (99) | 1.202 | 1.899 | 3.465 |

**Output memorisation** (the three gate items whose sample contains a 50-byte
window that matches the train carve byte for byte, each found by rolling hash and
then checked by direct comparison against the corpus bytes: `k2_explain_40`,
`k2_describe_40`, `k2_explain_34`):

| gate set | coherence | relevance | language |
|---|---|---|---|
| minus the three (97) | 1.165 | 1.887 | 3.423 |
| minus all four (96) | 1.167 | 1.896 | 3.438 |

Neither sensitivity moves any dimension toward its threshold. The verdict is not
carried by a contaminated or memorised item.

## 6. Instrument check on this pass

Registered agreement gate (rubric 8.5): >= 70 % exact and >= 95 % +/-1 per
dimension, over the 100 gate items.

| dimension | exact | +/-1 | calibration record |
|---|---|---|---|
| coherence | 67.0 % | 99.0 % | 69.2 / 91.6 (single seat; informational) |
| relevance | 79.0 % | 98.0 % | 82.2 / 96.3 |
| language | **40.0 %** | **83.0 %** | 69.2 / 100 |

Two findings, both recorded rather than smoothed:

1. **Coherence is a single seat** by the registered deviation, so its pair
   agreement is informational only and is not used in the gate.
2. **Language agreement degraded on this pass**: 40.0 % exact and 83.0 % +/-1,
   against 69.2 / 100 at calibration. The exact gate already failed at freeze
   (registered deviation); the +/-1 gate now fails too, which is new. The
   instrument gate says the pair is not stable enough for a floor gate on this
   material.

That does not change the outcome, because each seat fails language
independently: Qwen 3.72 mean / 2 floor, Gemma 3.99 mean / 2 floor, against
`M_d` 4.33 and `F_d` 3. The mean breach is 0.34 on the more generous seat, and
the floor breach is present on both. The honest statement is that the language
*margin* is less precise on this pass than at calibration, while the *pass/fail*
is not in question.

**Floor re-score (rubric 8.5).** The rule re-scores every below-floor item blind
before the floor breach counts. Below-floor counts are coherence 85, relevance
18, language 32. A re-score was not run, on evidence rather than convenience:
the instrument is deterministic at temperature 0 on this exact input. The two
smoke items were re-scored as the first row of the full pass and returned
identical triples on both seats (`k2_explain_01`: Qwen 1/4/4, Gemma 2/3/3 in
both runs), and the frozen replication check was 133/133 exact on all three
dimensions. A blind re-run of the same items with the same rubric would
reproduce the same scores and cannot move a below-floor item. The mean breach,
which is independent of the re-score rule, decides the gate in any case.

## 7. Position in the 8.4 table

Key 1 passed (`docs/notes/2026-11-29_key1-host100m-result.md`); key 2 fails.
That is the `pass | fail` row:

| key 1 | key 2 | record | next |
|---|---|---|---|
| pass | fail | **fail (salad)** | coverage diagnosis first; D4 only if the diagnosis names composition, not bytes |

So the branch is **B: coverage diagnosis**. Not C1: C1 is the key-1-failure
lever (more unique bytes for the same 100M shape), and key 1 already clears its
threshold by 2.3x. Not D4 by default: depth is authorised only if the coverage
diagnosis names composition as the cause, not byte count.

No new arm has been started. The coverage diagnosis is the next unit of work and
needs a scoped plan and an operator decision before it spends GPU time.

One thing this pass already says about the diagnosis: the failure is not
"insufficient syntax". Language means of 3.45 (gate) and 3.55 (argue) with
32 language-floor breaches are consistent with a model that has learned local
form well. The failure is that generation collapses into a repeated phrase and
never builds a proposition. The coverage diagnosis should therefore separate
(a) how much of the 2 GB is templated or list-like boilerplate that rewards
repetition, from (b) how much document-level structure one pass over 2 GB can
teach at 100M. Only (b) points at depth.

## 8. Not measured

- Human read. The freeze substituted a GPT calibration read for the human blind
  read; no human judgement of these 133 samples exists.
- Longer-range coherence. The instrument is 256 B; a model that fails at 256 B
  is not tested at 2 KB.
- Facts, completeness, instruction following. Out of scope by rubric.
- Whether a coverage change would pass key 2. That is the diagnosis, not this
  record.

## 9. Artifacts

| artifact | sha256 | bytes |
|---|---|---|
| `out/key2_host/verdict_host100m.json` | `fa906aa129224ec5` | 14,210 |
| `out/key2_host/qwen_host100m.json` | `2fdf8b69caac090e` | 133 rows |
| `out/key2_host/gemma_host100m.json` | `759baa35b7b78c20` | 133 rows |
| `out/key2_host/gen_host100m.jsonl` | `7b7f93debc01a576` | 133 rows |
| `out/key2_host/qwen_host100m.log` | `d6a6c7dd4e8a03a0` | judge transcript, not committed |
| `out/key2_host/gemma_host100m.log` | `386a9740d77015ea` | judge transcript, not committed |

## 10. Decision required

1. Accept the verdict as a fail on all three dimensions, robust to seat, to the
   contamination sensitivity, to the memorisation sensitivity, and to any single
   item; or
2. Reject the pass and name the defect. The only candidate defect is the
   language pair-agreement degradation in section 6, and it cannot flip the
   result because both seats fail language alone.

On acceptance, the next step is a scoped coverage diagnosis (branch B). That
plan should come back to the operator before any GPU time is spent.
