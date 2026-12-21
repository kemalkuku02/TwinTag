"""On-disk record format shared by migration 003 and the application."""

import hashlib
import json

import sqlalchemy as s

records = s.Table(
    "records",
    s.MetaData(),
    s.Column("space", s.String, primary_key=True),
    s.Column("kind", s.String, primary_key=True),
    s.Column("ref", s.String, primary_key=True),
    s.Column("position", s.Integer, nullable=False),
    s.Column("body", s.Text, nullable=False),
    s.Column("checksum", s.String, nullable=False),
    s.Column("active", s.Boolean, nullable=False),
    s.Column("vendor", s.Text),
    s.Column("status", s.String),
    s.Column("search", s.Text, nullable=False),
    s.Column("score", s.Float),
    s.Column("conflict", s.Boolean),
    s.Column("noid", s.Boolean),
    s.Index("records_page", "space", "kind", "active", "position"),
    s.Index("records_status", "space", "kind", "status", "position"),
)


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def encode(space, kind, key, item, position):
    summary = item.get("summary") or {}
    body = json.dumps([key, item], ensure_ascii=False, separators=(",", ":"))
    return dict(
        space=space,
        kind=kind,
        ref=digest(key),
        position=position,
        body=body,
        checksum=digest(body),
        active=bool(item.get("active")),
        vendor=item.get("vendor"),
        status=item.get("status"),
        search=" ".join(
            str(item.get(k, "")) for k in ("title", "sku", "id", "mpn", "brand")
        )
        .lower()
        .replace("\x00", ""),
        score=100 * (item.get("score") or 0),
        conflict=bool(
            item.get("blocked") or summary.get("conflict") or summary.get("blocked")
        ),
        noid=bool(summary and not summary["exact"]),
    )


def sync(c, space, kind, items):
    """Only replace changed rows while holding the workspace version lock."""
    t = records.c
    scope = (t.space == space) & (t.kind == kind)
    previous = {
        k: (p, h)
        for k, p, h in c.execute(s.select(t.ref, t.position, t.checksum).where(scope))
    }
    remove = []
    pending = []

    def flush():
        if remove:
            c.execute(records.delete().where(scope, t.ref.in_(remove)))
            remove.clear()
        if pending:
            c.execute(records.insert(), pending)
            pending.clear()

    for pos, (key, item) in enumerate(items.items()):
        row = encode(space, kind, key, item, pos)
        old = previous.pop(row["ref"], None)
        if old == (pos, row["checksum"]):
            continue
        if old:
            remove.append(row["ref"])
        pending.append(row)
        if len(pending) >= 250:
            flush()
    for ref in previous:
        remove.append(ref)
        if len(remove) >= 250:
            flush()
    flush()
