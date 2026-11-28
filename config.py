"""
Single source of truth for the app's vocabulary and settings.

Every allowed tag value lives here. The add-item form, the database
validation and the LLM prompt all read from these lists, so
they can never drift apart and the LLM can't invent a value like
"boho" that no item could ever match.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
# WARDROBE_DB lets a demo run use its own database (see scripts/seed_demo.py).
DB_PATH = BASE_DIR / os.environ.get("WARDROBE_DB", "wardrobe.db")  # relative to the project
UPLOAD_DIR = BASE_DIR / "static" / "uploads"

# --- Tag vocabulary -------------------------------------------------------
# Order matters for CATEGORIES: it is the order the panels appear in.
# Where each one sits on the outfit board is decided in style.css.
CATEGORIES = ["top", "bottom", "outerwear", "shoes", "bag", "accessory", "hair"]
# Display names (plain "+s" breaks on "shoes" and "outerwear").
CATEGORY_LABELS = {"top": "Tops", "bottom": "Bottoms", "outerwear": "Outerwear",
                   "shoes": "Shoes", "bag": "Bags", "accessory": "Accessories",
                   "hair": "Hair"}
CATEGORY_ICONS = {"top": "👚", "bottom": "👖", "outerwear": "🧥", "shoes": "👟",
                  "bag": "👜", "accessory": "🕶️", "hair": "💇"}
# An outfit must have these; every other slot is optional.
REQUIRED_SLOTS = ["top", "bottom"]

# WARMTH is what a *prompt* can ask for (the LLM only ever answers these).
# An *item* can also be "any": a bag or a hairstyle suits every weather,
# so "any" items match whatever warmth the prompt asks for.
WARMTH = ["light", "warm"]
ITEM_WARMTH = WARMTH + ["any"]
STYLES = ["casual", "smart", "sporty"]
COLOURS = [
    "black", "white", "grey", "navy", "blue", "green",
    "red", "pink", "yellow", "brown", "beige", "multi",
]
# Swatch colours for the UI only (tag chips, colour picker).
COLOUR_SWATCHES = {
    "black": "#2b2326", "white": "#ffffff", "grey": "#a8a3a6", "navy": "#24305e",
    "blue": "#5b8bd0", "green": "#7fae7a", "red": "#c8324b", "pink": "#f4a6bf",
    "yellow": "#f6d365", "brown": "#7b4a32", "beige": "#e6d3b3",
    "multi": "conic-gradient(#f4a6bf, #f6d365, #7fae7a, #5b8bd0, #f4a6bf)",
}

# --- Image settings -------------------------------------------------------
# "display" size is kept as the item's main image (also what a future
# version-B cut-out would be made from); the thumbnail is used in grids.
DISPLAY_MAX_PX = 1000
THUMB_MAX_PX = 300
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # reject uploads over 10 MB
