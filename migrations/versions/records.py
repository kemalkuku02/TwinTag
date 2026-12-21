"""Move live offers and cards into indexed rows without rewriting decisions."""

import json

import sqlalchemy as s
from alembic import op

from records_v3 import records, sync

revision = "003"
down_revision = "002"


def upgrade():
    c = op.get_bind()
    records.create(c)
    spaces = s.table("spaces", s.column("id"), s.column("body"))
    for space, body in c.execute(s.select(spaces.c.id, spaces.c.body)).all():
        doc = json.loads(body)
        for group in ("products", "offers"):
            items = doc.pop(group)
            sync(c, space, group, items)
            count = c.scalar(
                s.select(s.func.count())
                .select_from(records)
                .where(records.c.space == space, records.c.kind == group)
            )
            if count != len(items):
                raise ValueError("Record count changed during migration")
        c.execute(
            spaces.update()
            .where(spaces.c.id == space)
            .values(body=json.dumps(doc, ensure_ascii=False))
        )
