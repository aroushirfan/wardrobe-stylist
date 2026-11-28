"""Upgrading an old database must keep every item and outfit."""
import sqlite3

import pytest

import db

V1_SCHEMA = """
CREATE TABLE item (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL,
  category TEXT NOT NULL CHECK (category IN ('top','bottom','outerwear','shoes')),
  colour TEXT NOT NULL CHECK (colour IN ('navy','blue')),
  warmth TEXT NOT NULL CHECK (warmth IN ('light','warm')),
  style TEXT NOT NULL CHECK (style IN ('casual','smart','sporty')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE outfit (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
  item_ids TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now')));
INSERT INTO item (filename, category, colour, warmth, style) VALUES ('a.jpg','top','navy','warm','casual');
INSERT INTO item (filename, category, colour, warmth, style) VALUES ('b.jpg','bottom','blue','light','smart');
INSERT INTO outfit (name, item_ids) VALUES ('Old outfit', '[1, 2]');
"""


def test_v1_database_upgrades_without_losing_data(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(V1_SCHEMA)
    conn.close()
    monkeypatch.setattr(db, "DB_PATH", path)

    db.init_db()
    db.init_db()  # running it again must be a no-op

    assert sorted(i["filename"] for i in db.get_items()) == ["a.jpg", "b.jpg"]
    assert db.get_outfits()[0]["name"] == "Old outfit"
    with db.get_connection() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION

    # New values are allowed now (new category, "any" weather, custom style)...
    db.add_item("h.jpg", "hair", "brown", "any", "boho")
    # ...but the database itself still refuses an unknown category.
    with pytest.raises(sqlite3.IntegrityError):
        db.add_item("x.jpg", "hat", "brown", "any", "casual")
