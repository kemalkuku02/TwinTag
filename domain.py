import uuid
from datetime import date, datetime

from sheets import check, digest

AUTO = "Автоматически"
REVIEW = "Проверка"
MANUAL = "Вручную"
NONE = "Без пары"


def empty():
    return dict(
        products={},
        offers={},
        vendors={},
        templates={},
        batches={},
        errors=[],
        log=[],
        runs=[],
        duplicates={},
        settings=dict(currency="RUB", unit="шт", days=30, model="base"),
        models=["base"],
        requests={},
        revision=0,
    )


def now():
    return datetime.now().isoformat(timespec="seconds")


def uid():
    return uuid.uuid4().hex[:12]


def identity(x):
    return digest(
        {
            k: x.get(k)
            for k in [
                "title",
                "brand",
                "mpn",
                "gtin",
                "category",
                "spec",
                "pack",
                "unit",
            ]
        }
    )


def invalidate(x, reason):
    x.update(
        fixed=False,
        status=REVIEW,
        link=None,
        reason=reason,
        source="Контроль",
        blocked=True,
        candidates=[],
        version=x["version"] + 1,
    )


def catalog(d, products):
    old = d["products"]
    if old:
        d.setdefault("archives", {})[str(d["revision"])] = old
    changed = {
        k
        for k, x in old.items()
        if k not in products or identity(x) != identity(products[k])
    }
    from collections import Counter

    from matching import attributes, identifiers

    counts = Counter(
        k for item in products.values() for k in identifiers(attributes(item))
    )
    for x in d["offers"].values():
        if (
            x.get("status") == AUTO
            and x.get("summary", {}).get("exact")
            and not any(counts[k] == 1 for k in identifiers(attributes(x)))
        ):
            invalidate(x, "Идентификатор утратил уникальность")
        if x.get("link") in changed:
            invalidate(x, "Карточка изменена или удалена")
        if any(c["id"] in changed for c in x.get("candidates", [])):
            x["version"] += 1
        x["candidates"] = [c for c in x.get("candidates", []) if c["id"] not in changed]
        if x.get("rejected"):
            x["rejected"] = [k for k in x["rejected"] if k not in changed]
    d["products"] = products
    d["revision"] += 1
    d["duplicates"] = {}


def publish(d, p, v):
    token = digest(
        [{k: v for k, v in p.items() if k != "saveTemplate"}, v["rows"], v["errors"]]
    )
    if token in d["batches"]:
        return
    vendor = p.get("vendor", "")
    rows = v["rows"]
    check(rows, "Нет корректных строк")
    check(
        not any("Повтор кода" in e["reason"] for e in v["errors"]),
        "Исправьте повторяющиеся коды",
    )
    from matching import extract

    rows = [dict(x) for x in rows]
    for x in rows:
        x["normalized"], x["attributes"], _ = extract(x)
    full = p.get("full", True) and not v["errors"]
    stats = dict(new=0, gone=0, reused=0, changed=0, prices=0)
    if p["role"] == "catalog":
        catalog(d, {**({} if full else d["products"]), **{x["id"]: x for x in rows}})
    else:
        check(vendor.strip(), "Укажите поставщика")
        d["vendors"].setdefault(vendor, dict(name=vendor))
        if p.get("saveTemplate", True):
            d["templates"][vendor] = dict(
                sig=v["sig"], mapping=v["mapping"], head=v["head"]
            )
        if full:
            latest = max(
                (x["date"] for x in active(d) if x["vendor"] == vendor), default=""
            )
            check(
                max(a["date"] for a in rows) >= latest,
                "Полный снимок старше действующего",
            )
        seen = set()
        for a in rows:
            key = digest([vendor, a.get("sku") or [token, a["line"]]])[:20]
            seen.add(key)
            prev = d["offers"].get(key, {})
            check(not prev or prev["date"] <= a["date"], "Прайс старше текущего")
            same = prev and identity(a) == identity(prev)
            if not prev.get("active"):
                stats["new"] += 1
            if prev and not same:
                stats["changed"] += 1
            if same and prev.get("fixed"):
                stats["reused"] += 1
            if same and a["currency"] == prev["currency"] and a["price"] != prev["price"]:
                stats["prices"] += 1
            history = prev.get("history", [])
            x = dict(
                prev if same else {},
                **a,
                key=key,
                active=True,
                appeared=not prev.get("active", False) or not same,
                history=history + [dict(a, batch=token)],
                version=prev.get("version", 0) + 1,
            )
            if not same:
                x.update(
                    status=REVIEW,
                    source="Импорт",
                    reason="Ожидает запуска",
                    link=None,
                    candidates=[],
                )
                if prev:
                    invalidate(x, "SKU изменился · " + prev["title"])
            elif x["status"] == MANUAL:
                x["source"] = "Повтор решения"
            d["offers"][key] = x
        if full:
            for key, x in d["offers"].items():
                if x["vendor"] == vendor and key not in seen and x["active"]:
                    stats["gone"] += 1
                    x.update(active=False, version=x["version"] + 1)
    d["errors"] = [e for e in d["errors"] if e.get("vendor") != vendor] + v["errors"]
    d["batches"][token] = dict(
        time=now(),
        vendor=vendor,
        count=len(rows),
        errors=len(v["errors"]),
        full=full,
        params=p,
        revision=d["revision"],
        issues=v["errors"],
        stats=stats,
    )


def active(d):
    return [x for x in d["offers"].values() if x["active"]]


