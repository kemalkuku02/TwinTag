import io
import json
from pathlib import Path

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


def reset():
    from domain import empty
    from storage import save

    init()
    save("mine", empty(), read("mine")[1])


def test_paged_offer_storage_and_scope():
    from experiment import train
    from storage import db, s, spaces

    if not (root / "base.json").exists():
        train(n=20)
    reset()
    upload("catalog.csv")
    upload("sever.csv", "Север")
    upload("vektor.csv", "Вектор")
    with db.connect() as c:
        body = json.loads(c.scalar(s.select(spaces.c.body).where(spaces.c.id == "mine")))
    assert not body.get("offers") and not body.get("products")
    data = client.get(
        url + "rows",
        params=dict(table="Предложения", vendor="Север", q="NEXA", size=1, page=1),
    ).json()
    assert data["total"] == 2 and data["rows"][0]["sku"] == "0002"
    assert (
        client.get("/api/v1/demo/rows", params=dict(table="Предложения")).json()["total"]
        == 0
    )
    assert not client.get(
        url + "rows", params=dict(table="Предложения", noid=True)
    ).json()["total"]
    post("match")
    result = client.get(
        url + "rows", params=dict(table="Предложения", conflict=True)
    ).json()
    assert (
        result["total"] == 1
        and result["rows"][0]["candidate"] == "Orbit Buds 2 USB-C White"
    )
    assert result["rows"][0]["sku"] == "0003"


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
    from domain import empty, publish
    from pricing import tables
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
