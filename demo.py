import csv
import io
import zipfile
from datetime import date, timedelta

from domain import empty, publish
from experiment import generate
from matching import match
from sheets import preview


def sources():
    products, xs = generate(3000, 75)
    products.append(dict(products[0], id="ALT-01"))

    def encode(rows):
        f = io.StringIO()
        w = csv.DictWriter(
            f, fieldnames=sorted(set().union(*(r.keys() for r in rows))), delimiter=";"
        )
        w.writeheader()
        w.writerows(rows)
        return f.getvalue().encode()

    yield "catalog.csv", dict(role="catalog"), encode(products)
    for day in [14, 7, 0]:
        stamp = (date.today() - timedelta(days=day)).isoformat()
        for i, name in enumerate(["Пульс", "Меридиан", "Фокус"]):
            rows = []
            for j, x in enumerate(xs[i::3]):
                if (j + i * 3 + day) % 41 == 0:
                    continue
                rows.append(
                    dict(
                        title=x["title"],
                        brand=x["brand"],
                        mpn=x.get("mpn", ""),
                        sku=f"{i + 1}-{j:04}",
                        price=[43900, 11900, 7200][j // 4 % 3]
                        + (j * 137 + day * 31 + i * 721) % 2300,
                        qty=(j * 7 + i + day) % 19,
                        date=stamp,
                    )
                )
            yield (
                name + stamp + ".csv",
                dict(role="price", vendor=name, date=stamp),
                encode(rows),
            )


def archive():
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        for name, _, data in sources():
            z.writestr(name, data)
    return f.getvalue()


def demo(progress):
    d = empty()
    d["asof"] = date.today().isoformat()
    for name, p, data in sources():
        progress(name)
        publish(d, p, preview(data, "csv", p, d["templates"]))
    match(d, {}, progress)
    return d
