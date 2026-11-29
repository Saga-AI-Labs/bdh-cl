# Coverage-diagnosis plan (2026-11-29)

**Status: FROZEN 2026-11-29 (operator sign-off).** This plan authorizes only
CPU analysis of data already on disk; it authorizes no training run. The
decision thresholds in section 6 are frozen at the signed values (`L >= 0.50`,
`S >= 0.30` high, `0.25-0.30` borderline). The sign-off is recorded in section
8.

- Objective served: a competent chat model on BDH-CL. This diagnosis decides
  which next arm is worth a multi-day run; it is not itself a run.
- Trigger: host key 1 pass + key 2 fail
  (`docs/reports/2026-11-29_key2-host100m-verdict.md`). The frozen 8.4 table
  routes that cell to **branch B: coverage diagnosis first; D4 only if the
  diagnosis names composition, not bytes.**
- Does not change: the frozen key-2 instrument, the host G0 record, or any
  threshold. It produces numbers and a recommendation.

## 1. The two questions

The host failure is phrase-level repetition with intact local syntax. Two
questions decide the next arm, and they are deliberately about the **data**, not
the model:

1. **How much of the 2 GB is low-structure text** (templated, list-like,
   table-like, boilerplate, very short documents) that rewards repetition?
2. **How much genuine document-level structure** (narrative, argument,
   explanation spanning hundreds of bytes) does one pass over this mixture
   contain, and is that quantity sufficient for a 100M model?

Only after both are answered do we choose among: (a) cleaner / higher-structure
mixture, (b) more unique bytes at ~100M, (c) multiple epochs on a better
mixture, (d) modest depth increase. The plan does not pre-pick one.

## 2. What already exists, and what is missing

| artifact | what it gives | gap |
|---|---|---|
| `data/host/carve_manifest.json` | exact-duplicate share (0.573 % of bytes), split sizes, caps | no structure |
| `data/host/census_train.json` | script purity, ASCII share, en/de markers, 200 crops | no length/structure/repetition |
| `data/host/fineweb_train.txt` | the 2 GB the model saw, docs joined by `\n\n` | boundaries are ambiguous |

The exact-duplicate number answers a narrow question (whole-document copies) and
is already 0.573 % - negligible. It does **not** measure near-duplicate
templated text, list/table share, length distribution, or long-range signal.
Those are the missing metrics and are the whole point of this diagnosis.

## 3. Method: measure on the real training documents

**Document boundaries must be reconstructed, not split on `\n\n`.** FineWeb-Edu
documents can contain internal blank lines, so splitting the carve text on the
`\n\n` join would over-split and bias the length and structure metrics
downward - the exact metrics under test. The plan therefore re-derives the true
train document set from the source parquet with the builder's own logic:

- reuse `scripts/quinn/build_host_corpus.py` selection: `h = big-endian
  sha256(id)[:8]`, train = `h % 1000 >= 10`, ascending `h`, decimal-MB cap
  2,000,000,000 B, global exact dedupe first;
- this yields the identical 417,864 documents / 1,999,999,882 B the model saw
  (cross-check the count and byte total against `carve_manifest.json` before
  measuring anything);
- stream each selected document's `text` for the metrics below.

Source parquet is on disk (`out/fineweb_edu_probe/sample/10BT/*.parquet`,
hashes in the carve manifest), so no download is needed. CPU only.

## 4. Metrics

All metrics are computed per document, then reported as byte-weighted and
document-weighted distributions over the train set. Val/test are computed the
same way as a sanity check only; the model never trained on them.

### 4.1 Length and shape (Q2 input)

- document byte length: p10 / p50 / p90 / p99 / max;
- fraction of train **bytes** in documents < 256 B, < 512 B, < 1 KB, >= 2 KB;
- line structure: mean and p90 lines per document; fraction of documents that
  are list-like (median line length < 40 B and >= 60 % of lines end without
  terminal punctuation) or table-like (>= 30 % of lines contain `|` or >= 3
  tab-separated fields).

### 4.2 Low-structure share (Q1)

- **boilerplate lines**: lines shorter than 60 B that recur in >= 0.1 % of
  documents (menu items, "Read more", cookie/consent notices, nav). Report the
  byte share they occupy and the top 50 by frequency.
- **near-duplicate templated text**: 32-byte shingle Jaccard within a
  MinHash/LSH sample; report the share of train bytes in documents whose
  nearest-neighbour Jaccard >= 0.8 (same template, different slots). This is
  the metric exact-dedupe cannot see.
- **internal repetition**: per document, longest repeated substring and
  distinct-4 (reuse the `longest_repeated` / `distinct_n` functions from
  `scripts/quinn/key2_verdict.py`); report the train distribution against the
  generation distribution already measured (host median 116 B repeat, distinct-4
  0.269) and the positive band (median 9 B, distinct-4 0.913).

### 4.3 Long-range structure signal (Q2)

