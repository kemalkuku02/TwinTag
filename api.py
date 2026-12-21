import json
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from domain import catalog, check, decide, now
from pricing import tables
from queries import router
from sheets import digest, export, labels, preview
from storage import db, enqueue, jobs, read, root, s, save
from views import compact

app = FastAPI()
base = "/api/v1"


@app.middleware("http")
async def guard(req: Request, call):
    if int(req.headers.get("content-length", 0)) > 13000000:
        return Response(status_code=413)
    if (
        req.method == "POST"
        and req.headers.get("origin")
        and req.headers["origin"] != "http://" + req.headers["host"]
    ):
        return Response(status_code=403)
    try:
        return await call(req)
    except Exception as e:
        return JSONResponse({"detail": str(e)}, 409 if "устарела" in str(e) else 400)


@app.get(base + "/health")
def health():
    return {"ok": True}


@app.get(base + "/ready")
def ready():
    for space in ("mine", "demo"):
        model = read(space, metadata_only=True)[0]["settings"]["model"]
        if not all((root / (model + ext)).is_file() for ext in (".json", ".cbm")):
            return JSONResponse({"ok": False, "detail": "Ожидание модели"}, 503)
    return health()


@app.post(base + "/{name}/preview")
def inspect(name: str, file: UploadFile, params: str = Form(...)):
    d, _ = read(name, metadata_only=True)
    p = json.loads(params)
    data = file.file.read(12000001)
    ext = file.filename.lower().split(".")[-1]
    check(p.get("role") in ("price", "catalog"), "Укажите роль")
    check(len(data) <= 12000000, "Лимит файла 12 МБ")
    if p["role"] == "catalog":
        p["vendor"] = ""
    if p.pop("background", False) or len(data) > 250000:
        token = digest([name, ext, p, data.hex(), vkey(d)])
        (root / (token + ".raw")).write_bytes(data)
        return dict(
            job=enqueue(name, "preview", dict(ext=ext, params=p, token=token)),
            token=token,
        )
    v = preview(data, ext, p, d["templates"])
    p.update(mapping=v["mapping"], checksum=digest(data.hex()), format=ext)
    key = digest([name, p])
    (root / key).write_text(json.dumps([name, p, v], ensure_ascii=False), encoding="utf8")
    return dict(v, rows=len(v["rows"]), token=key, labels=labels)


def vkey(d):
    return digest(d["templates"])


@app.get(base + "/{name}/preview/{key}")
def result(name: str, key: str):
    p, v = staged(name, key)
    return dict(v, rows=len(v["rows"]), token=key, labels=labels)


@app.get(base + "/{name}/task/{job}")
def task(name: str, job: str):
    with db.connect() as c:
        return dict(
            c.execute(
                s.select(jobs.c.status, jobs.c.progress).where(
                    jobs.c.id == job, jobs.c.space == name
                )
            )
            .one()
            ._mapping
        )


def staged(name, key):
    check(len(key) == 64 and key.isalnum(), "Файл")
    n, p, v = json.loads((root / key).read_text(encoding="utf8"))
    check(n == name, "Набор")
    return p, v


@app.get(base + "/{name}/errors/{key}")
def errors(name: str, key: str):
    return Response(
        export({"Ошибки": staged(name, key)[1]["errors"]}, "Ошибки"),
        media_type="text/csv",
    )


@app.post(base + "/{name}/{action}")
def command(name: str, action: str, p: dict):
    d, v = read(name)
    if action in ["import", "match", "train", "demo"]:
        check(action != "demo" or name == "demo", "Только демо")
        if action == "demo" and (d["products"] or d["offers"]):
            check(p.get("confirmed") is True, "Подтвердите сброс демо")
        if action == "match":
            p = dict(p, settings=d["settings"], revision=p.get("revision", d["revision"]))
        return enqueue(name, action, p)
    if action == "decide":
        duplicate = p.get("request") in d["requests"]
        decide(d, p)
        if duplicate:
            return True
    elif action == "product":
        if p.get("pack"):
            check(str(p["pack"]).isdigit() and int(p["pack"]) > 0, "Неверная упаковка")
        check(p["title"].strip() and p["id"].strip(), "Нужны код и название")
        if p.pop("create", False):
            check(p["id"] not in d["products"], "Код занят")
        if "revision" in p:
            check(p.pop("revision") == d["revision"], "Версия устарела")
        catalog(d, {**d["products"], p["id"]: p})
    elif action == "vendor":
        check(p["id"].strip(), "Имя")
        d["vendors"][p["id"]] = p
    elif action == "duplicate":
        pair = d["duplicates"][p["key"]]
        check(p["decision"] in ["Дубль", "Разные"], "Решение")
        pair["decision"] = p["decision"]
        d["log"].append(
            dict(
                time=now(),
                key=p["key"],
                action="duplicate",
                status=p["decision"],
                source="Оператор",
                id=pair["a"],
                candidate=pair["b"],
                title=d["products"][pair["a"]]["title"],
            )
        )
    elif action == "settings":
        check(
            p["model"] in d["models"] and 0 <= p["threshold"] <= 1 and 0 <= p["gap"] <= 1,
            "Параметры",
        )
        check(
            isinstance(p.get("days", 30), int)
            and 0 <= p.get("days", 30) <= 3650
            and p.get("unit", "шт").strip()
            and p.get("currency", "RUB").strip(),
            "Проверьте условия",
        )
        check(p.get("locale", "ru-RU") in ["ru-RU", "ru-KZ", "ru-BY"], "Локаль")
        check(
            type(p.get("header", 1)) is int
            and 1 <= p.get("header", 1) <= 50000
            and isinstance(p.get("full", True), bool),
            "Параметры импорта",
        )
        d["settings"].update(p)
    elif action == "retry":
        with db.begin() as c:
            c.execute(
                jobs.update()
                .where(
                    jobs.c.space == name,
                    jobs.c.id == p["id"],
                    jobs.c.status == "Ошибка",
                )
                .values(status="В очереди")
            )
        return True
    else:
        raise HTTPException(404)
    try:
        save(name, d, v)
    except ValueError:
        if (
            action == "decide"
            and p.get("request")
            and read(name)[0]["requests"].get(p["request"]) == digest(p)
        ):
            return True
        raise
    return True


