import io
import json
import os
import tempfile
from pathlib import Path

os.environ["STATE"] = tempfile.mkdtemp()
if "TEST_DATABASE_URL" in os.environ:
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else:
    os.environ.pop("DATABASE_URL", None)
import openpyxl
import pytest
from fastapi.testclient import TestClient

from api import app
from storage import init, read, root
from worker import step

client = TestClient(app)
url = "/api/v1/mine/"


def post(path, **p):
    r = client.post(url + path, json=p)
    assert r.status_code == 200, r.text
    if path in ["import", "match", "train"]:
        assert step()
        assert state()["jobs"][0]["status"] == "Готово", state()["jobs"]
    return r.json()


def state():
    return client.get(url + "state").json()


def upload(file, vendor="", day=1, change=None, variant=False):
    data = Path("examples/acceptance/" + file).read_bytes()
    if change:
        data = data.decode().replace(*change).encode()
    if variant:
        data = "\n".join(
            ";".join(reversed(line.split(";")))
            for line in data.decode().replace("P-", "Q-").splitlines()
        ).encode()
    params = dict(
        role="price" if vendor else "catalog",
        vendor=vendor,
        date=(
            __import__("datetime").date.today()
            - __import__("datetime").timedelta(days=3 - day)
        ).isoformat(),
    )
    r = client.post(
        url + "preview",
        files={"file": (file, data)},
        data={"params": json.dumps(params)},
    )
    assert r.status_code == 200, r.text
    post("import", token=r.json()["token"])


def row(sku):
    return next(x for x in state()["offers"] if x["sku"] == sku)


def choose(sku, action, id=None):
    x = row(sku)
    p = dict(
        key=x["key"],
        action=action,
        id=id,
        version=x["version"],
        request=sku + str(x["version"]),
    )
    post("decide", **p)
    post("decide", **p)


def test_import():
    reset()
    upload("catalog.csv")
    upload("sever.xlsx", "Север")
    choose("0002", "yes", "P-03")
    assert row("0002")["link"] == "P-03"
    b = openpyxl.load_workbook(io.BytesIO(client.get(url + "export").content))
    assert len(b.sheetnames) == 6 and b["Предложения"].max_row == 6
    assert not read("demo")[0]["offers"]


@pytest.mark.parametrize("variant", [False, True])
def test_control(variant):
    from domain import empty
    from experiment import train
    from storage import save

    init()
    if not (root / "base.json").exists():
        train(n=20)
    save("mine", empty(), read("mine")[1])
    a, b, p = ("Урал", "Волна", "Q-") if variant else ("Север", "Вектор", "P-")
    upload("catalog.csv", variant=variant)
    upload("sever.csv", a, variant=variant)
    upload("vektor.csv", b, variant=variant)
    post("match")
    d = state()
    assert len(d["errors"]) == 1 and len(d["offers"]) == 8
    assert all(row(k)["link"] == p + "01" for k in ["0001", "B01", "B02"])
    assert d["products"][0]["best"] == 5120000
    assert row("B03")["link"] == p + "04"
    assert row("0002")["status"] == row("0003")["status"] == "Проверка"
    assert {p + "01", p + "03"} <= {c["id"] for c in row("0002")["candidates"]}
    assert p + "06" in [c["id"] for c in row("0006")["candidates"][:3]]
    assert row("0004")["status"] == "Без пары"
    choose("0002", "yes", p + "03")
    choose("0002", "undo")
    assert not row("0002")["link"]
    choose("0002", "yes", p + "03")
    choose("0004", "create")
    assert len(state()["products"]) == 7
    upload("vektor.csv", b, variant=variant)
    assert len(row("B01")["history"]) == 1
    upload("vektor.csv", b, 2, ("51200", "54000"), variant)
    assert row("B01")["delta"] == 280000 and state()["products"][0]["best"] == 5290000
    upload("sever.csv", a, 2, ("53500", "54200"), variant)
    assert row("0002")["link"] == p + "03"
    upload("sever.csv", a, 3, ("256 GB;", "128 GB Graphite;"), variant)
    post("match")
    assert not row("0002")["link"] and row("0002")["blocked"]
    assert (
        len(
            openpyxl.load_workbook(
                io.BytesIO(client.get(url + "export").content)
            ).sheetnames
        )
        == 6
    )


def test_sheet_guards():
    import xlwt

    from sheets import export, money, preview

    assert money("52 900,05 ₽") == 5290005
    for sep in (";", ",", "\t"):
        data = (
            sep.join(["Название", "Цена", "Код поставщика"])
            + "\n"
            + sep.join(["Телефон", "12", "007"])
        )
        for enc in ["cp1251", "utf-8-sig"]:
            assert (
                preview(data.encode(enc), "csv", {"role": "price"}, {})["rows"][0]["sku"]
                == "007"
            )
    f = io.BytesIO()
    book = xlwt.Workbook()
    sheet = book.add_sheet("Цены")
    for i, r in enumerate([["Название", "Цена"], ["Диск", 128]]):
        for j, val in enumerate(r):
            sheet.write(i, j, val)
    book.save(f)
    assert (
        preview(f.getvalue(), "xls", {"role": "price"}, {})["rows"][0]["price"] == 12800
    )
    rows = [dict(title="=1+2", price=100)]
    x = load(export({"Тест": rows}))
    assert x["A2"].data_type == "s" and x["B2"].data_type == "n"
    assert "'=1+2" in export({"Тест": rows}, "Тест").decode("utf-8-sig")


