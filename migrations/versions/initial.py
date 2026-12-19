"""Initial local aggregates and durable tasks. Adopt existing development tables."""

import sqlalchemy as s
from alembic import op

revision = "001"
down_revision = None


def upgrade():
    c = op.get_bind()
    metadata = s.MetaData()
    s.Table(
        "spaces",
        metadata,
        s.Column("id", s.String, primary_key=True),
        s.Column("version", s.Integer),
        s.Column("body", s.Text),
    )
    s.Table(
        "jobs",
        metadata,
        s.Column("id", s.String, primary_key=True),
        s.Column("space", s.String),
        s.Column("kind", s.String),
        s.Column("payload", s.Text),
        s.Column("status", s.String),
        s.Column("stamp", s.Float(53)),
        s.Column("progress", s.String),
        s.Column("owner", s.String),
    )
    metadata.create_all(c)
    op.create_index("job_lease", "jobs", ["status", "stamp"])
