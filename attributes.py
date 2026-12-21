import re
import unicodedata
from functools import lru_cache

from rapidfuzz.fuzz import ratio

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
    region="Регион",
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
    "плюс": "plus",
    "мид": "mid",
    "ультра": "ultra",
    "европа": "eu",
    "eur": "eu",
    "europe": "eu",
    "европейская": "eu",
    "глобальная": "global",
    "глобал": "global",
    "международная": "global",
    "китай": "cn",
    "china": "cn",
    "китайская": "cn",
    "chn": "cn",
    "сша": "us",
    "usa": "us",
    "россия": "ru",
    "рст": "ru",
    "российская": "ru",
    "макс": "max",
    "про": "pro",
}


def norm(x):
    t = unicodedata.normalize("NFKC", str(x)).casefold().replace("ё", "е")
    t = re.sub("usb[ -]?c|type[ -]?c", "usbc", t)
    # Keep model suffixes. A plus between capacities is a separator.
    t = re.sub(r"\b([a-z]+\d+|iphone\s+\d+)\s*\+", r"\1 plus ", t)
    t = re.sub(r"\b(\d+)\s*\+(?!\s*\d)", r"\1 plus ", t)
    t = re.sub(r"\b([a-z]*\d+)(fe|se|pro|max|mid|plus|ultra|lite|mini)\b", r"\1 \2", t)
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
        edition=find("pro max|pro plus|pro|plus|ultra|lite|max|mini|fe|se|mid"),
        region=find("global|eu|us|ru|cn|jp|hk|kr|uk|uae|india|japan|korea"),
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
    return {
        k: -1
        if k in {"edition", "region"} and v != b[k]
        else 0
        if not v or not b[k]
        else 1
        if v == b[k]
        else -1
        for k, v in a.items()
    }


def conflicts(x, y):
    return [names[k] for k, v in compare(attributes(x), attributes(y)).items() if v < 0]


def identifiers(a):
    if a["gtin"]:
        yield a["gtin"]
    if a["brand"] and a["mpn"]:
        yield a["brand"], a["mpn"]


# Keep the deployed CatBoost feature order. Region is a policy-only guard.
model_fields = tuple(k for k in names if k != "region")
features = ["cosine", "fuzzy", "jaccard", "length"] + list(model_fields)


def vector(x, y, cos):
    t, a, u = extract(x)
    s, b, v = extract(y)
    compared = compare(a, b)
    return [
        float(cos),
        ratio(t, s) / 100,
        len(u & v) / max(1, len(u | v)),
        min(len(t), len(s)) / max(1, len(t), len(s)),
        *(compared[k] for k in model_fields),
    ]
