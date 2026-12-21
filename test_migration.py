import json

import sqlalchemy as s
from alembic import command
from alembic.config import Config

import storage
from domain import empty


def test_migrate_nonempty_002(monkeypatch):
    engine = s.create_engine("sqlite://")
    monkeypatch.setattr(storage, "db", engine)
    cfg = Config()
    cfg.set_main_option("script_location", "migrations")
    old = empty()
    old["products"] = {"b": {"title": "B"}, "a": {"title": "A"}}
    old["offers"] = {"Север\x0001": dict(active=True, sku="01", link="b", price=1234)}
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "002")
        c.execute(
            storage.spaces.insert().values(id="mine", version=7, body=json.dumps(old))
        )
    storage.init()
    storage.init()
    doc, version = storage.read("mine")
    assert version == 7 and doc == old and list(doc["products"]) == ["b", "a"]
    assert storage.read("demo") == (empty(), 0)
    for name in ("mine", "demo"):
        meta, _ = storage.read(name, metadata_only=True)
        assert not {"products", "offers"}.intersection(meta)
    del doc["products"]["a"]
    storage.save("mine", doc, version)
    assert storage.read("mine") == (doc, 8)