@app.get(base + "/{name}/state")
def state(name: str, view: str = "", item: str = ""):
    d, v = read(name)
    with db.connect() as c:
        d["jobs"] = [
            dict(r._mapping)
            for r in c.execute(
                s.select(jobs.c.id, jobs.c.kind, jobs.c.status, jobs.c.progress)
                .where(jobs.c.space == name)
                .order_by(jobs.c.stamp.desc())
                .limit(15)
            )
        ]
    t = tables(d)
    from matching import attributes, names, report

    for a in [] if view else t["Каталог"] + t["Предложения"]:
        a["attrs"] = {names[k]: v for k, v in attributes(a).items()}
    cfg = (
        report(d["settings"]["model"])
        if (root / "base.json").exists()
        else dict(threshold=0.9, gap=0.1)
    )
    for k in ["threshold", "gap"]:
        d["settings"].setdefault(k, cfg[k])
    d["revisions"] = list(d.pop("archives", {})) + [str(d["revision"])]
    d["registry"] = []
    for model in d["models"]:
        if (root / (model + ".json")).exists():
            data = report(model)
            d["registry"].append(
                dict(
                    version=model,
                    feedback=data["feedback"],
                    time=data["time"],
                    controlHash=data.get("controlHash"),
                    threshold=data["threshold"],
                    gap=data["gap"],
                    **data.get("control", data["validation"]),
                )
            )
    for x in d["offers"].values():
        for c in x.get("candidates", []):
            c["f"] = c["f"][:2]
    if view:
        d["categories"] = sorted(
            {p["category"] for p in t["Каталог"] if p.get("category")}
        )
        d["settings"].setdefault("locale", "ru-RU")
        return dict(compact(d, t, view, item), labels=labels, version=v)
    return dict(
        d,
        products=t["Каталог"],
        offers=list(d["offers"].values()),
        labels=labels,
        version=v,
    )


@app.get(base + "/samples/demo.zip")
def samples():
    from demo import archive

    return Response(archive(), media_type="application/zip")


@app.get(base + "/{name}/lab")
def lab(name: str, threshold: float = 0.95, gap: float = 0.1, model: str = "base"):
    from domain import AUTO, REVIEW, active
    from experiment import metrics
    from matching import policy, report

    d, _ = read(name)
    check(model in d["models"], "Модель")
    data = report(model)
    pred = data.pop("predictions")
    data.pop("controlPredictions", None)
    comparison = []
    for version in d["models"]:
        other = report(version)
        if other.get("controlPredictions") and other.get("controlHash") == data.get(
            "controlHash"
        ):
            comparison.append(
                dict(
                    version=version,
                    feedback=other["feedback"],
                    time=other["time"],
                    **metrics(other["controlPredictions"], threshold, gap),
                )
            )
    rows = [
        policy(x["summary"], threshold, gap)[0]
        for x in active(d)
        if "summary" in x and x.get("model") == model and not x.get("fixed")
    ]
    return dict(
        data,
        sim=metrics(pred, threshold, gap),
        comparison=comparison,
        forecast=dict(total=len(rows), auto=rows.count(AUTO), review=rows.count(REVIEW)),
    )


app.include_router(router, prefix=base)
app.mount("/examples", StaticFiles(directory="examples"))
if Path("dist").exists():
    app.mount("/", StaticFiles(directory="dist", html=True))
