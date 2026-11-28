"""
Flask app: the routes are thin. They validate input and call db.py / images.py.

Routes so far:
    /         -> redirects to /style
    /add      GET: the add-item form, POST: save photo + tags
    /closet   all items grouped by category
    /style    prompt box + filtered panels + outfit board (board.js)
    /save-outfit             POST JSON from board.js -> saves an outfit
    /outfits                 saved-outfits gallery
    /outfits/<id>/delete     POST: remove one saved outfit
"""
import os
import re

from dotenv import load_dotenv
from flask import Flask, flash, jsonify, redirect, render_template, request, url_for

import db
import stylist
from config import (CATEGORIES, CATEGORY_ICONS, CATEGORY_LABELS, ITEM_WARMTH,
                    MAX_UPLOAD_BYTES, REQUIRED_SLOTS)
from images import InvalidImage, save_upload, thumb_name

load_dotenv()  # reads .env into os.environ (no-op if .env is missing)

app = Flask(__name__)
# The secret key signs the session cookie used by flash() messages.
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "dev-only-not-secret")
# Flask rejects bigger request bodies with 413 before our code runs.
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES

db.init_db()

# Lets templates write {{ item.filename | thumb }} to get the thumbnail name.
app.add_template_filter(thumb_name, "thumb")


@app.context_processor
def inject_vocabulary():
    """Make the tag lists (built-in + custom) available in every template."""
    vocab = db.get_vocabulary()
    return {"CATEGORIES": CATEGORIES, "LABELS": CATEGORY_LABELS, "ICONS": CATEGORY_ICONS,
            "COLOURS": vocab["colour"], "SWATCHES": vocab["swatches"],
            "WARMTH": ITEM_WARMTH, "STYLES": vocab["style"], "REQUIRED_SLOTS": REQUIRED_SLOTS}


# A custom tag: lowercase letters, spaces or hyphens, 1-20 characters.
# Kept strict so tags stay tidy and safe to show anywhere (and to send to the LLM).
CUSTOM_TAG = re.compile(r"[a-z][a-z -]{0,19}")
HEX_COLOUR = re.compile(r"#[0-9a-f]{6}")


def normalize_tag(text):
    """'  Dusty   ROSE ' -> 'dusty rose'"""
    return " ".join(str(text or "").lower().split())


def check_tag(field, value, allowed, errors):
    """
    Accept a known tag, or a new one that looks like a valid custom tag.
    Returns True if `value` is new (so the caller should remember it).
    """
    if value in allowed:
        return False
    if CUSTOM_TAG.fullmatch(value):
        return True
    errors.append(f"Please pick a {field} (custom tags: letters, spaces or - , max 20).")
    return False


@app.route("/")
def index():
    return redirect(url_for("style"))


@app.route("/add", methods=["GET", "POST"])
def add_item():
    if request.method == "GET":
        return render_template("add_item.html")

    form = request.form
    photo = request.files.get("photo")
    vocab = db.get_vocabulary()

    # Validate every tag. Category and warmth must be built-in values
    # (the database CHECK constraints would catch this too, but a clear
    # message is friendlier than a crash). Colour and style may be new
    # custom tags, which are remembered once the item is saved.
    errors = []
    if not photo or not photo.filename:
        errors.append("Please choose a photo.")
    for field, allowed in [("category", CATEGORIES), ("warmth", ITEM_WARMTH)]:
        if form.get(field) not in allowed:
            errors.append(f"Please pick a {field}.")
    colour, style = normalize_tag(form.get("colour")), normalize_tag(form.get("style"))
    new_colour = check_tag("colour", colour, vocab["colour"], errors)
    new_style = check_tag("style", style, vocab["style"], errors)
    swatch = form.get("colour_swatch", "").lower()
    if not HEX_COLOUR.fullmatch(swatch):
        swatch = None  # no (valid) picker value: the UI shows a neutral swatch

    if not errors:
        try:
            filename = save_upload(photo)
        except InvalidImage as err:
            errors.append(str(err))

    if errors:
        for message in errors:
            flash(message, "error")
        # Re-render with what the user already chose so they don't start over.
        return render_template("add_item.html", chosen=form), 400

    if new_colour:
        db.add_custom_tag("colour", colour, swatch)
    if new_style:
        db.add_custom_tag("style", style)
    db.add_item(filename, form["category"], colour, form["warmth"], style)
    flash(f"Added a {colour} {form['category']}.", "success")
    return redirect(url_for("add_item"))  # Post/Redirect/Get: refresh won't resubmit


@app.route("/closet")
def closet():
    items_by_category = db.group_by_category(db.get_items())
    return render_template("closet.html", items_by_category=items_by_category)


@app.route("/style")
def style():
    """
    The main page. Flow:
        prompt text -> stylist.prompt_to_filters() -> db.get_items(filters)
        -> group by category -> one panel per kept category.
    """
    prompt = request.args.get("prompt", "").strip()
    if prompt:
        result = stylist.prompt_to_filters(prompt)
    else:  # no prompt yet: show the whole wardrobe
        result = {"filters": stylist.clean_filters({}), "explanation": "", "source": "none"}

    f = result["filters"]
    items = db.get_items({
        "category": f["categories"],
        "warmth": f["warmth"],
        "style": f["style"],
        "colour": f["colour"],
    })
    grouped = db.group_by_category(items)
    # Only the categories the filters kept become panels (e.g. no outerwear at the beach).
    panels = {category: grouped[category] for category in f["categories"]}

    return render_template("style.html", prompt=prompt, result=result, panels=panels)


@app.route("/save-outfit", methods=["POST"])
def save_outfit():
    """
    JSON API called by board.js:  {"name": "Rainy Monday", "item_ids": [3, 7]}
    Replies {"ok": true, "id": 5} or {"ok": false, "error": "..."} with a 400.

    The browser is never trusted: we re-check that the ids exist, that
    there's at most one item per slot, and that a top and bottom are included.
    Requiring JSON also blocks plain cross-site form posts.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(ok=False, error="Expected JSON."), 400

    name = str(data.get("name", "")).strip()[:60]
    raw_ids = data.get("item_ids")
    if not name:
        return jsonify(ok=False, error="Give the outfit a name."), 400
    # (bool is a subclass of int in Python, so exclude it explicitly: [true] is not [1])
    if not isinstance(raw_ids, list) or not all(
            isinstance(i, int) and not isinstance(i, bool) for i in raw_ids):
        return jsonify(ok=False, error="Invalid items."), 400

    items = db.get_items_by_ids(set(raw_ids))
    if len(items) != len(set(raw_ids)):
        return jsonify(ok=False, error="Some items no longer exist."), 400

    categories = [item["category"] for item in items.values()]
    if len(categories) != len(set(categories)):
        return jsonify(ok=False, error="Only one item per slot."), 400
    if not all(slot in categories for slot in REQUIRED_SLOTS):
        return jsonify(ok=False, error="Pick at least a top and a bottom."), 400

    outfit_id = db.add_outfit(name, sorted(items))
    return jsonify(ok=True, id=outfit_id)


@app.route("/outfits")
def outfits():
    return render_template("outfits.html", outfits=db.get_outfits())


@app.route("/outfits/<int:outfit_id>/delete", methods=["POST"])
def delete_outfit(outfit_id):
    db.delete_outfit(outfit_id)
    flash("Outfit deleted.", "success")
    return redirect(url_for("outfits"))


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
