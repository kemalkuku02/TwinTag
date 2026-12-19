import json
import re
import unicodedata
from collections import defaultdict
from functools import lru_cache

import numpy as np
from catboost import CatBoostClassifier
from rapidfuzz.fuzz import ratio
from sklearn.feature_extraction.text import TfidfVectorizer

from domain import AUTO, NONE, REVIEW, active, now, uid
from sheets import check, digest
from storage import root

K = 20
names = dict(
    brand="Бренд",
    mpn="MPN",
    gtin="GTIN",
    model="Модель",
    generation="Поколение",
    edition="Версия",
    ram="ОЗУ",
    memory="Память",
    color="Цвет",
    port="Разъём",
    pack="Упаковка",
    kind="Категория",
)
aliases = {
    "белый": "white",
    "белые": "white",
    "черный": "black",
    "черные": "black",
    "графит": "graphite",
    "синий": "blue",
    "синие": "blue",
    "красный": "red",
    "серый": "gray",
    "grey": "gray",
    "самсунг": "samsung",
    "эпл": "apple",
    "сяоми": "xiaomi",
    "айфон": "iphone",
    "накопитель": "ssd",
    "наушники": "buds",
    "смартфон": "phone",
    "ligthning": "lightning",
    "лайтнинг": "lightning",
    "гб": "gb",
    "тб": "tb",
    "телефон": "phone",
    "смартфоны": "phone",
    "хдд": "hdd",
    "ссд": "ssd",
    "айрподс": "airpods",
    "самсун": "samsung",
    "фиолетовый": "purple",
    "зеленый": "green",
    "розовый": "pink",
    "серебристый": "silver",
    "золотой": "gold",
    "чёрные": "black",
    "макс": "max",
    "про": "pro",
}


def norm(x):
    t = unicodedata.normalize("NFKC", str(x)).casefold().replace("ё", "е")
    t = re.sub("usb[ -]?c|type[ -]?c", "usbc", t)
    t = " ".join(aliases.get(k, k) for k in re.findall(r"[a-zа-я0-9]+", t))
    return re.sub(r"(\d) *(гб|gb|тб|tb)\b", lambda m: m[1] + aliases.get(m[2], m[2]), t)


def gtin(s):
    return (
        s
        if len(s) in (8, 12, 13, 14)
        and s.isdecimal()
        and len(set(s)) > 1
        and sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(s[::-1])) % 10
        == 0
        else ""
    )


def extract(x):
    return parse(
        *(
            str(x.get(k) or "")
            for k in ["title", "brand", "mpn", "gtin", "spec", "category", "pack"]
        )
    )


@lru_cache(80000)
def parse(title, brand, mpn, ean, spec, category, pack):
    t = norm(" ".join([title, spec, category]))

    def find(expr):
        m = re.search(r"\b(" + expr + r")\b", t)
        return m[1] if m else ""

    cap = re.findall(r"\b\d+(?:gb|tb)\b", t)
    ram = re.search(r"\b(\d{1,2})/(\d{2,4})", title)
    if ram:
        t = re.sub(
            r"\b" + ram[1] + r" " + ram[2] + r"(?:gb)?\b",
            ram[1] + "gb " + ram[2] + "gb",
            t,
        )
    kind = (
        "phone"
        if find("phone|iphone|galaxy|pixel") and not find("buds|airpods|headphones")
        else "buds"
        if find("buds|airpods|headphones")
        else "ssd"
        if find("ssd|hdd")
        else ""
    )
    a = dict(
        brand=norm(brand),
        mpn=norm(mpn).replace(" ", ""),
        gtin=gtin(ean),
        model=find("[a-z]+[0-9]+[a-z0-9]*"),
        generation=find(r"\d+(?! шт)"),
        edition=find("pro max|pro|plus|ultra|lite|max|mini"),
        ram=ram[1] + "gb" if ram else cap[0] if len(cap) > 1 else "",
        memory=ram[2] + "gb" if ram else cap[-1] if cap else "",
        color=find("black|white|blue|red|graphite|gray|gold|silver|green|pink|purple"),
        port=find("usbc|lightning"),
        pack=find(r"\d+(?= шт)") or pack,
        kind=kind,
    )
    return t, a, set(t.split())


def attributes(x):
    return extract(x)[1]


def compare(a, b):
    return {k: 0 if not v or not b[k] else 1 if v == b[k] else -1 for k, v in a.items()}


def conflicts(x, y):
    return [names[k] for k, v in compare(attributes(x), attributes(y)).items() if v < 0]


