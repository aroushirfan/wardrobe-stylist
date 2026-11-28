"""Adding items: validation, image processing, the closet page."""
import io

from PIL import Image

import db
import images
from conftest import make_photo


def test_add_item_saves_resized_display_and_thumbnail(client, add_item):
    response = add_item(photo=(make_photo(size=(3000, 2000), bg=(255, 255, 255),
                                          box=(0, 0, 2999, 1999)), "big.png"))
    assert response.status_code == 302  # redirect = success (Post/Redirect/Get)

    item = db.get_items()[0]
    display = Image.open(images.UPLOAD_DIR / item["filename"])
    thumb = Image.open(images.UPLOAD_DIR / images.thumb_name(item["filename"]))
    assert max(display.size) == 1000
    assert max(thumb.size) == 300


def test_add_item_rejects_unknown_category(client, add_item):
    response = add_item(category="hat")
    assert response.status_code == 400
    assert b"Please pick a category" in response.data
    assert db.get_items() == []


def test_add_item_rejects_non_image(client, add_item):
    response = add_item(photo=(io.BytesIO(b"not an image"), "fake.jpg"))
    assert response.status_code == 400
    assert b"readable image" in response.data


def test_closet_lists_items_by_category(client, add_item):
    add_item(category="bag", warmth="any")
    html = client.get("/closet").get_data(as_text=True)
    assert "_thumb.jpg" in html and "any weather" in html


def test_clean_background_whitens_and_trims():
    photo = Image.open(make_photo()).convert("RGB")       # 800x1000, off-white bg
    cleaned = images.clean_background(photo)
    assert cleaned.getpixel((0, 0)) == (255, 255, 255)    # background is pure white
    assert cleaned.size[0] < 300 and cleaned.size[1] < 360  # cropped to the item


def test_clean_background_leaves_dark_photos_alone():
    dark = Image.new("RGB", (400, 400), (30, 30, 30))
    assert images.clean_background(dark).size == (400, 400)


def test_transparent_png_becomes_white_not_black():
    png = Image.open(make_photo(mode="RGBA", bg=(0, 0, 0, 0)))
    assert images.flatten_on_white(png).getpixel((0, 0)) == (255, 255, 255)