- **novel-content curve**: within each document, the fraction of 4-grams at
  position i not seen earlier in the same document, bucketed by byte offset
  (0-128, 128-256, 256-512, 512-1024, >1024). A document with real structure
  keeps introducing new 4-grams; a templated or list document saturates early.
- **operational "non-saturating" test** (this is the exact rule that makes the
  S call non-subjective; computed only for documents >= 1024 B):
  - `e` = novel-4-gram fraction in the 0-128 B bucket (early baseline);
  - `late` = novel-4-gram fraction in the >1024 B bucket, or the 512-1024 B
    bucket if the document has no >1024 B content;
  - the document is **non-saturating** iff `late >= 0.5 * e` **and**
    `late >= 0.10`.
  - The constants (ratio 0.5, floor 0.10) are frozen with this plan. The full
    per-bucket distribution is reported so the call is auditable; the constants
    change only by a new decision.
- **cross-sentence dependency proxy**: fraction of sentences (split on `.?!`)
  that share a rare content word (document frequency <= 0.1 %) with a sentence
  more than 128 B earlier. This is a cheap stand-in for "depends on earlier
  content", not a parse.
- report the byte share of train that is in documents long enough (>= 1 KB) to
  carry a 256 B proposition with room for preamble.

**S** (the long-range structure signal that drives the decision) is the
**byte-weighted** share of train bytes in documents that are both `>= 1024 B`
and non-saturating by the test above. Document-weighted figures are reported
alongside but do not drive the decision: the model sees bytes.

## 5. Scripts and outputs

New (CPU, deterministic, ASCII, ship-gated):

| script | role |
|---|---|
| `scripts/quinn/coverage_census.py` | reconstruct train docs from parquet; length/shape, boilerplate, internal repetition, novel-content curve, dependency proxy; writes one JSON |
| `scripts/quinn/coverage_near_dup.py` | MinHash/LSH near-duplicate share over a fixed sample; writes one JSON |

Outputs to `out/coverage/` (gitignored; small JSON force-added, large arrays
recorded by sha256). A report `docs/reports/2026-11-29_coverage-diagnosis.md`
records the numbers, the decision-rule outcome, and the recommended arm.

Budget: ~1-2 days, no GPU. The only heavy step is re-reading ~4.85 GB parquet
once; everything else is a single streaming pass.

## 6. Decision rule (FROZEN 2026-11-29)

Let `L` = low-structure byte share (boilerplate + list/table + near-duplicate
templated + documents < 512 B), byte-weighted; and `S` = long-range structure
signal defined in section 4.3 (byte share in documents >= 1 KB that pass the
non-saturating test), byte-weighted.

| condition | reading | arm |
|---|---|---|
| `L >= 0.50` | the mixture is mostly low-structure; repetition is taught | **(a) cleaner / higher-structure mixture** |
| `L < 0.50` and `S < 0.25` | structure exists but is too sparse for 100M in one pass | **(b) more unique bytes at ~100M**, or **(c) epochs** on the better mixture |
| `L < 0.50` and `0.25 <= S < 0.30` | borderline structure | **(b)/(c)** (borderline defaults to the data-leaning arm, never (d)) |
| `L < 0.50` and `S >= 0.30` | the data is fine; 100M capacity is the limit | **(d) modest depth (D4)** - the only case that names capacity, not bytes |

Tie-breakers (frozen):

- if `L` is in the band 0.45-0.55, prefer (a) then (b): cleaning is cheaper
  than more bytes and dominates if structure is even plausibly the issue;
- (c) epochs is chosen over (b) only if the diagnosis shows the unique-byte pool
  is already large (distinct bytes >> 2 GB) and the limit is passes, not volume;
- (d) is never chosen on this evidence alone if `L >= 0.50`, and never from the
  borderline S band.

Byte-weighted figures drive every call above; document-weighted figures are
reported for context only.

## 7. What this diagnosis does not do

- It does not prove a fix works. It ranks the next arm by evidence; the arm
  still needs its own plan and sign-off.
- It does not measure model capacity directly. `S` high + failure is consistent
  with a capacity limit, not proof of one.
- It does not touch val/test for training decisions; those are sanity checks
  only.
- It does not change any frozen artifact.

## 8. Sign-off (2026-11-29)

The operator signed off and froze this plan with these values:

1. `L >= 0.50` is the primary trigger for arm (a).
2. `S >= 0.30` is high; `0.25-0.30` is borderline and defaults to (b)/(c).
3. Byte-weighted figures drive the decision; document-weighted figures are
   reported for context.
4. The non-saturating test in section 4.3 (ratio 0.5, floor 0.10) is the frozen
   operational definition of S.
5. Arm order (a) -> (b)/(c) -> (d), with the tie-breakers as written.
6. CPU-only, no GPU, ~1-2 days before any training spend.

The near-duplicate (MinHash) and internal-repetition metrics are to be reported
prominently in the diagnosis report, per the same sign-off.

No frozen artifact is changed by this sign-off; it freezes this plan only.