def identifiers(a):
    if a["gtin"]:
        yield a["gtin"]
    if a["brand"] and a["mpn"]:
        yield a["brand"], a["mpn"]


features = ["cosine", "fuzzy", "jaccard", "length"] + list(names)


def vector(x, y, cos):
    t, a, u = extract(x)
    s, b, v = extract(y)
    return [
        float(cos),
        ratio(t, s) / 100,
        len(u & v) / max(1, len(u | v)),
        min(len(t), len(s)) / max(1, len(t), len(s)),
        *compare(a, b).values(),
    ]


class Index:
    def __init__(self, products):
        self.items = list(products)
        self.ids = defaultdict(list)
        self.attrs = [attributes(y) for y in self.items]
        for i, y in enumerate(self.items):
            for k in identifiers(attributes(y)):
                self.ids[k].append(i)
        if self.items:
            self.vec = TfidfVectorizer(
                analyzer="char_wb", ngram_range=(2, 4), dtype=np.float32
            )
            self.m = self.vec.fit_transform(
                [extract(y)[0] or "?" for y in self.items]
            ).T.tocsr()

    def search(self, xs):
        if not self.items:
            for _ in xs:
                yield []
            return
        for start in range(0, len(xs), 128):
            chunk = xs[start : start + 128]
            matrix = (
                self.vec.transform([extract(x)[0] for x in chunk]) @ self.m
            ).toarray()
            for x, row in zip(chunk, matrix):
                exact = {
                    i
                    for k in identifiers(attributes(x))
                    for i in self.ids.get(k, [])
                    if len(self.ids[k]) == 1
                }
                top = np.argpartition(-row, min(K, len(row)) - 1)[:K]
                order = sorted(
                    exact | {int(i) for i in top if row[i] > 0},
                    key=lambda i: (i not in exact, -row[i], i),
                )
                yield [
                    dict(
                        id=self.items[i]["id"],
                        variants=[self.attrs[i][k] for k in VARIANTS],
                        exact=i in exact,
                        f=vector(x, self.items[i], row[i]),
                    )
                    for i in order[:K]
                ]


def predict(model, groups):
    flat = [c for g in groups for c in g]
    if flat:
        for c, v in zip(
            flat,
            model.predict_proba(np.asarray([c["f"] for c in flat]), thread_count=4)[:, 1],
        ):
            c["score"] = float(v)


VARIANTS = ("color", "edition", "memory", "ram", "port", "pack", "generation", "model")


def summary(x, g):
    a = attributes(x)
    for c in g:
        c["conflict"] = [names[k] for k, v in zip(names, c["f"][4:]) if v < 0]
    g.sort(
        key=lambda c: (c["exact"], not c["conflict"], c["score"], c["f"][0]),
        reverse=True,
    )
    valid = [
        c
        for c in g
        if not c["conflict"] and (c["f"][0] > 0.24 or c["f"][1] > 0.62 or c["exact"])
    ]
    top = next((c for c in g if c["exact"]), valid[0] if valid else (g[0] if g else {}))
    if top and top is not g[0]:
        g.insert(0, g.pop(g.index(top)))
    exact = [c for c in g if c["exact"]]
    conflict = bool(exact and (len(exact) > 1 or top["conflict"]))
    missing = [
        names[k]
        for k in {
            "phone": ["color", "memory"],
            "buds": ["color", "port"],
            "ssd": ["memory"],
        }.get(a["kind"], ["kind"])
        if not a[k]
    ]
    family = [c for c in valid if c["f"][0] >= top["f"][0] - 0.2 or c["f"][7] == 1]
    for j, k in enumerate(VARIANTS):
        values = {c["variants"][j] for c in family if "variants" in c}
        if not a[k] and len(values) > 1 and names[k] not in missing:
            missing.append(names[k])
    for c in g:
        c.pop("variants", None)
    return dict(
        id=top.get("id"),
        score=top.get("score", 0),
        gap=top.get("score", 0) - (valid[1]["score"] if len(valid) > 1 else 0),
        exact=bool(exact),
        rule="GTIN" if a["gtin"] and top.get("f", [0] * 7)[6] == 1 else "MPN и бренд",
        conflict=conflict,
        possible=bool(valid),
        missing=missing,
        blocked=bool(x.get("blocked")),
        reason=x.get("reason") if x.get("blocked") else "",
        strong=bool(top and top["f"][4] == 1 and (top["f"][7] == 1 or top["f"][8] == 1)),
    )


