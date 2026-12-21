import json
import os
import time
import zlib
from contextlib import contextmanager
from pathlib import Path

import sqlalchemy as s

from domain import empty, uid
from records_v3 import digest, records, sync

root = Path(os.getenv("STATE", "state"))
root.mkdir(exist_ok=True)
db = s.create_engine(os.getenv("DATABASE_URL") or "sqlite:///" + str(root / "app.db"))
meta = s.MetaData()
spaces = s.Table(
    "spaces",
    meta,
    s.Column("id", s.String, primary_key=True),
    s.Column("version", s.Integer),
    s.Column("body", s.Text),
)
jobs = s.Table(
    "jobs",
    meta,
    s.Column("id", s.String, primary_key=True),
    s.Column("space", s.String),
    s.Column("kind", s.String),
    s.Column("payload", s.Text),
    s.Column("status", s.String),
    s.Column("stamp", s.Float(53)),
    s.Column("progress", s.String),
    s.Column("owner", s.String),
)


def init():
    from alembic import command
    from alembic.config import Config

    with db.begin() as c:
        if c.dialect.name == "postgresql":
            c.execute(s.text("SELECT pg_advisory_xact_lock(1488502)"))
        else:
            c.exec_driver_sql("BEGIN IMMEDIATE")
        cfg = Config()
        cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "head")
        for name in ["mine", "demo"]:
            if not c.scalar(s.select(spaces.c.id).where(spaces.c.id == name)):
                c.execute(
                    spaces.insert().values(
                        id=name, body=pack(c, name, empty()), version=0
                    )
                )


history = s.Table(
    "history",
    meta,
    s.Column("space", s.String, primary_key=True),
    s.Column("ref", s.String, primary_key=True),
    s.Column("payload", s.LargeBinary),
)


def archived(name, ref):
    with db.connect() as c:
        data = c.execute(
            s.select(history.c.payload).where(
                history.c.space == name, history.c.ref == ref
            )
        ).scalar_one()
        return json.loads(zlib.decompress(data))


def pack(c, name, d):
    def put(ref, value):
        payload = zlib.compress(json.dumps(value, ensure_ascii=False).encode(), 1)
        c.execute(history.insert().values(space=name, ref=ref, payload=payload))
        return ref

    current = dict(d, runs=[])
    if "archives" in d:
        current["archives"] = {}
    for group in ("products", "offers"):
        current.pop(group)
    for run in d["runs"]:
        entry = run.copy()
        if "rows" in entry:
            rows = entry.pop("rows")
            entry.update(
                total=len(rows),
                auto=sum(x["initial"] == "Автоматически" for x in rows.values()),
            )
            put(entry["id"], rows)
        current["runs"].append(entry)
    for version, items in d.get("archives", {}).items():
        current["archives"][version] = (
            items if isinstance(items, str) else put("catalog-" + uid(), items)
        )
    return json.dumps(current, ensure_ascii=False)


@contextmanager
def snapshot():
    # Keep metadata and all requested records on the same committed revision.
    c = db.connect()
    try:
        if c.dialect.name == "postgresql":
            c = c.execution_options(isolation_level="REPEATABLE READ")
        else:
            c.exec_driver_sql("BEGIN")
        yield c
    finally:
        c.close()


def read(name, metadata_only=False):
    with snapshot() as c:
        r = c.execute(spaces.select().where(spaces.c.id == name)).one()
        doc = json.loads(r.body)
        if metadata_only:
            return doc, r.version
        doc.update(products={}, offers={})
        t = records.c
        for kind, body in c.execute(
            s.select(t.kind, t.body).where(t.space == name).order_by(t.kind, t.position)
        ):
            key, item = json.loads(body)
            doc[kind][key] = item
        return doc, r.version


def offer_page(name, q, vendor, status, low, high, conflict, noid, page, size):
    from views import pick

    t = records.c
    filters = [t.space == name, t.kind == "offers", t.active, t.score.between(low, high)]
    if q:
        filters.append(t.search.contains(q.lower(), autoescape=True))
    if vendor:
        filters.append(t.vendor == vendor)
    if status:
        filters.append(t.status == status)
    if conflict:
        filters.append(t.conflict)
    if noid:
        filters.append(t.noid)
    with snapshot() as c:
        total = c.scalar(s.select(s.func.count()).select_from(records).where(*filters))
        query = (
            s.select(t.body)
            .where(*filters)
            .order_by(t.position)
            .limit(size)
            .offset(page * size)
        )
        items = [json.loads(body)[1] for body in c.scalars(query)]
        keys = [
            x.get("link") or next((a["id"] for a in x.get("candidates", [])), None)
            for x in items
        ]
        titles = {}
        if any(keys):
            query = s.select(t.body).where(
                t.space == name,
                t.kind == "products",
                t.ref.in_([digest(k) for k in keys if k]),
            )
            titles = {k: p["title"] for k, p in map(json.loads, c.scalars(query))}
        return dict(
            total=total,
            rows=[
                dict(
                    pick(
                        x,
                        "key sku title vendor status initial current reason source score price currency run",
                    ),
                    candidate=titles.get(k),
                )
                for x, k in zip(items, keys)
            ],
        )


def save(name, d, v, job=None):
    with db.begin() as c:
        if job:
            progress = c.scalar(s.select(jobs.c.progress).where(jobs.c.id == job.id))
            finish(c, job, "Готово", progress or "")
        if not c.execute(
            spaces.update()
            .where(spaces.c.id == name, spaces.c.version == v)
            .values(version=v + 1, body=pack(c, name, d))
        ).rowcount:
            raise ValueError("Версия устарела, повторите")
        for group in ("products", "offers"):
            sync(c, name, group, d[group])


def enqueue(name, kind, p):
    key = uid()
    with db.begin() as c:
        c.execute(
            jobs.insert().values(
                id=key,
                space=name,
                kind=kind,
                payload=json.dumps(p),
                status="В очереди",
                stamp=time.time(),
                progress="",
            )
        )
    return key


def claim():
    with db.begin() as c:
        cond = (jobs.c.status == "В очереди") | (
            (jobs.c.status == "В работе") & (jobs.c.stamp < time.time() - 180)
        )
        key = c.scalar(s.select(jobs.c.id).where(cond).order_by(jobs.c.stamp).limit(1))
        if key:
            return c.execute(
                jobs.update()
                .where(cond, jobs.c.id == key)
                .values(status="В работе", owner=uid(), stamp=time.time())
                .returning(jobs)
            ).first()


def finish(c, j, status, msg=""):
    if not c.execute(
        jobs.update()
        .where(jobs.c.id == j.id, jobs.c.owner == j.owner)
        .values(status=status, stamp=time.time(), progress=msg)
    ).rowcount:
        raise ValueError("Задачу забрал другой процесс")