def load(data):
    return openpyxl.load_workbook(io.BytesIO(data)).active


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


def reset():
    from domain import empty
    from storage import save

    init()
    save("mine", empty(), read("mine")[1])


def test_failure_and_version():
    from storage import claim, db, enqueue, finish, jobs, save

    reset()
    upload("catalog.csv")
    upload("sever.csv", "Север")
    d, v = read("mine")
    save("mine", d, v)
    with pytest.raises(ValueError):
        save("mine", d, v)
    key = enqueue("mine", "import", dict(token="invalid"))
    j = claim()
    with db.begin() as c:
        c.execute(jobs.update().where(jobs.c.id == key).values(stamp=0))
    assert step()
    assert state()["jobs"][0]["status"] == "Ошибка" and read("mine")[0] == d
    with pytest.raises(ValueError), db.begin() as c:
        finish(c, j, "Готово")
    x = row("0002")
    choose("0002", "yes", "P-03")
    assert (
        client.post(
            url + "decide", json=dict(key=x["key"], action="none", version=x["version"])
        ).status_code
        == 409
    )
    assert client.post("/api/v1/mine/demo", json={}).status_code == 400


def test_feedback():
    from domain import feedback
    from experiment import train

    reset()
    if not (root / "base.json").exists():
        train(n=20)
    upload("catalog.csv")
    upload("sever.csv", "Север")
    post("match")
    choose("0002", "no", "P-01")
    choose("0002", "yes", "P-03")
    assert len(feedback(read("mine")[0])) == 2
    choose("0002", "undo")
    assert [a["label"] for a in feedback(read("mine")[0])] == [0]
    choose("0002", "yes", "P-03")
    post("train")
    d = state()
    m = d["models"][-1]
    assert m != "base" and d["settings"]["model"] == "base"
    assert client.get(url + "lab?model=" + m).json()["feedback"] == 2
    for key in [m, "base"]:
        post("settings", **dict(d["settings"], model=key))
        assert state()["settings"]["model"] == key
        assert row("0002")["link"] == "P-03"


def test_condition_and_full_snapshot():
    from domain import empty, publish, tables
    from sheets import preview

    d = empty()

    def add(lines, full=True):
        p = dict(role="price", vendor="Test", full=full)
        publish(
            d,
            p,
            preview(("sku;title;price;qty;currency\n" + lines).encode(), "csv", p, {}),
        )

    add("a;SSD;10;0;RUB\nb;SSD;5;;RUB\nc;SSD;2;1;USD\nd;SSD;40;1;RUB")
    d["products"]["x"] = {"id": "x"}
    for a in d["offers"].values():
        a["link"] = "x"
    assert tables(d)["Каталог"][0]["best"] == 4000
    add("d;SSD;41;1;RUB", False)
    assert len(tables(d)["Предложения"]) == 4
    add("d;SSD;42;1;RUB\nb;;5;;RUB")
    assert len(tables(d)["Предложения"]) == 4
    add("d;SSD;43;1;RUB")
    assert len(tables(d)["Предложения"]) == 1


def test_archived_catalog():
    from experiment import train

    reset()
    if not (root / "base.json").exists():
        train(n=20)
    upload("catalog.csv")
    upload("sever.csv", "Север")
    post("match")
    assert row("0001")["link"] == "P-01"
    post("product", id="P-01", title="Different phone")
    assert not row("0001")["link"]
    post("match", revision=1)
    assert not row("0001")["link"]
    key = state()["runs"][-1]["id"]
    history = client.get(url + "history/" + key).json()
    assert history[0]["candidate"] == "Nexa One Pro 256 GB Graphite"
    b = openpyxl.load_workbook(
        io.BytesIO(
            client.get(url + "export", params=dict(scope="offers", q="0002")).content
        )
    )
    assert b["Предложения"].max_row == 2


def test_background_preview():
    reset()
    answer = client.post(
        url + "preview",
        files={"file": ("a.csv", b"title;price\nDisk;30")},
        data={"params": json.dumps(dict(role="price", vendor="T", background=True))},
    ).json()
    assert step()
    assert client.get(url + "task/" + answer["job"]).json()["status"] == "Готово"
    assert client.get(url + "preview/" + answer["token"]).json()["rows"] == 1
    assert client.get("/api/v1/demo/preview/" + answer["token"]).status_code == 400
    post("import", token=answer["token"])
    assert len(state()["offers"]) == 1


