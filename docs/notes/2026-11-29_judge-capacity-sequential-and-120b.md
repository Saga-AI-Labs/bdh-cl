# Judge capacity note: sequential seats, and a 120B cold spare (2026-11-29)

**Status: reference only. Changes no frozen artifact.** The key-2 instrument is
unchanged (Qwen coherence seat, Qwen+Gemma relevance/language; see
`docs/notes/2026-11-24_key2-g0-freeze.md`). This note records two capacity facts
for future planning, in case a more competent judge is ever needed. Using any of
this as a seat would be a change to a frozen artifact and needs a new decision
record.

## 1. The topology assumption that was wrong

The judge topology was planned as if the two seats had to be served at the same
time, i.e. available in parallel. In practice the two seats run **sequentially**:
`key2_judge.py` scores one seat to completion, then the next, and the verdict
script only needs both files at the end. Nothing in the pipeline requires the two
seats to be up together.

That correction matters for capacity, because the two judge boxes are not
symmetric:

| box | class | memory | role |
|---|---|---|---|
| `192.168.178.51` | second Spark (GB10-class) | **128 GB unified** | Qwen seat |
| `192.168.178.200` | RTX 4090 | 24 GB VRAM + 128 GB system RAM | Gemma seat |

Because seats run sequentially, the `.51` box does not need to hold two models at
once. A single large model can occupy its 128 GB unified memory for the whole
sequential pass, be scored, then be unloaded before the next seat runs. That makes
a large class of LLMs available that would **not** fit on the 4090's 24 GB VRAM.
The 4090 box can only run a big model by streaming inactive experts from system
RAM over PCIe, which is the slow path measured in section 2.

So the practical rule is: **for a sequential judge seat, prefer `.51` (128 GB
unified) over `.200` (4090) whenever the model is large.** The 4090 box is fine
for 30B-class models at Q4 and is the binding seat today only because Gemma is
there, not because the hardware is the better host.

## 2. Smoke: gpt-oss-120b as a cold spare

An OpenAI-compatible server was found up on `192.168.178.200:1919`, serving one
model. It is usable but slow, and the slowness is the 4090 + system-RAM expert
offload, exactly as expected.

| field | value |
|---|---|
| endpoint | `http://192.168.178.200:1919/v1` (OpenAI-compatible, FastAPI, `/docs`) |
| model | `gpt-oss-120b` (117B-A5B, MoE, ~5B active/token) |
| context | 131,072 |
| host | RTX 4090, 24 GB VRAM, most experts in 128 GB system RAM |
| server | FreeToken API Server 0.2.3, `maintenance: serving` |

Smoke measurements, temperature 0:

| test | wall | throughput |
|---|---|---|
| short (50 tok) | 7.0 s | 7.1 tok/s (cold start) |
| steady (211 tok, x3) | 11.5-11.7 s each | **~18 tok/s** |
| long (273 tok) | 12.2 s | 22 tok/s |
| streaming time-to-first-token | 5.2 s | - |

Notes on behaviour:

- It is a reasoning model: `reasoning_content` is separate from `content`, and a
  small `max_tokens` (16) is consumed entirely by reasoning and returns empty
  content with `finish_reason=length`. Budget >= a few hundred tokens.
- Steady state is ~18 tok/s with a fixed ~5 s prefill/TTFT per request. Short
  calls are dominated by the 5 s TTFT; long calls amortise it.

**Verdict on usability:** fine for low-volume, latency-tolerant work - a one-off
judge pass over 133 items (roughly 133 x ~12 s serial, ~27 min, comparable to the
Gemma pass), a calibration read, or an occasional second opinion. Not for the
training hot loop or any interactive/high-QPS use. It is a **cold spare**, not a
planned seat.

## 3. What this does and does not change

Does not change:

- The frozen key-2 instrument, thresholds, rubric, prompts, or the recorded host
  verdict (`docs/reports/2026-11-29_key2-host100m-verdict.md`).
- The current seat assignment. Qwen and Gemma remain the seats.

Does record, for future planning only:

- Seats run sequentially, so a large model on `.51` (128 GB unified) is the
  right host for a more competent judge, not the 4090 box.
- `gpt-oss-120b` is reachable and usable at ~18 tok/s on `.200:1919` as a cold
  spare if a one-off large-model read is ever wanted.

## 4. What I did not verify

- Whether any specific larger model is actually installed on `.51` and certified
  for the rubric. This note only establishes that the memory is there and the
  sequential schedule allows it; model choice and certification are separate.
- The `.51` server's behaviour under a full 133-item pass with a large model. The
  smoke was on `.200:1919`, not on `.51`.
- Any change to the frozen instrument. None is proposed here.
