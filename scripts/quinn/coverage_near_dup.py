"""Coverage diagnosis, pass 2: near-duplicate templated share and combined L.

Exact dedupe (carve_manifest) already showed whole-document copies are 0.573 %
of bytes. This script measures the thing exact dedupe cannot see: documents that
share a template with different slots (32-byte shingle Jaccard >= 0.8), which is
the text that most rewards phrase-level repetition.

Method (plan section 4.2): MinHash + LSH over a deterministic document sample.
The sample is drawn evenly over the train set in hash order; the near-duplicate
byte share and the combined low-structure share L are ratio estimates over that
sample (unbiased for the full train byte share up to sampling error, reported).

Combined L = byte share of sampled documents flagged low-structure by the census
(short / list / table / boilerplate-heavy, read from census_per_doc.jsonl) OR
near-duplicate here. L_core (census only, full set) is reported alongside.

CPU only, deterministic (fixed seed). Requires census_per_doc.jsonl.
Usage:
  .venv/bin/python scripts/quinn/coverage_near_dup.py [--sample 40000] [--perms 64]
"""

import argparse
import hashlib
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_host_corpus as B  # noqa: E402

OUT_DIR = "out/coverage"
M = (1 << 61) - 1  # Mersenne prime for the permutation family


def splitmix64(x):
    x = (x + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9 & 0xFFFFFFFFFFFFFFFF
    x = (x ^ (x >> 27)) * 0x94D049BB133111EB & 0xFFFFFFFFFFFFFFFF
    return x ^ (x >> 31)


def shingle_hashes(b):
    """Vectorised 64-bit hash of every 32-byte shingle in b."""
    n = len(b)
    if n < 32:
        return np.empty(0, dtype=np.uint64)
    arr = np.frombuffer(b, dtype=np.uint8)
    win = np.lib.stride_tricks.sliding_window_view(arr, 32)  # (n-31, 32)
    words = win.view(np.uint64).reshape(win.shape[0], 4)     # 4 x uint64 per shingle
    h = np.zeros(win.shape[0], dtype=np.uint64)
    for c in range(4):
        h ^= splitmix64(words[:, c].astype(np.uint64))
    return h


def signature(h, a, bb):
    """MinHash signature (len(a),) of one document's shingle hashes."""
    if len(h) == 0:
        return np.full(len(a), M, dtype=np.uint64)
    perm = (a[:, None] * h[None, :].astype(np.uint64) + bb[:, None]) % np.uint64(M)
    return perm.min(axis=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=40000)
    ap.add_argument("--perms", type=int, default=64)
    ap.add_argument("--threshold", type=float, default=0.8)
    args = ap.parse_args()

    print("reconstruct the train document set (builder logic) ...")
    recs, total = B.scan(B.SHARDS)
    distinct, rep, keep = B.dedupe(recs)
    sel, sizes, counts, meta = B.carve(recs, distinct)
    train = sorted(g for g, (sp, rk) in sel.items() if sp == "train")
    n_train = len(train)
    print("  train docs %d" % n_train)

    # deterministic evenly-spaced sample over the train set (source row order)
    k = min(args.sample, n_train)
    pos = np.unique(np.linspace(0, n_train - 1, k).round().astype(int))
    want = {train[p] for p in pos}  # map positions in the sorted train list to gidx
    print("  sample %d docs (of %d)" % (len(want), n_train))

    rng = np.random.default_rng(1337)
    a = rng.integers(1, M, size=args.perms, dtype=np.uint64)
    bb = rng.integers(0, M, size=args.perms, dtype=np.uint64)

    sigs = {}
    nbytes = {}
    ch_of = {}
    gidx = -1
    done = 0
    for si, rg, i, doc_id, b in B.iter_docs(B.SHARDS):
        gidx += 1
        if gidx not in want:
            continue
        sigs[gidx] = signature(shingle_hashes(b), a, bb)
        nbytes[gidx] = len(b)
        ch_of[gidx] = hashlib.sha256(b).hexdigest()
        done += 1
        if done % 5000 == 0:
            print("  signatures %d/%d" % (done, len(want)), flush=True)

    # LSH banding: 16 bands x 4 rows
    rows = 4
    nband = args.perms // rows
    near = set()
    ids = list(sigs.keys())
    for band in range(nband):
        cols = slice(band * rows, (band + 1) * rows)
        buckets = {}
        for g in ids:
            key = sigs[g][cols].tobytes()
            buckets.setdefault(key, []).append(g)
        for key, members in buckets.items():
            if len(members) < 2:
                continue
            if len(members) > 60:  # cap runaway buckets
                members = members[:60]
            for x in range(len(members)):
                for y in range(x + 1, len(members)):
                    gx, gy = members[x], members[y]
                    if gx in near and gy in near:
                        continue
                    est = float((sigs[gx] == sigs[gy]).mean())
                    if est >= args.threshold:
                        near.add(gx); near.add(gy)

    samp_bytes = sum(nbytes.values())
    near_bytes = sum(nbytes[g] for g in near)

    # combined L on the sample, using census flags
    per_path = os.path.join(OUT_DIR, "census_per_doc.jsonl")
    flags = {}
    if os.path.exists(per_path):
        for line in open(per_path):
            r = json.loads(line)
            flags[r["ch"]] = (r["short"] or r["list"] or r["table"] or r["boil"])
    else:
        print("WARNING: %s missing; combined L cannot be computed" % per_path)

    union_bytes = 0
    union_docs = 0
    lcore_bytes = 0
    miss = 0
    for g in want:
        n = nbytes[g]
        if ch_of[g] not in flags:
            miss += 1
            continue
        lc = flags[ch_of[g]]
        nd = g in near
        if lc:
            lcore_bytes += n
        if lc or nd:
            union_bytes += n
            union_docs += 1
    if miss:
        raise SystemExit("%d sampled docs missing from census_per_doc" % miss)

    out = {
        "schema": "coverage_near_dup_v1",
        "date": "2026-11-29",
        "method": "MinHash (perms=%d) + LSH (16 bands x 4 rows), 32-byte shingles, J>=%.2f"
                  % (args.perms, args.threshold),
        "sample": {"docs": len(want), "of": n_train,
                   "seed": 1337, "selection": "evenly spaced over source row order"},
        "near_duplicate": {
            "docs": len(near), "bytes": near_bytes,
            "doc_share": round(len(near) / len(want), 4),
            "byte_share": round(near_bytes / samp_bytes, 4) if samp_bytes else 0.0,
        },
        "combined_L": {
            "docs": union_docs, "bytes": union_bytes,
            "doc_share": round(union_docs / len(want), 4),
            "byte_share": round(union_bytes / samp_bytes, 4) if samp_bytes else 0.0,
            "definition": "sampled docs flagged low-structure by census OR near-duplicate",
        },
        "L_core_on_sample": {
            "byte_share": round(lcore_bytes / samp_bytes, 4) if samp_bytes else 0.0,
            "note": "census L_core recomputed on the sample for a like-for-like comparison",
        },
        "note": "byte shares are ratio estimates over a random document sample; "
                "the full-set L_core is in coverage_census.json",
    }
    path = os.path.join(OUT_DIR, "coverage_near_dup.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    print(json.dumps({"near_dup_byte_share": out["near_duplicate"]["byte_share"],
                      "combined_L_byte_share": out["combined_L"]["byte_share"],
                      "L_core_on_sample": out["L_core_on_sample"]["byte_share"]}, indent=1))
    print("wrote", path)


if __name__ == "__main__":
    main()