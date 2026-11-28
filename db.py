"""
SQLite storage: schema + small query functions.

Plain `sqlite3` with hand-written SQL (no ORM) so every query is visible.

Data model
----------
item    one photographed piece (clothing, bag, accessory or hairstyle)
        id, filename, category, colour, warmth, style, created_at
outfit  a saved combination the user picked on the board
        id, name, item_ids (JSON list of item ids), created_at

`item_ids` is stored as JSON rather than a join table: an outfit is
always read as a whole and has at most one item per slot, so a join
table would add complexity without benefit at this size.
"""
import json
import sqlite3
from contextlib import contextmanager

from config import (CATEGORIES, COLOUR_SWATCHES, COLOURS, DB_PATH, ITEM_WARMTH,
                    STYLES)


def _in_list(values):
    """Build the SQL text for a CHECK (... IN (...)) constraint."""
    return ", ".join(f"'{v}'" for v in values)


# CHECK constraints make the database itself refuse bad values, as a
# second line of defence behind the validation in app.py. Category and
# warmth are fixed lists (the code depends on them). Colour and style can
# include the user's own tags, so app.py checks those against
# get_vocabulary() instead.
ITEM_TABLE = f"""
CREATE TABLE IF NOT EXISTS item (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    filename   TEXT NOT NULL,
    category   TEXT NOT NULL CHECK (category IN ({_in_list(CATEGORIES)})),
    colour     TEXT NOT NULL,
    warmth     TEXT NOT NULL CHECK (warmth   IN ({_in_list(ITEM_WARMTH)})),
    style      TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

SCHEMA = ITEM_TABLE + """
CREATE TABLE IF NOT EXISTS outfit (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    item_ids   TEXT NOT NULL,              -- JSON list, e.g. "[3, 7]"
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- The user's own colour/style tags, on top of the built-in ones in config.py.
CREATE TABLE IF NOT EXISTS custom_tag (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    kind    TEXT NOT NULL CHECK (kind IN ('colour', 'style')),
    value   TEXT NOT NULL,
    swatch  TEXT,                          -- '#rrggbb' for colours, else NULL
    UNIQUE (kind, value)
);
"""


@contextmanager
def get_connection():
    """
    Use as `with get_connection() as conn:`. Rows behave like dicts (row["colour"]).

    Gotcha: sqlite3's own `with conn:` only commits/rolls back. It does NOT
    close the connection, which leaves the file open (and locked on Windows).
    So this wrapper does both: commit or roll back, then always close.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        with conn:          # commit on success, roll back on an exception
            yield conn
    finally:
        conn.close()


# Bump this whenever the schema changes, and add a step in init_db().
SCHEMA_VERSION = 3


def init_db():
    """
    Create the tables if they don't exist, then upgrade older databases.
    Safe to call on every start.

    SQLite stores a free integer, `PRAGMA user_version`, in the file
    itself. We use it as the schema version so each upgrade runs once.
    """
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        version = conn.execute("PRAGMA user_version").fetchone()[0]

        if version < 3:
            # v2: new categories (bag, accessory, hair) and warmth "any".
            # v3: colour/style no longer limited by CHECK (custom tags).
            # SQLite can't edit a CHECK constraint in place, so the standard
            # recipe is: rename the old table, create the new one, copy rows.
            # One rebuild brings any older version straight to the latest.
            conn.executescript(f"""
                ALTER TABLE item RENAME TO item_old;
                {ITEM_TABLE}
                INSERT INTO item (id, filename, category, colour, warmth, style, created_at)
                    SELECT id, filename, category, colour, warmth, style, created_at FROM item_old;
                DROP TABLE item_old;
            """)

        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


# --- Vocabulary (built-in tags + the user's own) --------------------------

def get_vocabulary():
    """
    All allowed tag values right now:
        {"colour": [...], "style": [...], "warmth": [...], "swatches": {colour: css}}
    Built-in values from config.py come first, then custom ones (oldest first).
    """
    with get_connection() as conn:
        rows = conn.execute("SELECT kind, value, swatch FROM custom_tag ORDER BY id").fetchall()
    colours = list(COLOURS) + [r["value"] for r in rows if r["kind"] == "colour"]
    styles = list(STYLES) + [r["value"] for r in rows if r["kind"] == "style"]
    swatches = dict(COLOUR_SWATCHES)
    swatches.update({r["value"]: r["swatch"] or "#d9cfd2" for r in rows if r["kind"] == "colour"})
    return {"colour": colours, "style": styles, "warmth": list(ITEM_WARMTH), "swatches": swatches}


def add_custom_tag(kind, value, swatch=None):
    """Remember a new colour/style tag. Adding an existing one does nothing."""
    with get_connection() as conn:
        conn.execute("INSERT OR IGNORE INTO custom_tag (kind, value, swatch) VALUES (?, ?, ?)",
                     (kind, value, swatch))


# --- Items ----------------------------------------------------------------

def add_item(filename, category, colour, warmth, style):
    """Insert a clothing item and return its new id."""
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO item (filename, category, colour, warmth, style) "
            "VALUES (?, ?, ?, ?, ?)",
            (filename, category, colour, warmth, style),
        )
        return cur.lastrowid