def policy(r, t, gap):
    if r["blocked"]:
        return REVIEW, r["reason"]
    if r["conflict"]:
        return REVIEW, "Идентификатор противоречит характеристикам"
    if r["exact"]:
        return AUTO, "Уникальный " + r.get("rule", "идентификатор")
    if not r["possible"]:
        return NONE, "Нет подходящих вариантов"
    if r["missing"]:
        return REVIEW, "Не указано · " + ", ".join(r["missing"])
    if not r["strong"]:
        return REVIEW, "Уточните бренд и модель"
    if r["gap"] < gap:
        return REVIEW, "Близкие варианты"
    if r["score"] < t:
        return REVIEW, "Балл ниже порога"
    return AUTO, "Согласованы признаки и отрыв"


def report(key):
    return json.loads((root / (key + ".json")).read_text(encoding="utf8"))


def load(key):
    return CatBoostClassifier().load_model(str(root / (key + ".cbm")))


cache = {}


def match(d, p, progress, space=None):
    products = d["products"]
    s = p.get("settings", d["settings"])
    key = s["model"]
    cfg = report(key)
    revision = int(p.get("revision", d["revision"]))
    historical = revision != d["revision"]
    if historical:
        products = d.get("archives", {}).get(str(revision))
    if isinstance(products, str):
        from storage import archived

        products = archived(space, products)
    check(products, "Пустой каталог или версия недоступна")
    sig = digest([2, list(products.values())])
    progress("Индекс · " + str(len(products)))
    if sig not in cache:
        cache.clear()
        cache[sig] = Index(products.values())
    idx = cache[sig]
    model = load(key)
    xs = [x for x in active(d) if not p.get("vendors") or x["vendor"] in p["vendors"]]
    t = s.get("threshold", cfg["threshold"])
    gap = s.get("gap", cfg["gap"])
    run = dict(
        id=uid(),
        time=now(),
        model=key,
        index=sig,
        revision=revision,
        historical=historical,
        rules=2,
        threshold=t,
        gap=gap,
        rows={},
    )
    for i in range(0, len(xs), 128):
        chunk = xs[i : i + 128]
        groups = list(idx.search(chunk))
        predict(model, groups)
        for x, g in zip(chunk, groups):
            excluded_exact = any(
                c["exact"] and c["id"] in (x.get("rejected") or []) for c in g
            )
            g = [c for c in g if c["id"] not in (x.get("rejected") or [])]
            r = summary(x, g)
            if excluded_exact:
                r.update(blocked=True, reason="Отклонена пара по идентификатору")
            status, reason = policy(r, t, gap)
            result = dict(
                initial=status,
                candidates=g,
                summary=r,
                score=r["score"] if g else None,
                run=run["id"],
                model=key,
            )
            if not historical:
                if x.get("fixed"):
                    saved_score = next(
                        (c["score"] for c in g if c["id"] == x.get("link")), None
                    )
                    x.update(result, version=x["version"] + 1)
                    x["score"] = saved_score
                else:
                    x.update(result, version=x["version"] + 1)
            if not historical and not x.get("fixed"):
                x.update(
                    status=status,
                    reason=reason,
                    source="Правило" if r["exact"] or status != AUTO else "CatBoost",
                    link=r["id"] if status == AUTO else None,
                )
            run["rows"][x["key"]] = dict(
                result,
                key=x["key"],
                status=status,
                reason=reason,
                title=x["title"],
                vendor=x["vendor"],
                sku=x.get("sku"),
                price=x["price"],
                currency=x["currency"],
                link=r["id"] if status == AUTO else None,
                source="Правило" if r["exact"] or status != AUTO else "CatBoost",
                qty=x.get("qty"),
                date=x.get("date"),
                pack=x.get("pack"),
                unit=x.get("unit"),
                mpn=x.get("mpn"),
                candidate=products.get(r["id"], {}).get("title"),
            )
        progress(f"Оценено {min(i + 128, len(xs))} / {len(xs)}")
    d["runs"].append(run)
    if historical:
        return
    for y, g in zip(products.values(), idx.search(list(products.values()))):
        for c in g:
            if (
                c["id"] != y["id"]
                and c["f"][0] > 0.78
                and not conflicts(y, products[c["id"]])
            ):
                a, b = sorted([y["id"], c["id"]])
                k = digest([a, b])
                d["duplicates"].setdefault(k, dict(key=k, a=a, b=b, score=c["f"][0]))
