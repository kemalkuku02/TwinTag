"""Reproduce the WDC pair and fixed-gallery experiments without touching the application DB."""

import gzip
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
from catboost import CatBoostClassifier, Pool
from sklearn.feature_extraction.text import TfidfVectorizer

from attributes import attributes, conflicts, features, norm, vector
from domain import AUTO, REVIEW
from embeddings import REV, encode
from experiment import classification, fit, generate, metrics, optimal, variants
from matching import Index, policy, predict, summary
from wdc import files, url

NAMES = features + ["numbers", "codes", "token_coverage", "title_equal"]
BASE = Path("models/ru-en-v2")


def get(row, k):
    return {f: row[f + "_" + k] or "" for f in ("title", "brand")}


def validate(splits):
    seen = set()
    counts = []
    for rows in splits:
        records = set()
        for row in rows:
            if row["label"] not in (0, 1):
                raise ValueError("Invalid label")
            for side in ("left", "right"):
                records.add(row["id_" + side])
        if seen & records:
            raise ValueError("Offer leakage")
        seen.update(records)
        counts.append(len(records))
    return counts


def gallery(rows):
    products, offers = [], []
    seen = set()
    for row in rows:
        if row["label"]:
            if (
                row["cluster_id_left"] != row["cluster_id_right"]
                or row["cluster_id_left"] in seen
            ):
                raise ValueError("Expected one positive pair per cluster")
            seen.add(row["cluster_id_left"])
            pid = str(row["id_right"])
            products.append(dict(get(row, "right"), id=pid))
            offers.append(dict(get(row, "left"), truth=pid))
    return products, offers


def lexical(row, cos=0):
    x, y = get(row, "left"), get(row, "right")
    a, b = [norm(v["title"]) for v in (x, y)]

    def overlap(pattern):
        u, v = (set(re.findall(pattern, t)) for t in (a, b))
        return len(u & v) / max(1, min(len(u), len(v)))

    return vector(x, y, cos) + [
        overlap(r"\d+"),
        overlap(r"\b\w*\d\w*\b"),
        overlap(r"\w+"),
        int(a == b and bool(a)),
    ]


def rule(row):
    x, y = get(row, "left"), get(row, "right")
    a, b = attributes(x), attributes(y)
    same = bool(
        a["brand"]
        and a["brand"] == b["brand"]
        and a["model"]
        and a["model"] == b["model"]
    )
    return int(
        not conflicts(x, y)
        and (same or (bool(x["title"]) and norm(x["title"]) == norm(y["title"])))
    )


def explain(model, x, names, y, t):
    pool = Pool(np.asarray(x))
    values = model.get_feature_importance(pool, type="ShapValues", thread_count=4)
    raw = model.predict(pool, prediction_type="RawFormulaVal")
    error = float(np.max(np.abs(values.sum(axis=1) - raw)))
    if error > 1e-5:
        raise ValueError("Invalid SHAP reconstruction")
    p = model.predict_proba(pool)[:, 1]
    examples = []
    for kind, idx in [
        ("FP", np.flatnonzero((p >= t) & (np.asarray(y) == 0))),
        ("FN", np.flatnonzero((p < t) & (np.asarray(y) == 1))),
    ]:
        for i in sorted(idx, key=lambda i: -p[i] if kind == "FP" else p[i])[:3]:
            examples.append(
                dict(
                    type=kind,
                    row=int(i) + 1,
                    score=float(p[i]),
                    base=float(values[i, -1]),
                    contributions={
                        names[j]: float(values[i, j])
                        for j in np.argsort(-abs(values[i, :-1]))[:4]
                    },
                )
            )
    return dict(
        maxResidual=error,
        examples=examples,
        importance=dict(zip(names, np.abs(values[:, :-1]).mean(axis=0).tolist())),
    )


def decisions(data, model, t, gap, cosine=None, trained=None):
    products, xs = data
    methods = ["constant", "CatBoost"] + (
        [] if cosine is None else ["MiniLM", "WDC_CatBoost"]
    )
    result = {}
    links = {}
    for method in methods:
        groups = list(Index(products).search(xs))
        if method == "CatBoost":
            predict(model, groups)
        elif method == "WDC_CatBoost":
            # Retain exactly the same top K, conflicts, and tie-breaking.
            classifier, tf = trained
            titles = {p["id"]: p for p in products}
            candidates = [(x, c, titles[c["id"]]) for x, g in zip(xs, groups) for c in g]
            xs_tf, ys_tf = [
                tf.transform(
                    [(a[i]["brand"] + " " + a[i]["title"]).strip() for a in candidates]
                )
                for i in [0, 2]
            ]
            sims = np.asarray(xs_tf.multiply(ys_tf).sum(axis=1)).ravel()
            inputs = [
                lexical(
                    {
                        f + "_" + k: item[f]
                        for k, item in [("left", x), ("right", y)]
                        for f in ("brand", "title")
                    },
                    sim,
                )
                for (x, _, y), sim in zip(candidates, sims)
            ]
            for (_, c, _), prob in zip(
                candidates, classifier.predict_proba(inputs)[:, 1]
            ):
                c["score"] = float(prob)
        else:
            for x, group in zip(xs, groups):
                for c in group:
                    c["score"] = 1.0 if method == "constant" else cosine(x, c["id"])
        rows = [dict(summary(x, group), truth=x["truth"]) for x, group in zip(xs, groups)]
        accepted = [policy(r, t, gap)[0] for r in rows]
        links[method] = [r["id"] if s == AUTO else None for s, r in zip(accepted, rows)]
        result[method] = dict(
            metrics(rows, t, gap),
            changedVsConstant=sum(
                a != b for a, b in zip(links["constant"], links[method])
            ),
            reviewTop1=sum(
                bool(r["truth"]) and r["truth"] == r["id"]
                for r, s in zip(rows, accepted)
                if s == REVIEW
            ),
            top1=sum(bool(r["truth"]) and r["truth"] == r["id"] for r in rows),
        )
    return result


