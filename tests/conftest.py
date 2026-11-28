"""
Shared test setup. Every test gets its own empty database and upload
folder in a temp directory, so tests never touch wardrobe.db or your
photos, and the real LLM is never called (no API key = keyword fallback).

Run all tests:   python -m pytest
"""
import io
import os
import sys
import tempfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# app.py creates/upgrades the database the moment it's imported, so point
# it at a throwaway file *before* importing it.
os.environ["WARDROBE_DB"] = str(Path(tempfile.mkdtemp()) / "import.db")

import app as app_module  # noqa: E402
import db  # noqa: E402
import images  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A Flask test client backed by a fresh, empty database."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(images, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.delenv("LLM_API_KEY", raising=False)  # never call the real LLM
    db.init_db()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def make_photo(size=(800, 1000), bg=(231, 230, 226), box=(300, 400, 500, 700), mode="RGB", fmt="PNG"):
    """An in-memory photo: a navy rectangle (the 'item') on a background."""
    img = Image.new(mode, size, bg)
    fill = (40, 60, 120, 255) if mode == "RGBA" else (40, 60, 120)
    ImageDraw.Draw(img).rectangle(box, fill=fill)
    buf = io.BytesIO()
    img.save(buf, fmt)
    buf.seek(0)
    return buf


@pytest.fixture
def add_item(client):
    """Post the add-item form; any field can be overridden. Returns the response."""
    def _add(**fields):
        data = {"photo": (make_photo(), "item.png"), "category": "top",
                "colour": "navy", "warmth": "warm", "style": "casual"}
        data.update(fields)
        return client.post("/add", data=data, content_type="multipart/form-data")
    return _add
