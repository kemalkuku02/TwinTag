from fastapi import APIRouter
from fastapi.responses import Response

from domain import check, feedback
from pricing import tables
from sheets import export
from storage import archived, offer_page, read
from views import pick, review

router = APIRouter()


def filtered(rows, q="", vendor="", status="", sort="", desc=False):
    rows = [
        x
        for x in rows
        if (not vendor or x.get("vendor") == vendor)
        and (not status or x.get("status") == status)
        and q.lower()
        in " ".join(
            str(x.get(k, "")) for k in ["title", "sku", "id", "mpn", "brand"]
        ).lower()
    ]
    return (
        sorted(rows, key=lambda a: (a.get(sort) is None, a.get(sort)), reverse=desc)
        if sort
        else rows
    )


def snapshots(name, d, run):
    entry = next((r for r in d["runs"] if r["id"] == run), None)
    check(entry, "Запуск не найден")
    rows = entry["rows"] if "rows" in entry else archived(name, run)
    return [
        dict(a, key=k, status=a["initial"], current=d["offers"][k]["status"])
        for k, a in rows.items()
    ]


@router.get("/{name}/history/{run}")
def historic(name: str, run: str):
    return snapshots(name, read(name)[0], run)


@router.get("/{name}/rows")
def rows(
    name: str,
    table: str,
    q: str = "",
    vendor: str = "",
    status: str = "",
    sort: str = "",
    desc: bool = False,
    page: int = 0,
    size: int = 60,
    low: float = 0,
    high: float = 100,
    conflict: bool = False,
    run: str = "",
    category: str = "",
    availability: str = "",
    noid: bool = False,
):
    check(0 <= page and 1 <= size <= 200, "Некорректная страница")
    if table == "Предложения" and not run and not sort:
        return offer_page(name, q, vendor, status, low, high, conflict, noid, page, size)
    d, _ = read(name)
    data = snapshots(name, d, run) if run and table == "Предложения" else tables(d)[table]
    data = filtered(data, q, vendor, status, sort, desc)
    if table == "Предложения":
        data = [a for a in data if accepted(a, low, high, conflict, noid)]
    if table == "Каталог":
        data = [a for a in data if catalog_filter(a, category, availability)]
    chunk = data[page * size : (page + 1) * size]
    if table == "Предложения":
        for x in chunk:
            if "candidate" not in x:
                k = x.get("link") or next(
                    (c["id"] for c in x.get("candidates", [])), None
                )
                x["candidate"] = d["products"].get(k, {}).get("title")
        chunk = [
            pick(
                a,
                "key sku title vendor status initial current reason source candidate score price currency run",
            )
            for a in chunk
        ]
    return dict(total=len(data), rows=chunk)


def accepted(a, low, high, conflict, noid):
    summary = a.get("summary", {})
    return (
        (
            not conflict
            or a.get("blocked")
            or summary.get("conflict")
            or summary.get("blocked")
        )
        and (not noid or (summary and not summary["exact"]))
        and low <= 100 * (a.get("score") or 0) <= high
    )


def catalog_filter(a, category, availability):
    return (not category or a.get("category") == category) and (
        not availability or ("yes" if a.get("best") else "no") == availability
    )


@router.get("/{name}/review")
def review_page(
    name: str, item: str = "", mode: str = "", offset: int = 0, choice: str = ""
):
    d, _ = read(name)
    return review(d, tables(d), item, mode, offset, choice)


@router.get("/{name}/export")
def download(
    name: str,
    table: str = "",
    q: str = "",
    vendor: str = "",
    status: str = "",
    low: float = 0,
    high: float = 100,
    conflict: bool = False,
    run: str = "",
    scope: str = "",
    category: str = "",
    availability: str = "",
    noid: bool = False,
):
    d, _ = read(name)
    t = tables(d)
    if run:
        t["Предложения"] = snapshots(name, d, run)
    if scope == "offers" or table == "Предложения":
        matches = [
            a
            for a in filtered(t["Предложения"], q, vendor, status)
            if accepted(a, low, high, conflict, noid)
        ]
        keys = {a["key"] for a in matches}
        ids = {a.get("link") for a in matches}
        t.update(
            Предложения=matches,
            Проверка=[a for a in matches if a["status"] == "Проверка"],
            Каталог=[a for a in t["Каталог"] if a["id"] in ids],
            Решения=[a for a in d["log"] if a.get("key") in keys],
        )
        t["Без пары"] = [a for a in matches if a["status"] == "Без пары"]
        t["Ошибки"] = filtered(t["Ошибки"], q, vendor, status)
        q = vendor = status = ""
    if scope == "catalog":
        t["Каталог"] = [
            a
            for a in filtered(t["Каталог"], q)
            if catalog_filter(a, category, availability)
        ]
        ids = {a["id"] for a in t["Каталог"]}
        for k in ["Предложения", "Проверка", "Без пары", "Решения"]:
            t[k] = [a for a in t[k] if a.get("link") in ids]
        t["Ошибки"] = []
        q = ""
    if table == "Метки":
        t = {
            table: [
                dict(a, candidate=d["products"][a["id"]]["title"]) for a in feedback(d)
            ]
        }
    check(not table or table in t, "Неизвестная таблица")
    return Response(
        export({k: filtered(a, q, vendor, status) for k, a in t.items()}, table),
        headers={
            "Content-Disposition": "attachment; filename=twintag."
            + ("csv" if table else "xlsx")
        },
    )
