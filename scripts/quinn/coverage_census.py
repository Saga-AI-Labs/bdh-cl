"""Coverage diagnosis, pass 1: structure census of the real training documents.

Answers the two branch-B questions on the exact 2 GB the host model saw:

  Q1  how much of the train bytes are low-structure (short / list / table /
      boilerplate-heavy) text that rewards repetition;
  Q2  how much long-range structure the mixture contains (S).

Documents are reconstructed from the source parquet with the builder's own
hash / dedupe / split / cap logic (build_host_corpus), never by splitting the
carve text on the \\n\\n join: FineWeb-Edu documents contain internal blank
lines, so a text split would over-split and bias exactly the length and
structure metrics under test.

Outputs (out/coverage/):
  census_per_doc.jsonl   one line per train document, keyed by content sha256
  coverage_census.json   summary: L_core, S, distributions, cross-checks

The near-duplicate share and the combined L are produced by
coverage_near_dup.py, which reads census_per_doc.jsonl.

CPU only, deterministic. Usage:
  .venv/bin/python scripts/quinn/coverage_census.py
"""

import hashlib
import json
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_host_corpus as B  # noqa: E402
from key2_verdict import longest_repeated, distinct_n  # noqa: E402

OUT_DIR = "out/coverage"
REPEAT_MAX = 8192          # skip longest_repeated above this (O(n log n) guard)
BOILER_LINE_MAX = 60       # a "short" line for boilerplate detection
BOILER_DF = 0.001          # line is boilerplate if in >= 0.1% of documents
BOILER_BYTE_FRAC = 0.5     # doc is boilerplate-heavy if >= 50% of bytes are boilerplate
TERM = (b".", b"!", b"?")


def line_hash(line):
    return int.from_bytes(hashlib.blake2b(line, digest_size=8).digest(), "big")


def ends_terminal(line):
    s = line.rstrip().rstrip(b"\"'")
    return s.endswith(TERM)


def novel_curve(b):
    """Novel-4-gram fraction per byte-offset bucket.

    Buckets: 0:0-128 1:128-256 2:256-512 3:512-1024 4:>1024 (start offset).
    Returns (e, late, non_sat, buckets) where e is the 0-128 novelty, late is
    the >1024 novelty (or 512-1024 if no >1024 content), and non_sat applies
    the frozen test: late >= 0.5*e and late >= 0.10.
    """
    seen = set()
    new = [0, 0, 0, 0, 0]
    tot = [0, 0, 0, 0, 0]
    n = len(b)
    for i in range(n - 3):
        g = b[i:i + 4]
        if g not in seen:
            seen.add(g)
            if i < 128:
                new[0] += 1
            elif i < 256:
                new[1] += 1
            elif i < 512:
                new[2] += 1
            elif i < 1024:
                new[3] += 1
            else:
                new[4] += 1
        if i < 128:
            tot[0] += 1
        elif i < 256:
            tot[1] += 1
        elif i < 512:
            tot[2] += 1
        elif i < 1024:
            tot[3] += 1
        else:
            tot[4] += 1
    nov = [round(new[k] / tot[k], 4) if tot[k] else None for k in range(5)]
    e = nov[0]
    late = nov[4] if nov[4] is not None else nov[3]
    non_sat = None
    if e is not None and late is not None and e > 0:
        non_sat = bool(late >= 0.5 * e and late >= 0.10)
    return e, late, non_sat, nov


