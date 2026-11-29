"""Check key-2 generations for verbatim overlap with the host corpus.

The plan (G0 section 8, "Not covered") requires an output-memorisation check
after the run: does any 50-byte window of a generation occur verbatim in the
training carve? A 100M model trained for one pass on 2 GB is not expected to
memorise, but "not expected" is not a measurement.

Method: exact. Every WINDOW-byte window of every sample is hashed with a
polynomial hash over the byte values; the corpus is scanned in chunks with the
same hash, and every hash hit is confirmed by a direct byte comparison, so a
hash collision cannot produce a false positive. A confirmed hit is reported
with the prompt id, the offset inside the sample, and the corpus offset.

Usage:
  .venv/bin/python scripts/quinn/key2_memorization.py \
      --generations out/key2_host/gen_host100m.jsonl \
      --corpus data/host/fineweb_train.txt \
      --out out/host/memorization_host100m.json
"""

import argparse
import datetime
import hashlib
import json
import os

import numpy as np

WINDOW = 50
BASE = 257            # odd, so BASE has an inverse mod 2**64
CHUNK = 1 << 25       # 32 MiB per hash chunk


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()


def load_samples(path):
    rows = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            raw = bytes.fromhex(row["sample_hex"]) if "sample_hex" in row else \
                row["sample_text"].encode("utf-8", "replace")
            rows.append({"id": row["id"], "bytes": raw})
    return rows


def _powers(base, length):
    """powers[j] = base**j mod 2**64, built by doubling blocks."""
    p = np.empty(length, dtype=np.uint64)
    p[0] = 1
    step = 1
    while step < length:
        hi = min(2 * step, length)
        p_step = p[step - 1] * np.uint64(base)
        p[step:hi] = p[:hi - step] * p_step
        step *= 2
    return p


def window_hashes(rows, window):
    """Hash every window of every sample.

    Orientation matches the corpus scan: h[k] = sum_j b[k+j] * BASE**j, so a
    corpus window and a sample window of the same bytes hash equally.
    """
    powers = _powers(BASE, window)
    out = {}
    for row in rows:
        b = np.frombuffer(row["bytes"], dtype=np.uint8).astype(np.uint64)
        n = len(b) - window + 1
        if n <= 0:
            continue
        acc = np.zeros(n, dtype=np.uint64)
        for j in range(window):
            acc += b[j:j + n] * powers[j]
        for i in range(n):
            out.setdefault(int(acc[i]), []).append((row["id"], i))
    return out


def scan_corpus(path, wanted, wanted_bytes, window):
    """Return confirmed hits as {corpus_offset, prompt, sample_offset, bytes}."""
    keys = np.array(sorted(wanted.keys()), dtype=np.uint64)
    hits = []
    powers = _powers(BASE, CHUNK + window)
    inv_base = pow(BASE, -1, 1 << 64)
    inv_powers = _powers(inv_base, CHUNK + window)

    with open(path, "rb") as f:
        start = 0
        carry = b""
        while True:
            block = f.read(CHUNK)
            if not block:
                break
            buf = carry + block
            arr = np.frombuffer(buf, dtype=np.uint8).astype(np.uint64)
            n = len(arr) - window + 1
            if n > 0:
                weighted = arr * powers[:len(arr)]
                cum = np.empty(len(weighted) + 1, dtype=np.uint64)
                cum[0] = 0
                cum[1:] = np.cumsum(weighted)
                h = (cum[window:window + n] - cum[:n]) * inv_powers[:n]
                pos = np.searchsorted(keys, h)
                pos = np.clip(pos, 0, len(keys) - 1)
                hit = keys[pos] == h
                if hit.any():
                    for i in np.nonzero(hit)[0]:
                        hv = int(h[i])
                        off = start + i
                        for sid, soff in wanted[hv]:
                            a = buf[i:i + window]
                            b = wanted_bytes[sid][soff:soff + window]
                            if a == b:
                                hits.append({"corpus_offset": int(off),
                                             "prompt": sid,
                                             "sample_offset": int(soff),
                                             "bytes": a.decode("utf-8", "replace")})
            carry = buf[-(window - 1):]
            start += len(buf) - len(carry)
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--generations", required=True)
    ap.add_argument("--corpus", nargs="*", default=["data/host/fineweb_train.txt"])
    ap.add_argument("--window", type=int, default=WINDOW)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    window = args.window
    rows = load_samples(args.generations)
    wanted_bytes = {r["id"]: r["bytes"] for r in rows}
    print(f"{len(rows)} samples | {sum(len(r['bytes']) for r in rows):,} generated bytes "
          f"| window {window} B")
    wanted = window_hashes(rows, window)
    print(f"{sum(len(v) for v in wanted.values()):,} distinct sample windows")

    all_hits = []
    per_corpus = {}
    for path in args.corpus:
        hits = scan_corpus(path, wanted, wanted_bytes, window)
        per_corpus[os.path.basename(path)] = {
            "path": path,
            "bytes": os.path.getsize(path),
            "sha256": sha256_file(path),
            "hits": len(hits),
        }
        print(f"{path}: {len(hits)} confirmed {window}-byte hits")
        all_hits.extend(hits)

    # A run of k consecutive hit windows is a single verbatim span of k+window-1
    # bytes; report that span per prompt so a hit is readable as an overlap.
    by_prompt = {}
    for h in all_hits:
        by_prompt.setdefault(h["prompt"], []).append(h)
    summary = {}
    for pid, hs in by_prompt.items():
        offs = sorted(h["sample_offset"] for h in hs)
        best = run = 1
        for a, b in zip(offs, offs[1:]):
            run = run + 1 if b == a + 1 else 1
            best = max(best, run)
        summary[pid] = {"windows": len(hs),
                        "max_verbatim_bytes": best + window - 1,
                        "sample_offsets": [min(offs), max(offs)]}

    doc = {
        "schema": "key2_memorization_v1",
        "date": datetime.date.today().isoformat(),
        "generations": args.generations,
        "generations_sha256": sha256_file(args.generations),
        "samples": len(rows),
        "window_bytes": window,
        "method": "exact polynomial hash over every window, confirmed by byte compare",
        "corpora": per_corpus,
        "hits": all_hits,
        "summary": summary,
        "result": "clean" if not all_hits else "overlap",
    }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    for h in all_hits[:10]:
        print(f"  {h['prompt']} @ sample {h['sample_offset']} | corpus {h['corpus_offset']} | "
              f"{h['bytes']!r}")
    print("result:", doc["result"], "->", args.out)


if __name__ == "__main__":
    main()
