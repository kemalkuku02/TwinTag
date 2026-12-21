import importlib.metadata
import json
import platform
import random
import sys
import time

import numpy as np
from sklearn.metrics import confusion_matrix, precision_recall_curve

from domain import AUTO, REVIEW, feedback, now
from matching import (
    CatBoostClassifier,
    Index,
    K,
    features,
    load,
    policy,
    predict,
    summary,
    vector,
)
from sheets import digest
from storage import root

seed = 413


def generate(start, n):
    rng = random.Random(seed + start)
    products = []
    xs = []
    for i in range(start, start + n):
        brand = ["Aster", "Kite", "Elio", "Vertex", "Nero"][i % 5]
        kind = ["Phone", "Buds", "SSD"][i % 3]
        for j in range(4):
            variant = [["128 GB", "256 GB"], ["USB-C", "Lightning"], ["1 TB", "2 TB"]][
                i % 3
            ][j // 2]
            color = ["Black", "White"][j % 2]
            model = f"Z{i + 100}"
            pid = f"{model}-{j}"
            mpn = brand[:2] + pid
            y = dict(
                id=pid,
                title=f"{brand} {kind} {model} {variant} {color}",
                brand=brand,
                mpn=mpn,
            )
            products.append(y)
            for vendor in range(3):
                missing = rng.random() < 0.1
                unknown = rng.random() < 0.09
                words = [brand, kind, model, variant, color]
                if unknown:
                    words[2] = "Q" + str(i + 5000)
                if missing:
                    words.pop()
                if rng.random() < 0.12:
                    words[1] = kind[:-1]
                if vendor == 1:
                    words = [
                        w.replace("GB", "ГБ")
                        .replace("TB", "ТБ")
                        .replace("Black", "черный")
                        .replace("White", "белый")
                        for w in words
                    ]
                if vendor == 2:
                    words[3] = variant.replace(" ", "")
                rng.shuffle(words)
                x = dict(
                    title=" ".join(words),
                    brand=brand,
                    vendor=str(vendor),
                    truth=None if unknown else pid,
                )
                if not unknown and rng.random() < 0.32:
                    x["mpn"] = mpn
                xs.append(x)
    return products, xs


def variants(start, n):
    """Eight near-identical SKUs per family, with independent supplier titles."""
    rng = random.Random(seed + start)
    products, offers = [], []
    for i in range(start, start + n):
        brand = ["Lunaro", "Nivix", "Mirado", "Kentro", "Soren"][i % 5]
        kind = i % 3
        model = f"R{i}"
        category = ["Phone", "Buds", "SSD"][kind]
        for j in range(8):
            pid = f"{model}-{j}"
            mpn = f"{brand[:3]}-{pid}"
            color = ["Black", "White"][j % 2]
            capacity = [128, 256][j // 2 % 2]
            ram = [8, 12][j // 4]
            edition = ["Pro", "Lite"][j // 4]
            port = ["USB-C", "Lightning"][j // 2 % 2]
            pack = 1 + j // 4 if kind == 2 else 1
            attrs = [
                f"{ram} GB {capacity} GB",
                f"{edition} {port}",
                f"{capacity * 4} GB",
            ][kind]
            products.append(
                dict(
                    id=pid,
                    brand=brand,
                    mpn=mpn,
                    pack=pack,
                    title=f"{brand} {category} {model} {attrs} {color}",
                )
            )
            for vendor in range(3):
                name = category
                shade = color
                spec = attrs
                if vendor == 1:
                    name = ["Смартфон", "Наушники", "Накопитель"][kind]
                    shade = ["чёрный", "белый"][j % 2]
                    spec = [
                        f"{ram}/{capacity} ГБ",
                        attrs.replace("USB-C", "Type C"),
                        f"{capacity * 4}ГБ",
                    ][kind]
                elif vendor == 2:
                    spec = attrs.replace(" GB", "GB")
                    name = rng.choice([category, category.upper(), category + " OEM"])
                unknown = rng.random() < 0.08
                tokens = [brand, name, f"U{i}" if unknown else model, spec, shade]
                rng.shuffle(tokens)
                offer = dict(
                    brand=brand,
                    title=" ".join(tokens),
                    pack=pack,
                    vendor=str(vendor),
                    truth=None if unknown else pid,
                )
                if not unknown and rng.random() < 0.15:
                    offer["mpn"] = mpn.lower().replace("-", "")
                offers.append(offer)
    return products, offers


def div(a, b):
    return a / b if b else None


def classification(y, s, t):
    a, b, c, d = map(int, confusion_matrix(y, np.array(s) >= t, labels=[0, 1]).ravel())
    p, r, _ = precision_recall_curve(y, s)
    step = max(1, len(p) // 100)
    return dict(
        precision=div(d, b + d),
        recall=div(d, c + d),
        f1=div(2 * d, 2 * d + b + c),
        matrix=[[a, b], [c, d]],
        threshold=t,
        curve=list(zip(p[::step].tolist(), r[::step].tolist())),
    )


def optimal(y, s):
    p, r, t = precision_recall_curve(y, s)
    return float(t[np.argmax((2 * p * r / (p + r + 1e-10))[:-1])])


def metrics(rows, t, g):
    auto = [r for r in rows if policy(r, t, g)[0] == AUTO]
    good = sum(r["id"] == r["truth"] for r in auto)
    return dict(
        total=len(rows),
        auto=len(auto),
        correct=good,
        precision=div(good, len(auto)),
        coverage=div(len(auto), len(rows)),
        review=sum(policy(r, t, g)[0] == REVIEW for r in rows),
        reviewShare=div(sum(policy(r, t, g)[0] == REVIEW for r in rows), len(rows)),
        absent=sum(not r["truth"] for r in rows),
        withoutLink=sum(bool(r["truth"]) and policy(r, t, g)[0] != AUTO for r in rows),
        ml=sum(not r["exact"] for r in auto),
        falseLinks=sum(not r["truth"] for r in auto),
        lost=sum(bool(r["truth"]) for r in rows) - good,
        rules=sum(r["exact"] for r in auto),
    )


def pairs(data):
    products, xs = data
    groups = list(Index(products).search(xs))
    for x, g in zip(xs, groups):
        for c in g:
            c["y"] = int(c["id"] == x["truth"])
    return xs, groups, [c for g in groups for c in g]


def evaluate(data, model):
    xs, groups, flat = data
    recall = {
        k: div(
            sum(any(c["y"] for c in g[:k]) for g in groups),
            sum(bool(x["truth"]) for x in xs),
        )
        for k in [1, 5, K]
    }
    predict(model, groups)
    rows = [
        dict(summary(x, g), truth=x["truth"], title=x["title"], hasID=bool(x.get("mpn")))
        for x, g in zip(xs, groups)
    ]
    return (
        rows,
        recall,
        [c["y"] for c in flat],
        {
            "TF-IDF": [c["f"][0] for c in flat],
            "RapidFuzz": [c["f"][1] for c in flat],
            "CatBoost": [c["score"] for c in flat],
        },
    )


def fit(X, y):
    return CatBoostClassifier(
        iterations=100,
        depth=6,
        random_seed=seed,
        thread_count=4,
        verbose=False,
        allow_writing_files=False,
    ).fit(np.asarray(X), y)


def train(key="base", d=None, progress=print, n=90):
    if not 1 <= n <= 1000:
        raise ValueError("Training families must not overlap validation")
    start = time.time()
    splits = [[0, n], [1000, 30], [2000, 40]]
    progress("Поиск обучающих пар")
    data = generate(0, n)
    _, _, flat = pairs(data)
    variant_split = [6000, n]
    additional = variants(*variant_split)
    _, _, candidates = pairs(additional)
    flat.extend(candidates)
    extra = feedback(d) if d else []
    if extra:
        idx = Index(d["products"].values())
    for decision in extra:
        x = d["offers"][decision["key"]]
        y = d["products"][decision["id"]]
        f = next(
            (c["f"] for c in next(idx.search([x])) if c["id"] == y["id"]),
            vector(x, y, 0),
        )
        flat.append(dict(f=f, y=decision["label"]))
    progress("CatBoost · " + str(len(flat)) + " пар")
    model = fit([c["f"] for c in flat], [c["y"] for c in flat])
    model.save_model(str(root / (key + ".cbm")))
    sample = np.array([c["f"] for c in flat[:100]])
    assert np.allclose(load(key).predict_proba(sample), model.predict_proba(sample))
    progress("Валидация")
    val, _, vy, vs = evaluate(pairs(generate(*splits[1])), model)

    def objective(t, g):
        m = metrics(val, t, g)
        return (
            (m["precision"] or 0) >= 0.99,
            m["correct"] - 100 * (m["auto"] - m["correct"]),
            t,
            g,
        )

    _, _, t, g = max(
        objective(a, b) for a in [0.7, 0.85, 0.93, 0.97, 0.99] for b in [0.05, 0.1, 0.2]
    )
    thresholds = {k: optimal(vy, s) for k, s in vs.items()}
    test, recall, y, ss = evaluate(pairs(generate(*splits[2])), model)
    control_data = generate(4000, 35)
    control, *_ = evaluate(pairs(control_data), model)
    result = dict(
        control=metrics(control, t, g),
        controlHash=digest(control_data),
        controlPredictions=control,
        version=key,
        time=now(),
        source="Синтетика RU / EN" if not extra else "Синтетика RU / EN + ручные метки",
        config=dict(
            normalization=3,
            ngram=[2, 4],
            analyzer="char_wb",
            k=K,
            features=features,
            parameters=model.get_params(),
        ),
        seed=seed,
        splits=splits,
        variantSplit=variant_split,
        variantPairs=len(candidates),
        hash=digest([data, additional, extra]),
        feedback=len(extra),
        pairs=len(flat),
        threshold=t,
        gap=g,
        trainingHash=digest(flat),
        importance=dict(zip(features, model.feature_importances_.tolist())),
        validation=metrics(val, t, g),
        test=metrics(test, t, g),
        noID=metrics([r for r in test if not r["hasID"]], t, g),
        recall=recall,
        methods={k: classification(y, s, thresholds[k]) for k, s in ss.items()},
        errors=[
            r
            for r in test
            if (r["id"] if policy(r, t, g)[0] == AUTO else None) != r["truth"]
        ][:10],
        seconds=time.time() - start,
        versions={
            k: importlib.metadata.version(k)
            for k in ["catboost", "scikit-learn", "numpy", "rapidfuzz"]
        },
        predictions=val,
    )
    target = root / (key + ".json")
    temp = target.with_suffix(".json.tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf8")
    temp.replace(target)
    print(result["test"], recall)


def variant_check(key):
    """Fixed unseen families. Reuse thresholds selected on validation only."""
    from matching import report

    cfg = report(key)
    sample = variants(7000, 30)
    rows, recall, y, scores = evaluate(pairs(sample), load(key))
    result = classification(
        y, scores["CatBoost"], cfg["methods"]["CatBoost"]["threshold"]
    )
    result.pop("curve")
    return dict(
        sampleHash=digest(sample),
        trainingHash=cfg.get("trainingHash"),
        pairs=len(y),
        classifier=result,
        recall=recall,
        matching=metrics(rows, cfg["threshold"], cfg["gap"]),
    )


def bench(n):
    import psutil

    p, x = generate(5000, n // 4 + 1)
    p = p[:n]
    x = x[::3][:n]
    model = load("base")
    a = time.perf_counter()
    idx = Index(p)
    b = time.perf_counter()
    score = 0
    for i in range(0, n, 256):
        groups = list(idx.search(x[i : i + 256]))
        c = time.perf_counter()
        predict(model, groups)
        score += time.perf_counter() - c
    end = time.perf_counter()
    print(
        dict(
            n=n,
            k=K,
            index=b - a,
            search=end - b - score,
            score=score,
            throughput=n / (end - b),
            memory=psutil.Process().memory_info(),
            cpu=platform.processor(),
        )
    )


if __name__ == "__main__":
    if "bench" in sys.argv:
        bench(int(sys.argv[-1]))
    elif "variants" in sys.argv:
        print(json.dumps(variant_check("base"), indent=2))
    elif "eval" in sys.argv:
        from matching import report

        cfg = report("base")
        rows, r, *_ = evaluate(pairs(generate(*cfg["splits"][-1])), load("base"))
        print(metrics(rows, cfg["threshold"], cfg["gap"]), r)
    else:
        train()
