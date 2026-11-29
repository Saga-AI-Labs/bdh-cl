# Key 2 pre-judge state: host generation and memorisation (2026-11-29)

**Status: complete; superseded by the verdict.** Generation and the
memorisation check are recorded here. Both seats came up later the same day and
the verdict pass ran; the result is
`docs/reports/2026-11-29_key2-host100m-verdict.md` (key 2 fails on all three
dimensions). This note records the pre-judge work and is not the verdict.

## 1. Generation

| field | value |
|---|---|
| checkpoint | `out/host/bdh_files_host100m-e1_last.pt` |
| checkpoint sha256 | `f1516a292dbdceab503bf2b870cc6bb1799bdda63139330ec3d4dade18024803` |
| hash re-checked by the generator | same value |
| prompts | `data/evals/key2_prompts_v1.json`, sha `c1d9c62c...bf12e23c` (frozen) |
| decoding | greedy argmax, temperature 0, one sample per prompt, 256 new bytes |
| block / dtype / device | 512 / fp32 / cuda |
| rows | 133 (100 gate, 33 argue; 50 explain, 50 describe, 33 argue) |
| wall clock | 1,347.9 s (25.26 B/s aggregate) |
| output | `out/key2_host/gen_host100m.jsonl`, `gen_host100m.meta.json` |

The samples read as a 100M model trained for one pass: local syntax is fluent,
long-range content is not. Example, `k2_explain_01`:

```
 The sun can be seen in the sky as it is so colorful and colorful that it is so
 colorful at sunset. The sky changes at sunset as it is so colorful at sunset.
```

This is a description of the generations, not a score. The score is the judges'.

## 2. Output memorisation (50-byte verbatim overlap)

The plan (G0 section 8) requires this check after the run. Method: every
50-byte window of all 133 samples (27,531 windows) is hashed and searched in
each split; every hit is confirmed by direct byte comparison, so a hash
collision cannot produce a false positive. The checker is validated on a
planted 77-byte span (found at the exact offset, reported as 77 bytes) and on a
random sample (0 hits).

| split | confirmed 50-byte hits |
|---|---|
| train (1,999,999,882 B) | **15** |
| val (7,999,959 B) | 0 |
| test (7,999,852 B) | 0 |

Fifteen windows resolve to three prompts, because a hit span produces one
window per starting offset:

| prompt | family | gate | hit windows | longest verbatim span |
|---|---|---|---|---|
| `k2_explain_40` | explain | yes | 1 | 50 B |
| `k2_describe_40` | describe | yes | 9 | 58 B |
| `k2_explain_34` | explain | yes | 5 | 54 B |

The spans are corpus text, not prompt echo. The prompts are "Explain why some
people are allergic to pollen", "Describe how a rescue team searches for a lost
hiker", "Explain why rivers bend"; none contains the matched bytes. The source
documents are:

- `k2_explain_40` at corpus offset 1,271,347,640: "Citric acid does not cause
  allergic reactions in people who are allergic to oranges and other citrus
  fruits";
- `k2_describe_40` at 1,698,345,043: "This exhibition is jointly produced by the
  National Museum of American History and the National Library of Medicine";
- `k2_explain_34` at 1,858,704,172: "... some NGOs and researchers are concerned
  with the conservation of this subspecies" (the model emitted "rivers and the
  streams" in place of "this subspecies").

Reading: the model reproduces short templated spans (50-58 B, under a quarter of
the 256-byte sample), not whole documents. It is not a copy of a training
document; it is the expected low-level memorisation of a 100M model on one pass.
It is still a finding, because the frozen rubric has no memorisation gate and a
memorised span can inflate a coherence score for that item.

Disposition: recorded, not removed. All three are gate items, so the verdict
record will report the gate with and without them as a sensitivity (alongside
the `k2_explain_49` prompt-contamination sensitivity), never as a substitution
for the frozen 100.

## 3. Judge readiness (resolved 2026-11-29)

At the time of writing both seats were unreachable from `.53`; the hosts
answered nothing at all, so they were powered down rather than serving a
different port:

| seat | endpoint | 8888/1234 | ssh 22 |
|---|---|---|---|
| Qwen | `192.168.178.51` | closed | closed |
| Gemma | `192.168.178.200` | closed | closed |

Plan section 14.2 made this a wait, not a failure: the run was complete, key 1
was measured, generation was done, and only calendar time was lost.

Both seats were brought up later that day. Qwen ran 133 items at ~13 s/item
(19:19-19:44), Gemma at ~120-145 s/item (16:45-21:25), each with `--resume` and
every row on one attempt. Both files carry the same input hash `7b7f93de...` and
system-prompt hash `9edfd92d...` as the generation meta. The gate was then run
and is recorded in `docs/reports/2026-11-29_key2-host100m-verdict.md`.

Commands as run (both seats, same input file; the verdict script refuses files
scored from different inputs):

```
.venv/bin/python scripts/quinn/key2_judge.py \
  --base-url http://192.168.178.51:8888/v1 --model Qwen3.8-Flash-Next \
  --input out/key2_host/gen_host100m.jsonl \
  --out out/key2_host/qwen_host100m.json --log out/key2_host/qwen_host100m.log --resume

.venv/bin/python scripts/quinn/key2_judge.py \
  --base-url http://192.168.178.200:1234/v1 --model gemma-4-31b-it \
  --input out/key2_host/gen_host100m.jsonl \
  --out out/key2_host/gemma_host100m.json --log out/key2_host/gemma_host100m.log --resume

.venv/bin/python scripts/quinn/key2_verdict.py \
  --verdict out/key2_host/qwen_host100m.json \
  --verdict out/key2_host/gemma_host100m.json \
  --generations out/key2_host/gen_host100m.jsonl \
  --out out/key2_host/verdict_host100m.json
```

No `--compare` for the host pass: the calibration files were scored on the
3.62B generations, so a comparison across them would read as a replication
check when it is not one. The frozen replication evidence is the 3.62B pass
(133/133 exact) and is not re-derived here.

## 4. Artifacts

| artifact | sha256 | note |
|---|---|---|
| `out/key2_host/gen_host100m.jsonl` | `7b7f93debc01a576` | 133 rows, committed |
| `out/key2_host/gen_host100m.meta.json` | `15ec780a4ae203c7` | committed |
| `out/host/memorization_host100m.json` | `038227d5ab780bd5` | hits + summary, committed |
| `scripts/quinn/key2_memorization.py` | `c4333f70aabeba43` | checker, committed |
| `out/key2_host/qwen_host100m.json` | `2fdf8b69caac090e` | judge rows, 133 |
| `out/key2_host/gemma_host100m.json` | `759baa35b7b78c20` | judge rows, 133 |
| `out/key2_host/verdict_host100m.json` | `fa906aa129224ec5` | gate result |

## 5. What this does not establish

- The key-2 gate. Measured separately and it fails; see
  `docs/reports/2026-11-29_key2-host100m-verdict.md`. This note is the pre-judge
  record only.
- That the host passes or fails. Generation quality alone does not decide it.
- That memorisation is absent in other samples below 50 bytes. The 50-byte
  threshold is the registered rule; shorter matches were not searched.
