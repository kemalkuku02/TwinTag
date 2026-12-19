"""Move immutable search runs and catalog archives out of the hot state."""

import json
import zlib

import sqlalchemy as s
from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    c = op.get_bind()
    archive = op.create_table(
        "history",
        s.Column("space", s.String, primary_key=True),
        s.Column("ref", s.String, primary_key=True),
        s.Column("payload", s.LargeBinary, nullable=False),
    )
    spaces = s.table("spaces", s.column("id"), s.column("body"))
    for row in c.execute(s.select(spaces)).all():
        doc = json.loads(row.body)

        def put(ref, value):
            c.execute(
                archive.insert().values(
                    space=row.id,
                    ref=ref,
                    payload=zlib.compress(
                        json.dumps(value, ensure_ascii=False).encode(), 1
                    ),
                )
            )

        for run in doc["runs"]:
            rows = run.pop("rows")
            run.update(
                total=len(rows),
                auto=sum(x["initial"] == "Автоматически" for x in rows.values()),
            )
            put(run["id"], rows)
        for version, items in doc.get("archives", {}).items():
            ref = "catalog-" + str(doc["revision"]) + "-" + version
            put(ref, items)
            doc["archives"][version] = ref
        c.execute(
            spaces.update()
            .where(spaces.c.id == row.id)
            .values(body=json.dumps(doc, ensure_ascii=False))
        )