def get_items(filters=None):
    """
    Return items matching `filters`, newest first.

    `filters` maps a column to the list of accepted values, e.g.
        {"warmth": ["warm"], "style": ["casual", "smart"]}
    Values within one key are OR-ed, different keys are AND-ed:
        warmth = warm AND (style = casual OR style = smart)
    A missing or empty key means "no restriction on that tag".
    Items tagged warmth "any" (bags, hair...) match every warmth filter.
    """
    filters = filters or {}
    allowed_columns = {"category", "colour", "warmth", "style"}

    where, params = [], []
    for column, values in filters.items():
        if column not in allowed_columns or not values:
            continue  # column names can't be SQL parameters, so whitelist them
        placeholders = ", ".join("?" for _ in values)
        condition = f"{column} IN ({placeholders})"
        if column == "warmth":
            condition = f"({condition} OR warmth = 'any')"
        where.append(condition)
        params.extend(values)

    sql = "SELECT * FROM item"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC, id DESC"

    with get_connection() as conn:
        return [dict(row) for row in conn.execute(sql, params)]


def group_by_category(items):
    """Turn a flat item list into {category: [items]} in CATEGORIES order."""
    grouped = {category: [] for category in CATEGORIES}
    for item in items:
        grouped[item["category"]].append(item)
    return grouped


def get_items_by_ids(ids):
    """Return {id: item} for the given ids (missing ids are simply absent)."""
    if not ids:
        return {}
    placeholders = ", ".join("?" for _ in ids)
    with get_connection() as conn:
        rows = conn.execute(f"SELECT * FROM item WHERE id IN ({placeholders})", list(ids))
        return {row["id"]: dict(row) for row in rows}


# --- Outfits --------------------------------------------------------------

def add_outfit(name, item_ids):
    """Save a named outfit as a JSON list of item ids; return its id."""
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO outfit (name, item_ids) VALUES (?, ?)",
            (name, json.dumps(item_ids)),
        )
        return cur.lastrowid


def get_outfits():
    """
    All saved outfits, newest first, each with its items attached:
        {"id", "name", "created_at", "items": [item, ...]}  (items in slot order)

    Items are fetched in ONE query for all outfits (not one query per
    outfit), then matched up in Python. If an item was deleted later it
    is just left out instead of breaking the page.
    """
    with get_connection() as conn:
        outfits = [dict(row) for row in conn.execute(
            "SELECT * FROM outfit ORDER BY created_at DESC, id DESC")]

    for outfit in outfits:
        outfit["item_ids"] = json.loads(outfit["item_ids"])
    all_ids = {i for outfit in outfits for i in outfit["item_ids"]}
    items = get_items_by_ids(all_ids)

    slot_order = {category: n for n, category in enumerate(CATEGORIES)}
    for outfit in outfits:
        found = [items[i] for i in outfit["item_ids"] if i in items]
        outfit["items"] = sorted(found, key=lambda item: slot_order[item["category"]])
    return outfits


def delete_outfit(outfit_id):
    """Delete one outfit (its clothing items are kept)."""
    with get_connection() as conn:
        conn.execute("DELETE FROM outfit WHERE id = ?", (outfit_id,))