def shape(b):
    """Line-shape metrics for one document."""
    lines = b.split(b"\n")
    nonempty = [ln for ln in lines if ln]
    n_lines = len(nonempty)
    out = {"n_lines": n_lines, "median_line": None, "list": False, "table": False}
    if not n_lines:
        return out
    lens = sorted(len(ln) for ln in nonempty)
    out["median_line"] = lens[n_lines // 2]
    not_term = sum(1 for ln in nonempty if not ends_terminal(ln))
    out["list"] = bool(n_lines >= 5 and out["median_line"] < 40 and not_term / n_lines >= 0.6)
    pipe = sum(1 for ln in nonempty if b"|" in ln)
    tabs = sum(1 for ln in nonempty if ln.count(b"\t") >= 2)
    out["table"] = bool(n_lines >= 3 and (pipe / n_lines >= 0.30 or tabs / n_lines >= 0.30))
    out["_nonempty"] = nonempty  # internal, stripped before write
    return out


def pct(vals, ps=(10, 50, 90, 99)):
    v = sorted(vals)
    if not v:
        return {}
    return {("p%d" % p): v[min(len(v) - 1, int(p / 100 * (len(v) - 1)))] for p in ps}


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    print("pass 0: reconstruct the train document set (builder logic) ...")
    recs, total = B.scan(B.SHARDS)
    distinct, rep, keep = B.dedupe(recs)
    sel, sizes, counts, meta = B.carve(recs, distinct)
    train = {g for g, (sp, rk) in sel.items() if sp == "train"}
    print("  train docs %d | train bytes %d" % (len(train), sizes["train"]))

    # cross-check against the frozen carve manifest
    man = json.load(open(os.path.join(B.OUT_DIR, "carve_manifest.json")))
    mtr = man["splits"]["train"]
    assert len(train) == mtr["documents"], (len(train), mtr["documents"])
    assert sizes["train"] == mtr["bytes"], (sizes["train"], mtr["bytes"])
    print("  cross-check vs carve_manifest: documents and bytes match")

    # pass 1: per-doc metrics + short-line document frequency
    print("pass 1: per-document metrics + short-line df ...")
    df = {}
    per = []
    total_bytes = 0
    gidx = -1
    for si, rg, i, doc_id, b in B.iter_docs(B.SHARDS):
        gidx += 1
        if gidx not in train:
            continue
        total_bytes += len(b)
        sh = shape(b)
        nonempty = sh.pop("_nonempty")
        for ln in nonempty:
            if len(ln) < BOILER_LINE_MAX:
                h = line_hash(ln)
                df[h] = df.get(h, 0) + 1
        e, late, non_sat, nov = novel_curve(b)
        lr = longest_repeated(b) if len(b) <= REPEAT_MAX else None
        d4 = distinct_n(b)
        per.append({
            "ch": hashlib.sha256(b).hexdigest(),
            "n": len(b),
            "lines": sh["n_lines"],
            "median_line": sh["median_line"],
            "list": sh["list"],
            "table": sh["table"],
            "e": e, "late": late, "non_sat": non_sat, "nov": nov,
            "distinct4": d4,
            "lr": lr,
            "_short_bytes": None,  # filled in pass 2
        })
    n_docs = len(per)
    print("  docs %d | bytes %d" % (n_docs, total_bytes))

    boiler = {h for h, c in df.items() if c >= BOILER_DF * n_docs}
    print("  boilerplate line hashes: %d" % len(boiler))

    # pass 2: boilerplate byte share per doc (needs the completed df)
    print("pass 2: boilerplate byte share ...")
    gidx = -1
    k = 0
    for si, rg, i, doc_id, b in B.iter_docs(B.SHARDS):
        gidx += 1
        if gidx not in train:
            continue
        short_bytes = 0
        for ln in b.split(b"\n"):
            if ln and len(ln) < BOILER_LINE_MAX and line_hash(ln) in boiler:
                short_bytes += len(ln) + 1
        per[k]["_short_bytes"] = short_bytes
        k += 1

    # per-doc flags and accumulators
    n_short = n_list = n_table = n_boil = 0
    b_short = b_list = b_table = b_boil = 0
    b_sat = 0          # bytes in docs >=1024 that are non-saturating
    n_sat = 0
    b_long = 0         # bytes in docs >= 1024
    n_long = 0
    len_bytes = []
    d4_all = []
    lr_vals = []
    lr_skipped = 0
    for r in per:
        n = r["n"]
        len_bytes.append(n)
        d4_all.append(r["distinct4"])
        if r["lr"] is None:
            lr_skipped += 1
        else:
            lr_vals.append(r["lr"])
        is_short = n < 512
        is_boil = n > 0 and r["_short_bytes"] / n >= BOILER_BYTE_FRAC
        r["short"] = is_short
        r["boil"] = is_boil
        if is_short:
            n_short += 1; b_short += n
        if r["list"]:
            n_list += 1; b_list += n
        if r["table"]:
            n_table += 1; b_table += n
        if is_boil:
            n_boil += 1; b_boil += n
        if n >= 1024:
            n_long += 1; b_long += n
            if r["non_sat"]:
                n_sat += 1; b_sat += n

    # write per-doc (strip internal fields)
    per_path = os.path.join(OUT_DIR, "census_per_doc.jsonl")
    with open(per_path, "w") as f:
        for r in per:
            r.pop("_short_bytes", None)
            f.write(json.dumps(r) + "\n")

    def bw(x):
        return round(x / total_bytes, 4) if total_bytes else 0.0

    def dw(x):
        return round(x / n_docs, 4) if n_docs else 0.0

    L_core = {"short": b_short, "list": b_list, "table": b_table, "boil": b_boil}
    L_core_union = sum(1 for r in per if r["short"] or r["list"] or r["table"] or r["boil"])
    L_core_union_bytes = sum(r["n"] for r in per if r["short"] or r["list"] or r["table"] or r["boil"])

    summary = {
        "schema": "coverage_census_v1",
        "date": "2026-11-29",
        "source": "build_host_corpus reconstruction of data/host/fineweb_train.txt",
        "train_documents": n_docs,
        "train_bytes": total_bytes,
        "cross_check": {"manifest_documents": mtr["documents"], "manifest_bytes": mtr["bytes"],
                        "documents_match": len(train) == mtr["documents"],
                        "bytes_match": sizes["train"] == mtr["bytes"]},
        "length_bytes": {"min": min(len_bytes), "max": max(len_bytes), **pct(len_bytes)},
        "byte_share_lt": {t: bw(sum(n for n in len_bytes if n < t))
                          for t in (256, 512, 1024, 2048)},
        "doc_share_lt": {t: dw(sum(1 for n in len_bytes if n < t))
                         for t in (256, 512, 1024, 2048)},
        "low_structure_core": {
            "short_lt512": {"docs": n_short, "bytes": b_short, "byte_share": bw(b_short), "doc_share": dw(n_short)},
            "list": {"docs": n_list, "bytes": b_list, "byte_share": bw(b_list), "doc_share": dw(n_list)},
            "table": {"docs": n_table, "bytes": b_table, "byte_share": bw(b_table), "doc_share": dw(n_table)},
            "boilerplate_heavy": {"docs": n_boil, "bytes": b_boil, "byte_share": bw(b_boil), "doc_share": dw(n_boil)},
            "union_any": {"docs": L_core_union, "bytes": L_core_union_bytes,
                          "byte_share": bw(L_core_union_bytes), "doc_share": dw(L_core_union)},
            "note": "L_core excludes near-duplicate templated text; coverage_near_dup.py adds it",
        },
        "long_range": {
            "docs_ge1024": n_long, "bytes_ge1024": b_long, "byte_share_ge1024": bw(b_long),
            "non_saturating": {"docs": n_sat, "bytes": b_sat,
                               "byte_share": bw(b_sat), "doc_share": dw(n_sat),
                               "S": bw(b_sat)},
            "definition": "S = byte share in docs >=1024 B with late >= 0.5*e and late >= 0.10",
        },
        "internal_repetition": {
            "distinct4_mean": round(st.mean(d4_all), 4),
            "distinct4_median": round(st.median(d4_all), 4),
            "longest_repeat_bytes": {"max": max(lr_vals), "median": int(st.median(lr_vals)),
                                     **{("p%d" % p): sorted(lr_vals)[int(p / 100 * (len(lr_vals) - 1))]
                                        for p in (90, 99)}},
            "longest_repeat_skipped_docs_gt_%d" % REPEAT_MAX: lr_skipped,
        },
        "boilerplate_lines": {"max_line_bytes": BOILER_LINE_MAX, "df_threshold": BOILER_DF,
                              "count": len(boiler)},
        "outputs": {"per_doc": per_path},
    }
    out = os.path.join(OUT_DIR, "coverage_census.json")
    with open(out, "w") as f:
        json.dump(summary, f, indent=1)
        f.write("\n")
    print(json.dumps({"L_core_union_byte_share": bw(L_core_union_bytes),
                      "S": bw(b_sat), "train_bytes": total_bytes}, indent=1))
    print("wrote", out)
    print("wrote", per_path)


if __name__ == "__main__":
    main()