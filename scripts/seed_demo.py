"""
Fill a separate demo database with simple drawn items.

Useful for trying the app (and taking screenshots) without real photos,
and without touching your real wardrobe.db.

    $env:WARDROBE_DB = "demo.db"
    python scripts/seed_demo.py           # add --reset to wipe and re-seed
    python app.py                         # same terminal, so it uses demo.db too

The drawings go through the real upload pipeline (images.save_upload),
so they are resized and stored exactly like a phone photo would be.
They're drawn on white, like clothes photographed on a white sheet, so
they blend into the outfit board's collage.
"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw

import config

if config.DB_PATH.name == "wardrobe.db":
    sys.exit("Refusing to seed the real wardrobe.db. Set WARDROBE_DB=demo.db first.")

import db  # noqa: E402
from images import save_upload, thumb_name  # noqa: E402

FILL = {
    "navy": "#24305e", "white": "#f7f3ee", "grey": "#9a9a9a", "red": "#b23a48",
    "blue": "#4a6fa5", "black": "#2a2a2a", "beige": "#d8c4a0", "brown": "#6b3f26",
    "pink": "#e89ab0", "yellow": "#e9c46a",
}
OUTLINE = "#4a3a3a"

# Outline polygons on a 600x600 canvas.
SHAPES = {
    "top": [(170, 120), (250, 95), (350, 95), (430, 120), (520, 220), (460, 270),
            (420, 230), (420, 500), (180, 500), (180, 230), (140, 270), (80, 220)],
    "bottom": [(200, 60), (400, 60), (440, 560), (330, 560), (300, 220),
               (270, 560), (160, 560)],
    "outerwear": [(170, 90), (250, 70), (350, 70), (430, 90), (500, 160), (530, 480),
                  (470, 490), (440, 250), (440, 540), (160, 540), (160, 250),
                  (130, 490), (70, 480), (100, 160)],
}


def draw(category, colour):
    """Return a PIL image of a simple item in the given colour."""
    img = Image.new("RGB", (600, 600), "white")
    d = ImageDraw.Draw(img)
    fill = FILL[colour]
    if category in SHAPES:
        d.polygon(SHAPES[category], fill=fill, outline=OUTLINE, width=4)
        if category == "outerwear":  # zip line down the middle
            d.line((300, 75, 300, 540), fill=OUTLINE, width=4)
    elif category == "shoes":
        for x in (110, 320):
            d.rounded_rectangle((x, 300, x + 170, 400), radius=45, fill=fill, outline=OUTLINE, width=4)
            d.rounded_rectangle((x, 250, x + 80, 330), radius=30, fill=fill, outline=OUTLINE, width=4)
    elif category == "bag":
        d.arc((190, 90, 410, 330), 180, 360, fill=OUTLINE, width=14)       # handle
        d.rounded_rectangle((130, 210, 470, 500), radius=60, fill=fill, outline=OUTLINE, width=4)
        d.ellipse((285, 280, 315, 310), fill="#d4a94f")                     # clasp
    elif category == "accessory":  # sunglasses
        for x in (110, 330):
            d.rounded_rectangle((x, 240, x + 160, 350), radius=40, fill=fill, outline=OUTLINE, width=6)
        d.arc((270, 240, 330, 300), 200, 340, fill=OUTLINE, width=8)       # bridge
    elif category == "hair":  # long wavy hair, seen from the front
        d.ellipse((170, 60, 430, 330), fill=fill)
        for x in (170, 205, 345, 380):
            d.ellipse((x, 180, x + 60, 560), fill=fill)
        d.ellipse((230, 140, 370, 330), fill="white")                       # face gap
    return img


class FakeUpload:
    """Mimics Werkzeug's FileStorage: save_upload() only needs `.stream`."""
    def __init__(self, image):
        self.stream = io.BytesIO()
        image.save(self.stream, "JPEG")
        self.stream.seek(0)


ITEMS = [  # category, colour, warmth, style
    ("top", "navy", "warm", "casual"),
    ("top", "white", "light", "smart"),
    ("top", "grey", "light", "sporty"),
    ("top", "brown", "warm", "smart"),
    ("bottom", "blue", "warm", "casual"),
    ("bottom", "black", "light", "smart"),
    ("bottom", "grey", "light", "sporty"),
    ("outerwear", "beige", "warm", "smart"),
    ("outerwear", "black", "warm", "casual"),
    ("shoes", "white", "light", "sporty"),
    ("shoes", "brown", "warm", "smart"),
    ("shoes", "black", "warm", "casual"),
    ("bag", "brown", "any", "smart"),
    ("bag", "pink", "any", "casual"),
    ("accessory", "brown", "any", "casual"),
    ("accessory", "black", "any", "smart"),
    ("hair", "brown", "any", "casual"),
]


def reset():
    """Delete the demo items' image files and the demo database."""
    if config.DB_PATH.exists():
        for item in db.get_items():
            for name in (item["filename"], thumb_name(item["filename"])):
                (config.UPLOAD_DIR / name).unlink(missing_ok=True)
        config.DB_PATH.unlink()


if __name__ == "__main__":
    if "--reset" in sys.argv:
        reset()
    db.init_db()
    if db.get_items():
        sys.exit(f"{config.DB_PATH.name} already has items; use --reset to re-seed.")
    for category, colour, warmth, style in ITEMS:
        filename = save_upload(FakeUpload(draw(category, colour)))
        db.add_item(filename, category, colour, warmth, style)
    print(f"Seeded {len(ITEMS)} demo items into {config.DB_PATH}")