def run(path, download):
    if (
        hashlib.sha256(path.read_bytes()).hexdigest()
        != "57fca0c66bd1d7a09298dfb5df4ed6428251487517e9cfbce209aad99388359d"
    ):
        raise ValueError("Invalid 50pair archive")
    with zipfile.ZipFile(path) as z:
        splits = [
            [json.loads(line) for line in gzip.decompress(z.read(f)).splitlines()]
            for f in files
        ]
    counts = validate(splits)
    train, val, test = splits
    if {r["cluster_id_" + k] for r in train + val for k in ("left", "right")} & {
        r["cluster_id_" + k] for r in test for k in ("left", "right")
    }:
        raise ValueError("Test clusters overlap development")
    model = CatBoostClassifier().load_model(str(BASE / "base.cbm"))
    cfg = json.loads((BASE / "base.json").read_text(encoding="utf8"))
    report = dict(
        source=url, splits=files, offers=counts, minilm=REV, ablation={}, pair={}, shap={}
    )

    def text(x):
        return (x["brand"] + " " + x["title"]).strip()

    vocab = sorted({text(get(r, k)) for r in train for k in ("left", "right")})
    tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4)).fit(vocab)
    blocks = []
    for rows in splits:
        print("Encoding", len(rows), flush=True)
        keys = [[text(get(r, k)) for r in rows] for k in ("left", "right")]
        titles = sorted(set(keys[0] + keys[1]))
        embedding = dict(zip(titles, encode(titles, Path("state/minilm"), download)))
        cos = np.array([embedding[a] @ embedding[b] for a, b in zip(*keys)])
        left, right = map(tf.transform, keys)
        sims = np.asarray(left.multiply(right).sum(axis=1)).ravel()
        x = np.array([lexical(r, c) for r, c in zip(rows, sims)])
        y = np.array([r["label"] for r in rows], dtype=int)
        blocks.append((x, y, cos))
    (_, _, _), (vx, vy, vc), (tx, ty, tc) = blocks

    def measure(name, v, s, t=None):
        if t is None:
            t = optimal(vy, v)
        m = classification(ty, s, t)
        m.pop("curve")
        report["pair"][name] = m
        return t

    measure("brand_model_rules", None, [rule(r) for r in test], 1.0)
    measure("TF-IDF", vx[:, 0], tx[:, 0])
    measure("MiniLM", vc, tc)
    for name in ["CatBoost_v2", "WDC_CatBoost", "WDC_CatBoost_MiniLM"]:
        matrices = [
            x[:, : len(features)]
            if name == "CatBoost_v2"
            else np.column_stack((x, cos))
            if name.endswith("MiniLM")
            else x
            for x, _, cos in blocks
        ]
        classifier = model if name == "CatBoost_v2" else fit(matrices[0], blocks[0][1])
        if name == "WDC_CatBoost":
            trained = (classifier, tf)
        threshold = measure(
            name, *(classifier.predict_proba(x)[:, 1] for x in matrices[1:])
        )
        report["shap"][name] = explain(
            classifier,
            matrices[2],
            (NAMES + ["MiniLM"])[: matrices[2].shape[1]],
            ty,
            threshold,
        )
    real = gallery(test)
    byid = {p["id"]: embedding[text(p)] for p in real[0]}
    for name, sample in [
        ("main", generate(2000, 40)),
        ("variants", variants(7000, 30)),
        ("control", generate(4000, 35)),
        ("wdc", real),
    ]:
        report["ablation"][name] = decisions(
            sample,
            model,
            cfg["threshold"],
            cfg["gap"],
            (lambda x, k: float(embedding[text(x)] @ byid[k])) if name == "wdc" else None,
            trained,
        )
    Path("docs/benchmark.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    print({k: v["f1"] for k, v in report["pair"].items()})


if __name__ == "__main__":
    run(Path(sys.argv[1]), "--download" in sys.argv)
