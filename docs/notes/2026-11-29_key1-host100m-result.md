# Key 1 result: 100M host (2026-11-29)

**Verdict: PASS.** `model_nll` 0.855188 against a threshold of 1.087674
nats/byte; order-6 resolution 98.26 % against an 80 % precondition. Both were
fixed in the frozen G0 record (`docs/notes/2026-11-24_host-g0-completion.md`,
section 3.4) before the run started.

This note reports one measurement. It does not report key 2, which needs the
two judge seats (see section 6).

## 1. Run and checkpoint

| field | value |
|---|---|
| run | `out/host/`, `run_name host100m-e1` |
| steps | 488,281 (one pass) |
| wall clock | 395,302 s = 4.575 d |
| final `last` val | 0.9021 nats/byte (ppl 2.46, 1.301 bpw) |
| `best` val | 0.8981 at step 485,000 (diagnostic only) |
| checkpoint | `out/host/bdh_files_host100m-e1_last.pt`, 1,211,153,925 B |
| checkpoint sha256 | `f1516a292dbdceab503bf2b870cc6bb1799bdda63139330ec3d4dade18024803` |
| sha at `done` | same value (recorded by the run before any consumer) |
| sha re-hashed before scoring | same value |

The verdict is scored on `last`, not `best`, per G0 5.4, so the val selection
cannot leak into the gate.

## 2. Instrument

Identical to the frozen one: 128 evenly spaced 512 B offsets on
`data/host/fineweb_val.txt` (65,531 targets after the order-6 warmup trim), the
same positions for the counter and the model, `collect_state=False`, fp32
weights, no mask. The counter is the target-restricted exact byte 6-gram with
seen-context backoff 6 -> 4 -> 0 that reproduced the registered legal 0.8519.

Command:

```
PYTHONPATH=. .venv/bin/python scripts/quinn/key1_score.py \
  --ckpt out/host/bdh_files_host100m-e1_last.pt \
  --val data/host/fineweb_val.txt \
  --ngram out/host/key1_ngram.json \
  --out out/host/key1_host100m.json
```

The `PYTHONPATH` is needed because the frozen scorer imports `pipeline.merge`
and relies on the caller for the repo root on the non-`--legal` path. The
script is unchanged from the G0 hash `35e5a36dec4fbdb1`.

## 3. Result

| quantity | model | 6-gram | delta |
|---|---|---|---|
| mean NLL (nats/byte) | **0.855188** | 1.187673 | **-0.332484** |
| bpw | 1.234 | 1.714 | -0.480 |
| head 0-63 | 1.029955 | 1.181062 | -0.151107 |
| context 64-511 | 0.830221 | 1.188618 | -0.358397 |
| tail 256-511 | 0.811661 | 1.190220 | -0.378559 |
| word start | 2.365041 | 2.783630 | -0.418589 |
| word interior | 0.562299 | 0.894481 | -0.332182 |
| other | 0.574892 | 0.839501 | -0.264609 |

| gate | required | measured |
|---|---|---|
| mean NLL | <= 1.087674 | 0.855188 (margin 0.232486) |
| order-6 resolution | >= 80 % | 98.2573 % |

Delta 95 % CI: **[-0.344242, -0.318676]**, block bootstrap SE 0.006459. The
model is better on 98.44 % of the 512 positions. The CI excludes zero by ~50
standard errors, and the point estimate is 0.23 nats/byte inside the threshold,
so the gate is not a borderline read.

The model wins in every stratum, including word starts, where an n-gram has
almost nothing to go on and the model's 2.365 still beats 2.784. It is not
passing by memorising word interiors alone.

## 4. Reading

The margin's origin, stated at freeze time, was the 3.22B effect size (38 % of
its +0.2635 deficit). The host clears it by 2.3x that margin, which says the
100M on 2 GB is far above a 6-gram on in-domain English. It does not say the
text is coherent: the 3.22B was also above the counter on some strata and still
failed key 2. Key 1 is necessary, not sufficient.

The gap between `last` (0.9021) and the key-1 number (0.8552) is expected: the
training eval samples 100 random crops and the key-1 set is 128 fixed offsets
scored in fp32 with `collect_state=False`. They are different samples and
different numerics; neither is used to adjust the other.

Selection check: the same scorer on `best` (step 485,000, val 0.8981) returns
0.8566, i.e. **0.0014 worse** than `last` on the key-1 set. Val selection did not
buy a better key-1 number, which is the outcome the `last` rule was chosen to
avoid having to trust.

## 5. Stop rule

Not triggered, and not applicable in the end: the run reached 488,281. Over the
last 50,000 steps val improved 0.9064 -> 0.8981 (best) and the final `last` was
0.9021, so the "<0.005 over 50k" arm of the rule was false and the run was
never a candidate for early stop. The run was also never killed: one process,
launched 2026-11-25T00:39:36 CET, finished 2026-11-29T14:28 CET.

## 6. Next: key 2 readiness

Key 2 is the next phase and the only judge consumer. At the time of writing,
both endpoints are unreachable from `.53`:

| seat | endpoint | state |
|---|---|---|
| Qwen | `192.168.178.51:8888` | port closed, no ICMP reply |
| Gemma | `192.168.178.200:1234` | port closed, no ICMP reply |

Per plan section 14.2 this is P2, a wait, not a failure: the host run is
complete and nothing is lost except calendar time. Generation does not need a
judge and is running now; judging starts when the endpoints answer.

## 7. Artifacts

| artifact | sha256 |
|---|---|
| `out/host/key1_host100m.json` | `6cce12ecd7db8f94` |
| `out/host/key1_host100m_best.json` (diagnostic) | `524dfab1825e9eba` |
| `out/host/key1_ngram.json` (frozen) | `74426d2f2f52467e` |
| `out/host/bdh_files_host100m-e1_done.json` | `77d13ad52b89c342` |
| `out/host/host100m-e1.log` | committed, 152 KB |

## 8. What this does not establish

- Key 2, coherence or language quality. Not measured yet.
- Output memorisation. The 50-byte check is run on the generations and
  recorded separately.
- That a 100M host is sufficient for the graft phase. That is key 2's call.
