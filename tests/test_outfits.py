"""Saving outfits (the server never trusts the browser), gallery, delete."""
import pytest

import db


@pytest.fixture
def wardrobe(add_item):
    """Two tops (ids 1, 2), a bottom (3) and shoes (4)."""
    for category in ("top", "top", "bottom", "shoes"):
        add_item(category=category)


@pytest.mark.parametrize("payload, error", [
    ({"name": " ", "item_ids": [1, 3]}, "name"),
    ({"name": "x", "item_ids": "1,3"}, "Invalid"),
    ({"name": "x", "item_ids": ["1", "3"]}, "Invalid"),
    ({"name": "x", "item_ids": [True, 3]}, "Invalid"),  # bool is an int in Python!
    ({"name": "x", "item_ids": [1, 99]}, "no longer exist"),
    ({"name": "x", "item_ids": [1, 2, 3]}, "one item per slot"),
    ({"name": "x", "item_ids": [1, 4]}, "top and a bottom"),
])
def test_save_outfit_rejects_bad_input(client, wardrobe, payload, error):
    response = client.post("/save-outfit", json=payload)
    assert response.status_code == 400
    assert error in response.get_json()["error"]
    assert db.get_outfits() == []


def test_save_outfit_requires_json(client, wardrobe):
    """A plain form post (what a cross-site form would send) is refused."""
    response = client.post("/save-outfit", data={"name": "x", "item_ids": "1"})
    assert response.status_code == 400


def test_save_outfit_and_show_in_gallery(client, wardrobe):
    response = client.post("/save-outfit", json={"name": "Rainy Monday", "item_ids": [4, 3, 1]})
    assert response.get_json() == {"ok": True, "id": 1}

    outfit = db.get_outfits()[0]
    assert [i["category"] for i in outfit["items"]] == ["top", "bottom", "shoes"]  # slot order
    html = client.get("/outfits").get_data(as_text=True)
    assert "Rainy Monday" in html and "slot-shoes" in html


def test_long_names_are_cut(client, wardrobe):
    client.post("/save-outfit", json={"name": "n" * 200, "item_ids": [1, 3]})
    assert len(db.get_outfits()[0]["name"]) == 60


def test_delete_outfit_keeps_clothes(client, wardrobe):
    client.post("/save-outfit", json={"name": "Temp", "item_ids": [1, 3]})
    response = client.post("/outfits/1/delete", follow_redirects=True)
    assert b"Outfit deleted" in response.data
    assert db.get_outfits() == [] and len(db.get_items()) == 4
