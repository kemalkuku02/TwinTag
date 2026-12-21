import io

import openpyxl
import pytest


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


def test_invalid_pack_conflicting_ids_and_stale_price():
    from domain import empty, publish
    from matching import Index, policy, summary
    from pricing import tables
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
