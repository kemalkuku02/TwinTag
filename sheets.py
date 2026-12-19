import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal

import openpyxl
import xlrd

fields = dict(
    id="Код каталога|product_id|id",
    sku="Код поставщика|sku|код|артикул",
    title="Название|title|наименование|product name|товар",
    brand="Бренд|brand|производитель",
    mpn="Артикул производителя|mpn",
    gtin="Штрихкод|ean|gtin",
    category="Категория|category",
    spec="Характеристики|spec",
    price="Цена|price|стоимость",
    currency="Валюта|currency",
    unit="Единица|unit|ед",
    pack="Упаковка|pack",
    qty="Остаток|qty|количество",
    date="Дата|date",
)
labels = {k: v.split("|")[0] for k, v in fields.items()}
labels.update(
    vendor="Поставщик",
    status="Статус",
    reason="Причина",
    source="Источник",
    score="Балл",
    run="Запуск",
    link="ID товара",
    line="Строка",
    raw="Исходные значения",
    delta="Изменение",
    best="Лучшая цена",
    action="Действие",
    time="Время",
    label="Метка",
    key="Ключ",
    initial="Первично",
    availability="Наличие",
    model="Модель",
    note="Комментарий",
    candidate="Кандидат",
    leaders="Лидеры",
    prices="Сопоставимые цены",
    current="Сейчас",
    cancelled="Отменено",
)