def decide(d, p):
    if p.get("request") in d["requests"]:
        check(
            d["requests"][p["request"]] in (True, digest(p)),
            "Версия устарела, повторный ключ для другого решения",
        )
        return
    x = d["offers"][p["key"]]
    action = p["action"]
    target = p.get("id")
    check(
        x["active"] and x["version"] == p["version"],
        "Версия устарела, обновите страницу",
    )
    before = {
        k: x.get(k)
        for k in [
            "link",
            "status",
            "source",
            "reason",
            "blocked",
            "fixed",
            "rejected",
            "candidates",
            "score",
        ]
    }
    entry = dict(
        before=before,
        key=x["key"],
        vendor=x["vendor"],
        sku=x.get("sku"),
        title=x["title"],
        time=now(),
        action=action,
        note=p.get("note", ""),
        fingerprint=identity(x),
        run=x.get("run"),
    )
    if action == "undo":
        last = next(
            (
                decision
                for decision in reversed(d["log"])
                if decision.get("key") == x["key"]
                and decision["action"] != "undo"
                and not decision.get("cancelled")
            ),
            None,
        )
        check(
            last and last["fingerprint"] == identity(x) and last["after"] == x["version"],
            "Нет решения для отмены",
        )
        check(
            not last["before"]["link"] or last["before"]["link"] in d["products"],
            "Карточка удалена",
        )
        last["cancelled"] = True
        x.update(last["before"])
    else:
        if action == "create":
            target = uid()
            catalog(
                d,
                {
                    **d["products"],
                    target: dict(
                        {
                            k: x[k]
                            for k in [
                                "title",
                                "brand",
                                "spec",
                                "mpn",
                                "gtin",
                                "category",
                                "pack",
                                "unit",
                            ]
                            if k in x
                        },
                        id=target,
                    ),
                },
            )
        check(action in ["create", "yes", "no", "none"], "Действие")
        if action != "none":
            product = d["products"][target]
            if action == "yes":
                from matching import conflicts

                check(
                    not (
                        x.get("blocked")
                        or x.get("summary", {}).get("conflict")
                        or x.get("summary", {}).get("blocked")
                        or conflicts(x, product)
                    )
                    or entry["note"].strip(),
                    "Конфликт. Укажите причину",
                )
            entry.update(id=target, product=identity(product), label=int(action != "no"))
        if action == "yes":
            x["rejected"] = [k for k in x.get("rejected") or [] if k != target]
        if action == "no":
            x["rejected"] = (x.get("rejected") or []) + [target]
            x["candidates"] = [a for a in x.get("candidates", []) if a["id"] != target]
        ok = action in ["yes", "create"]
        x["score"] = next(
            (c["score"] for c in x["candidates"] if ok and c["id"] == target), None
        )
        x.update(
            link=target if ok else None,
            status=MANUAL if ok else NONE if action == "none" else REVIEW,
            source="Оператор",
            fixed=action != "no",
            reason=entry["note"]
            or {
                "yes": "Подтверждено",
                "create": "Создана карточка",
                "no": "Пара отклонена",
                "none": "Нет товара",
            }[action],
        )
    x["version"] += 1
    entry.update(after=x["version"], status=x["status"], link=x.get("link"))
    d["log"].append(entry)
    if p.get("request"):
        d["requests"][p["request"]] = digest(p)


def feedback(d):
    pairs = {}
    for decision in d["log"]:
        x = d["offers"].get(decision.get("key"))
        y = d["products"].get(decision.get("id"))
        if (
            x
            and x["active"]
            and y
            and "label" in decision
            and not decision.get("cancelled")
            and identity(x) == decision["fingerprint"]
            and identity(y) == decision["product"]
            and (not decision["label"] or x.get("link") == y["id"])
        ):
            pairs.setdefault((identity(x), identity(y)), {})[decision["label"]] = decision
    return [next(iter(a.values())) for a in pairs.values() if len(a) == 1]


def tables(d):
    products = {
        k: dict(y, leaders=[], prices={}, conditions={}) for k, y in d["products"].items()
    }
    offers = active(d)
    for x in offers:

        def cond(a):
            return (a["currency"], a["unit"], a["pack"])

        x["delta"] = None
        if len(x["history"]) > 1:
            old = x["history"][-2]
            if cond(x) == cond(old) and identity(x) == identity(old):
                x["delta"] = x["price"] - old["price"]
        age = (
            date.fromisoformat(d.get("asof") or date.today().isoformat())
            - date.fromisoformat(x["date"])
        ).days
        x["availability"] = (
            "Устарело"
            if age > d["settings"]["days"]
            else "Будущий прайс"
            if age < 0
            else "Неизвестно"
            if x["qty"] is None
            else "Нет в наличии"
            if not x["qty"]
            else "В наличии"
        )
        y = products.get(x.get("link"))
        if y:
            status = x["availability"]
            if status == "В наличии" and cond(x) != (
                d["settings"]["currency"],
                y.get("unit") or d["settings"]["unit"],
                int(y.get("pack", 1)),
            ):
                status = "Другие условия"
            states = y["conditions"].setdefault(x["vendor"], [])
            if status not in states:
                states.append(status)
        if (
            y
            and x["availability"] == "В наличии"
            and cond(x)
            == (
                d["settings"]["currency"],
                y.get("unit") or d["settings"]["unit"],
                int(y.get("pack", 1)),
            )
        ):
            y["prices"][x["vendor"]] = min(
                y["prices"].get(x["vendor"], x["price"]), x["price"]
            )
            y["best"] = min(y["prices"].values())
            y["leaders"] = [k for k, v in y["prices"].items() if v == y["best"]]
    return {
        "Каталог": list(products.values()),
        "Предложения": offers,
        REVIEW: [x for x in offers if x["status"] == REVIEW],
        NONE: [x for x in offers if x["status"] == NONE],
        "Ошибки": d["errors"],
        "Решения": d["log"],
    }