def test_guard_after_rejection_and_switch():
    from experiment import train

    reset()
    if not (root / "base.json").exists():
        train(n=20)
    upload("catalog.csv")
    upload("sever.csv", "A")
    post("match")
    choose("0003", "no", "P-04")
    post("match")
    assert row("0003")["status"] == "Проверка" and not row("0003")["link"]
    bad = row("0003")
    assert (
        client.post(
            url + "decide",
            json=dict(key=bad["key"], version=bad["version"], action="yes", id="P-05"),
        ).status_code
        == 400
    )
    upload("sever.csv", "A", 2, ("256 GB;", "128 GB Graphite;"))
    x = row("0002")
    post(
        "decide",
        key=x["key"],
        version=x["version"],
        action="yes",
        id="P-02",
        note="Уточнено",
    )
    panel = client.get(url + "state", params=dict(view="prices", item="P-02")).json()
    assert len(panel["offers"][0]["history"]) == 1 and panel["offers"][0]["excluded"] == 1


def test_concurrent_requests_and_history():
    from concurrent.futures import ThreadPoolExecutor

    reset()
    upload("catalog.csv")
    upload("sever.csv", "A")
    x = row("0002")

    def submit(target):
        return client.post(
            url + "decide",
            json=dict(
                key=x["key"],
                action="yes",
                id=target,
                version=x["version"],
                request=target,
            ),
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit, ["P-01", "P-03"])) == [200, 409]
    assert len(state()["log"]) == 1
    assert submit(row("0002")["link"]) == 200
    assert len(state()["log"]) == 1
    data = client.get(url + "state?view=overview").json()
    assert not data["offers"] and not data["products"] and data["total"] == 5
    assert sum(data["counts"].values()) == 6
    r = client.get(
        url + "rows", params=dict(table="Каталог", page=1, size=2, q="Nexa")
    ).json()
    assert r["total"] == 3 and len(r["rows"]) == 1
    r = client.get(url + "review", params=dict(item=x["key"])).json()
    assert r["undo"]["key"] == x["key"] and r["selected"]["link"]
    assert (
        client.get(url + "rows", params=dict(table="Каталог", size=-1)).status_code == 400
    )


def test_invalid_pack_conflicting_ids_and_stale_price():
    from domain import empty, publish, tables
    from matching import Index, policy, summary
    from sheets import preview

    p = dict(role="price", vendor="T")
    assert preview("Название;Цена;Упаковка\nSSD 2 шт;4;1".encode(), "csv", p, {})[
        "errors"
    ]
    d = empty()
    for day, sku in [("2026-01-03", "x"), ("2025-01-01", "y")]:
        v = preview(f"title;price;sku;date\nSSD;2;{sku};{day}".encode(), "csv", p, {})
        if sku == "y":
            with pytest.raises(ValueError):
                publish(d, p, v)
        else:
            publish(d, p, v)
    assert tables(d)["Предложения"][0]["sku"] == "x"
    products = [
        dict(
            title="Phone X2 256GB White",
            brand="X",
            id=str(i),
            mpn=str(i),
            gtin="4006381333931" if i == 0 else "",
        )
        for i in range(2)
    ]
    a = dict(products[0], mpn="1")
    g = next(Index(products).search([a]))
    for c in g:
        c["score"] = 1
    assert policy(summary(a, g), 0, 0)[0] == "Проверка"


def test_sheet_template_and_legacy_codes():
    import xlwt

    from sheets import preview

    book = xlwt.Workbook()
    sheet = book.add_sheet("Товары")
    for j, k in enumerate(["sku", "title", "price", "date"]):
        sheet.write(0, j, k)
    sheet.write(1, 0, 71, xlwt.easyxf(num_format_str="0000"))
    sheet.write(1, 1, "SSD")
    sheet.write(1, 2, 900)
    sheet.write(1, 3, "13.12.2026")
    f = io.BytesIO()
    book.save(f)
    result = preview(f.getvalue(), "xls", dict(role="price"), {})
    assert (
        result["rows"][0]["sku"] == "0071" and result["rows"][0]["date"] == "2026-12-13"
    )
    book = openpyxl.Workbook()
    book.create_sheet("Данные")
    book.worksheets[1].append(["Название", "Стоимость", "EAN"])
    book.worksheets[1].append(["SSD", 300, "11111111"])
    f = io.BytesIO()
    book.save(f)
    assert len(preview(f.getvalue(), "xlsx", dict(role="price"), {})["names"]) == 2
    assert preview(f.getvalue(), "xlsx", dict(role="price", sheet=1), {})["warnings"]


def test_stale_snapshot_and_reusable_labels():
    from domain import empty, publish
    from sheets import preview

    d = empty()
    p = dict(role="price", vendor="abc")
    data = b"title;sku;price\nSSD;007;123"
    v = preview(data, "csv", p, {})
    publish(d, p, v)
    publish(d, p, v)
    assert len(d["batches"]) == 1
    assert preview(b"sku;title;price\n008;SSD;100", "csv", p, d["templates"])["changed"]
    bad = preview(b"title;sku;price\nSSD;007;100\nPhone;007;120", "csv", p, {})
    with pytest.raises(ValueError):
        publish(d, p, bad)
    assert len(d["offers"]) == 1 and len(next(iter(d["offers"].values()))["history"]) == 1