def digest(x):
    return hashlib.sha256(
        json.dumps(x, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def money(x):
    n = (
        Decimal(re.sub(r"\s|руб\.?|₽|rub|usd|eur|[$€]", "", x.lower()).replace(",", "."))
        * 100
    )
    check(0 < n < 10**14 and n == int(n), "Цена")
    return int(n)


def preview(data, ext, p, templates):
    check(len(data) <= 12_000_000, "Лимит файла 12 МБ")
    stream = io.BytesIO(data)
    names = []
    sheet = int(p.get("sheet", 0))
    if ext == "csv":
        enc = p.get("encoding") or "utf-8-sig"
        check(enc in ["utf-8-sig", "cp1251"], "Кодировка")
        try:
            txt = data.decode(enc)
        except UnicodeError:
            if p.get("encoding"):
                raise
            enc = "cp1251"
            txt = data.decode(enc)
        sep = p.get("sep") or max(
            ";,	", key=txt.splitlines()[int(p.get("header", 1)) - 1].count
        )
        it = csv.reader(io.StringIO(txt), delimiter=sep, strict=True)
    elif ext == "xlsx":
        with zipfile.ZipFile(stream) as z:
            check(
                sum(i.file_size for i in z.infolist()) < 60000000
                and len(z.infolist()) < 500,
                "Слишком большой XLSX",
            )
        book = openpyxl.load_workbook(
            stream, read_only=True, data_only=True, keep_links=False
        )
        names = book.sheetnames
        ws = book.worksheets[sheet]
        check((ws.max_column or 0) <= 128 and (ws.max_row or 0) <= 50020, "Размер листа")

        def formatted(cell):
            value = cell.value
            fmt = getattr(cell, "number_format", "") or ""
            if isinstance(value, (int, float)) and re.fullmatch("0{2,40}", fmt):
                return str(int(value)).zfill(len(fmt))
            return value

        it = ([formatted(cell) for cell in row] for row in ws.rows)
    elif ext == "xls":
        book = xlrd.open_workbook(
            file_contents=data, on_demand=True, formatting_info=True
        )
        names = book.sheet_names()
        ws = book.sheet_by_index(sheet)

        def legacy(cell):
            if cell.ctype == xlrd.XL_CELL_DATE:
                return xlrd.xldate_as_datetime(cell.value, book.datemode)
            if cell.ctype == xlrd.XL_CELL_NUMBER:
                fmt = book.format_map[book.xf_list[cell.xf_index].format_key].format_str
                if re.fullmatch("0{2,40}", fmt):
                    return str(int(cell.value)).zfill(len(fmt))
            return cell.value

        it = ([legacy(cell) for cell in ws.row(i)] for i in range(ws.nrows))
    else:
        raise ValueError("Нужен CSV, XLS или XLSX")
    check(len(names) <= 20, "Больше 20 листов")
    rows = []
    for a in it:
        check(
            len(rows) < 50020
            and len(a) <= 128
            and sum(map(lambda x: len(str(x)), a)) < 20000,
            "Лимит строк, столбцов или длины",
        )
        rows.append(
            [
                ""
                if x is None
                else str(int(x) if isinstance(x, float) and x.is_integer() else x).strip()
                for x in a
            ]
        )
    h = int(p.get("header", 1))
    if not 1 <= h < len(rows) and names:
        return dict(
            rows=[],
            errors=[],
            warnings=[],
            head=[],
            sample=rows[:5],
            names=names,
            mapping=[],
            sig="",
            problem="Выберите непустой лист или измените строку заголовков",
        )
    check(1 <= h < len(rows), "Проверьте строку заголовков")
    head = rows[h - 1]
    sig = digest(head)
    template = templates.get(p.get("vendor", ""), {}) if p["role"] == "price" else {}
    mapping = (
        p.get("mapping")
        or (template.get("mapping") if sig == template.get("sig") else None)
        or [
            next((k for k, v in fields.items() if s.lower() in v.lower().split("|")), "")
            for s in head
        ]
    )
    if not p.get("mapping"):
        mapping = [k if k not in mapping[:i] else "" for i, k in enumerate(mapping)]
    if (
        "title" not in mapping
        and not p.get("mapping")
        and "" in mapping
        and not template.get("sig") == sig
    ):
        mapping[
            max(
                (i for i, k in enumerate(mapping) if not k),
                key=lambda i: sum(len(r[i]) for r in rows[h : h + 10] if len(r) > i),
            )
        ] = "title"
    if not p.get("mapping") and sig != template.get("sig"):
        for i, k in enumerate(mapping):
            samples = [r[i] for r in rows[h : h + 10] if len(r) > i and r[i]]
            if k or not samples:
                continue
            if "currency" not in mapping and all(
                s.upper() in ("RUB", "USD", "EUR", "KZT", "BYN") for s in samples
            ):
                mapping[i] = "currency"
            elif "price" not in mapping and all(
                re.fullmatch(r"[\d .,]+(?:₽|руб\.?|RUB|USD|EUR|€|\$)", s, re.I)
                for s in samples
            ):
                mapping[i] = "price"
            elif "date" not in mapping and all(
                re.fullmatch(r"\d{4}-\d\d-\d\d|\d\d\.\d\d\.\d{4}", s) for s in samples
            ):
                mapping[i] = "date"
    check(len(mapping) == len(head), "Шаблон не соответствует числу столбцов")
    check(all(not field or field in fields for field in mapping), "Неизвестный столбец")
    check(
        len(set(filter(bool, mapping))) == sum(map(bool, mapping)),
        "Один столбец назначен дважды",
    )
    valid = []
    errors = []
    seen = set()
    warnings = []
    for i, a in enumerate(rows[h:], h + 1):
        if not any(a):
            continue
        x = {k: v for k, v in zip(mapping, a) if k and v}
        problems = []
        if len(a) > len(head) and any(a[len(head) :]):
            problems.append("Значения вне заголовков")
        if not x.get("title"):
            problems.append("Нет названия")
        if x.get("gtin"):
            from matching import gtin

            if not gtin(x["gtin"]):
                warnings.append(
                    f"{i} · GTIN {x['gtin']} не прошёл проверку, не используем как идентификатор"
                )
        x.update(line=i, raw=a, vendor=p.get("vendor", ""))
        if p["role"] == "catalog":
            if "pack" in x and (not x["pack"].isdigit() or int(x["pack"]) < 1):
                problems.append("Некорректная упаковка")
            if "pack" in x and not problems:
                stated = re.search(r"\b(\d+)\s*(?:шт|pcs)\b", x.get("title", ""), re.I)
                if stated and int(stated[1]) != int(x["pack"]):
                    problems.append("Упаковка противоречит названию")
            if "pack" not in x:
                stated = re.search(r"\b(\d+)\s*(?:шт|pcs)\b", x.get("title", ""), re.I)
                if stated:
                    x["pack"] = int(stated[1])
            for field in ("price", "qty", "currency", "date"):
                x.pop(field, None)
            x["id"] = x.get("id") or x.get("sku") or digest(x.get("title"))[:12]
            code = x["id"]
        else:
            code = x.get("sku")
            if not code:
                warnings.append(f"{i} · Нет SKU, перенос решения ограничен")
            price = x.get("price", "")
            x["currency"] = (
                x.get("currency")
                or next(
                    (
                        v
                        for k, v in [
                            ("₽", "RUB"),
                            ("РУБ", "RUB"),
                            ("RUB", "RUB"),
                            ("$", "USD"),
                            ("USD", "USD"),
                            ("EUR", "EUR"),
                            ("€", "EUR"),
                        ]
                        if k in price.upper()
                    ),
                    p.get("currency", "RUB"),
                )
            ).upper()
            if any(
                symbol in price.upper() and value != x["currency"]
                for symbol, value in [
                    ("₽", "RUB"),
                    ("РУБ", "RUB"),
                    ("RUB", "RUB"),
                    ("USD", "USD"),
                    ("$", "USD"),
                    ("€", "EUR"),
                    ("EUR", "EUR"),
                ]
            ):
                problems.append("Валюты расходятся")
            try:
                x["price"] = money(price)
            except Exception:
                x.pop("price", None)
                problems.append("Некорректная цена")
            try:
                x["qty"] = int(x["qty"]) if "qty" in x else None
                stated = re.search(r"\b(\d+)\s*(?:шт|pcs)\b", x.get("title", ""), re.I)
                x["pack"] = int(x.get("pack", stated[1] if stated else p.get("pack", 1)))
                check(not stated or x["pack"] == int(stated[1]), "упаковка")
                x["unit"] = x.get("unit", p.get("unit", "шт"))
                raw_date = x.get("date", p.get("date") or date.today().isoformat())
                x["date"] = (
                    (
                        datetime.strptime(raw_date, "%d.%m.%Y")
                        if "." in raw_date
                        else datetime.fromisoformat(raw_date)
                    )
                    .date()
                    .isoformat()
                )
                check(
                    x["pack"] > 0
                    and (x["qty"] or 0) >= 0
                    and x["unit"]
                    and x["currency"],
                    "условия",
                )
            except Exception:
                problems.append("Проверьте дату, остаток и упаковку")
        if code and code in seen:
            problems.append("Повтор кода, исправьте файл")
        seen.add(code)
        if problems and "price" in x and not isinstance(x["price"], int):
            x.pop("price")
        if problems:
            errors.append(dict(x, reason=", ".join(problems), status="Ошибка"))
        else:
            valid.append(x)
    return dict(
        rows=valid,
        errors=errors,
        warnings=warnings,
        head=head,
        sample=rows[h : h + 5],
        names=names,
        mapping=mapping,
        sig=sig,
        changed=bool(template and template["sig"] != sig),
        encoding=locals().get("enc"),
        sep=locals().get("sep"),
    )


def export(tables, table=""):
    out = io.BytesIO()
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in tables.items():
        if table and name != table:
            continue
        if table:
            buf = io.StringIO()
            write = csv.writer(buf, delimiter=";").writerow
        else:
            write = book.create_sheet(name).append
        keys = [k for k in labels if any(k in r for r in rows)] or ["title"]
        write([labels[k] for k in keys])
        for r in rows:
            values = []
            for k in keys:
                v = r.get(k)
                if k in ["price", "best", "delta"] and isinstance(v, int):
                    v /= 100
                if k == "prices" and v:
                    v = {key: n / 100 for key, n in v.items()}
                if isinstance(v, (list, dict)):
                    v = json.dumps(v, ensure_ascii=False)
                if isinstance(v, str):
                    v = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", v)
                    if v.lstrip().startswith(("=", "+", "-", "@")):
                        v = "'" + v
                values.append(v)
            write(values)
        if table:
            return buf.getvalue().encode("utf-8-sig")
    book.save(out)
    return out.getvalue()
