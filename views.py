"""Read models for the browser. Domain objects stay private to the server."""

import re
from collections import Counter

from domain import REVIEW, identity
from matching import attributes, names, norm


def pick(x, fields):
    return {k: x[k] for k in fields.split() if k in x}


def describe(x):
    attrs = attributes(x)
    fragments = {}
    tokens = re.findall(
        r"USB[- ]?C|Type[- ]?C|Pro Max|\d+\s*(?:GB|ГБ|TB|ТБ)|[\w]+",
        " ".join(str(x.get(k, "")) for k in ("title", "spec", "category")),
        re.I,
    )
    raw = {norm(t): t for t in tokens}
    for k, value in attrs.items():
        if value:
            fragments[names[k]] = str(x.get(k) or raw.get(value, ""))
    return dict(x, attrs={names[k]: v for k, v in attrs.items()}, fragments=fragments)


def compact(d, t, view, item):
    offers = t["Предложения"]
    d["counts"] = dict(Counter(x["status"] for x in offers), Ошибка=len(d["errors"]))
    d["total"] = len(offers)
    d["latest"] = {
        k: max((x["date"] for x in offers if x["vendor"] == k), default=None)
        for k in d["vendors"]
    }
    d["productCount"] = len(t["Каталог"])
    d["vendorStats"] = Counter(x["vendor"] for x in offers)
    d["stale"] = Counter(x["vendor"] for x in offers if x["availability"] == "Устарело")
    d["changes"] = [
        pick(x, "title vendor key price currency delta") for x in offers if x["delta"]
    ][:5]
    d["assortment"] = (
        [
            pick(x, "key title vendor active")
            for x in d["offers"].values()
            if not x["active"] or x.get("appeared", len(x["history"]) == 1)
        ]
        if view == "prices"
        else []
    )
    d["batches"] = {
        k: pick(b, "time vendor count errors full revision stats")
        for k, b in d["batches"].items()
    }
    d.pop("requests", None)
    d.pop("errors", None)
    products = d.pop("products")
    d["duplicates"] = (
        [
            dict(r, left=products[r["a"]]["title"], right=products[r["b"]]["title"])
            for r in d["duplicates"].values()
        ]
        if view == "catalog"
        else []
    )
    d["products"] = []
    d["offers"] = []
    log = d.pop("log")
    d["log"] = []
    if view in ("catalog", "prices") and item in products:
        d["products"] = [describe(products[item])]
        d["log"] = [
            pick(a, "time id link title status note cancelled")
            for a in log
            if item in (a.get("id"), a.get("link"))
        ]
        for x in offers:
            if x["link"] != item:
                continue
            history = []
            for prev in reversed(x["history"]):
                if identity(prev) != identity(x) or prev["currency"] != x["currency"]:
                    break
                history.append(pick(prev, "date price qty"))
            d["offers"].append(
                dict(
                    pick(
                        x,
                        "key active title sku vendor link availability qty unit pack reason currency delta",
                    ),
                    history=history[::-1],
                    excluded=len(x["history"]) - len(history),
                )
            )
    return d


def review(d, t, item, mode, offset, choice):
    active = t["Предложения"]
    selected = d["offers"].get(item)
    if not selected or not selected["active"]:
        selected = None
    if not mode:
        mode = selected["status"] if selected else REVIEW
    queue = [x for x in active if mode == "all" or x["status"] == mode]
    start = next(
        (i // 40 * 40 for i, x in enumerate(queue) if x is selected), max(0, offset)
    )
    if start >= len(queue):
        start = 0
    if not selected and queue:
        selected = queue[start]
    index = next((i for i, x in enumerate(queue) if x is selected), -1)
    following = queue[(index + 1) % len(queue)] if queue else None
    undo = next(
        (
            x
            for a in reversed(d["log"])
            if a.get("before")
            and a["action"] != "undo"
            and not a.get("cancelled")
            and (x := d["offers"].get(a["key"]))
            and x["active"]
            and x["version"] == a["after"]
        ),
        None,
    )
    result = dict(
        mode=mode,
        total=len(queue),
        start=start,
        previousPage=queue[start - 40]["key"] if start >= 40 else None,
        nextPage=queue[start + 40]["key"] if start + 40 < len(queue) else None,
        queue=[pick(x, "key vendor sku title reason") for x in queue[start : start + 40]],
        next=following["key"] if following else "",
        undo=pick(undo, "key version status") if undo else None,
        products=[],
        log=[],
    )
    if selected:
        x = describe(selected)
        x.pop("history", None)
        x["candidates"] = [dict(c, f=c["f"][:2]) for c in x["candidates"]]
        keys = {choice, x.get("link"), *(c["id"] for c in x["candidates"])}
        result.update(
            selected=x,
            products=[describe(d["products"][k]) for k in keys if k in d["products"]],
            log=[
                pick(a, "time title id cancelled status note action")
                for a in d["log"]
                if a.get("key") == x["key"]
            ],
        )
    return result
