"""Price comparison and tabular projections of the current workspace."""

from datetime import date

from domain import NONE, REVIEW, active, identity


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
