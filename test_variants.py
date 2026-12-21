from pathlib import Path

import pytest
from catboost import CatBoostClassifier

from matching import Index, attributes, conflicts, norm, policy, predict, summary


def phone(suffix="", **fields):
    return dict(
        title=f"Samsung Galaxy S23{suffix} 256 GB Black", brand="Samsung", **fields
    )


def test_galaxy_catalog():
    other = [
        dict(id=str(i), brand="Brand", title=f"Phone X{i} Red 256GB") for i in range(160)
    ]
    index = Index([phone(id="base"), *other])
    offers = [phone(), phone("+"), phone(" FE"), phone(" FE", mpn="same")]
    groups = list(index.search(offers))
    predict(
        CatBoostClassifier().load_model(str(Path("models/ru-en-v2/base.cbm"))), groups
    )
    decisions = [policy(summary(x, g), 0.99, 0.2)[0] for x, g in zip(offers, groups)]
    assert decisions == ["Автоматически", "Проверка", "Проверка", "Проверка"]


@pytest.mark.parametrize(
    "suffix",
    [
        "+",
        " Plus",
        " Плюс",
        " FE",
        "FE",
        " SE",
        " Pro",
        " Max",
        " Mid",
        " Pro Max",
        " Ultra",
        " EU",
        " US",
        " Global",
        " CN",
    ],
)
def test_one_sided_variant_even_with_same_mpn(suffix):
    a, b = phone(suffix, mpn="sku"), phone(mpn="sku")
    assert conflicts(a, b) and conflicts(b, a)
    for x, y in [(a, b), (b, a)]:
        g = next(Index([dict(y, id="1")]).search([x]))
        g[0]["score"] = 1
        assert policy(summary(x, g), 0, 0)[0] == "Проверка"


def test_equivalent_and_distinct_markers():
    assert norm("S23+") == norm("S23 Plus") == norm("S23＋")
    assert attributes(phone("FE"))["model"] == "s23"
    assert not conflicts(phone(" +"), phone(" Plus"))
    assert not conflicts(phone(" EU"), phone(" Европа"))
    assert conflicts(phone(" EU"), phone(" CN"))
    assert not attributes(dict(title="Phone X2 8+128 GB"))["edition"]
    assert not attributes(dict(title="Phone X2 8 GB + 128 GB"))["edition"]
    x = phone("+")
    g = next(Index([phone(id="base"), phone(" Plus", id="plus")]).search([x]))
    for c in g:
        c["score"] = 1
    r = summary(x, g)
    assert r["id"] == "plus" and policy(r, 0.99, 0.2)[0] == "Автоматически"


def test_model():
    from experiment import generate, metrics
    from matching import Index, attributes, conflicts, gtin, norm, policy, summary
    from wdc import pair

    assert norm("USB-C 256 Гб") == norm("type c 256GB")
    assert attributes(dict(title="Phone 8/128 GB"))["ram"] == "8gb"
    assert gtin("4006381333931") and not gtin("4006381333932")
    assert conflicts(dict(title="X1 Pro Max"), dict(title="X1 Pro"))
    assert not conflicts(dict(title="X1"), dict(title="X1 Black"))
    assert list(Index([]).search([{}])) == [[]]
    r = dict(summary({}, []), truth=None)
    assert metrics([r], 0.5, 0.1)["precision"] is None
    r.update(possible=True, strong=True, score=0.9, gap=0.3, missing=[])
    assert (
        policy(r, 0.95, 0.1)[0] == "Проверка"
        and policy(r, 0.8, 0.1)[0] == "Автоматически"
    )
    r.update(conflict=True, exact=True)
    assert policy(r, 0, 0)[0] == "Проверка"
    groups = [
        {a["id"].split("-")[0] for a in generate(i, n)[0]}
        for i, n in [(0, 90), (1000, 30), (2000, 40)]
    ]
    groups.append({a["id"].split("-")[0] for a in generate(4000, 35)[0]})
    assert len(set.union(*groups)) == 195
    sample = dict(
        brand_left="A", brand_right="B", title_left="X1", title_right="X2", label=0
    )
    assert pair(sample) == pair(
        dict(sample, id_left=123, cluster_id_right=4, is_hard_negative=True)
    )


def test_variant_families():
    from experiment import variants
    from matching import Index, attributes, conflicts, policy, summary, vector

    products, offers = variants(6000, 6)
    assert (products, offers) == variants(6000, 6)
    assert len(products) == 48 and len(offers) == 144
    catalog = {x["id"]: x for x in products}
    heldout, _ = variants(7000, 30)
    assert {attributes(x)["model"] for x in heldout}.isdisjoint(
        attributes(x)["model"] for x in variants(6000, 90)[0]
    )
    for x in offers:
        if x["truth"]:
            y = catalog[x["truth"]]
            assert not conflicts(x, y)
            assert vector(x, y, 0.7) == vector(dict(x, truth=None), y, 0.7)
        else:
            assert all(conflicts(x, y) for y in products)
    index = Index(products)
    for i, field in enumerate(["ОЗУ", "Версия", "Упаковка"]):
        target = products[8 * i]
        # A supplier copied another variant's MPN. Even a high score must not
        # override this conflict or silently link the runner-up.
        offer = dict(products[8 * i + 4], mpn=target["mpn"])
        assert conflicts(offer, target) == [field]
        group = next(index.search([offer]))
        for candidate in group:
            candidate["score"] = 1.0
        assert policy(summary(offer, group), 0, 0)[0] == "Проверка"
