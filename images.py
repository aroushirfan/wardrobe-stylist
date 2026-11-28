"""
Image handling with Pillow.

Phone photos are large (often 3-8 MB). For every upload we save two
small JPEGs instead of the original:

    <id>.jpg        "display" image, longest side <= DISPLAY_MAX_PX
    <id>_thumb.jpg  thumbnail for grids, longest side <= THUMB_MAX_PX

Filenames are random (uuid), never the user's own filename, so uploads
can't overwrite each other or smuggle in paths like "../../app.py".

Version B hook: background removal (e.g. `rembg`) would be one extra
step in save_upload(), producing a transparent PNG cut-out.
"""
import uuid

from PIL import Image, ImageChops, ImageFilter, ImageOps, UnidentifiedImageError

from config import DISPLAY_MAX_PX, THUMB_MAX_PX, UPLOAD_DIR


class InvalidImage(ValueError):
    """Raised when an upload isn't a readable image."""


def thumb_name(filename):
    """'abc.jpg' -> 'abc_thumb.jpg' (the thumbnail's name is derived, not stored)."""
    stem, _, ext = filename.rpartition(".")
    return f"{stem}_thumb.{ext}"


def save_upload(file_storage):
    """
    Validate, resize and save an uploaded photo. Returns the stored filename.

    `file_storage` is the Werkzeug object from `request.files[...]`.
    """
    try:
        image = Image.open(file_storage.stream)
        image.load()  # force a full decode so broken files fail here
    except (UnidentifiedImageError, OSError) as err:
        raise InvalidImage("That file isn't a readable image.") from err

    # Phones store rotation as EXIF metadata; apply it so photos aren't sideways.
    image = ImageOps.exif_transpose(image)
    image = flatten_on_white(image)
    image = clean_background(image)

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.jpg"
    save_sizes(image, filename)
    return filename


def save_sizes(image, filename):
    """Save the display image and its thumbnail as JPEGs."""
    # thumbnail() shrinks in place and keeps the aspect ratio (never enlarges).
    display = image.copy()
    display.thumbnail((DISPLAY_MAX_PX, DISPLAY_MAX_PX))
    display.save(UPLOAD_DIR / filename, "JPEG", quality=85, optimize=True)

    thumb = image.copy()
    thumb.thumbnail((THUMB_MAX_PX, THUMB_MAX_PX))
    thumb.save(UPLOAD_DIR / thumb_name(filename), "JPEG", quality=80, optimize=True)


def flatten_on_white(image):
    """
    JPEG has no transparency. A plain convert("RGB") turns transparent
    pixels BLACK, so paste images with an alpha channel onto white instead
    (a cut-out PNG then stays a clean cut-out on white).
    """
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


# --- Background clean-up --------------------------------------------------
# Product photos usually sit on an off-white/grey background with lots of
# empty space around the item. On the outfit board (which blends with
# CSS "multiply") that shows as a faint box, and the item looks small.
#
# Fix, in two steps, only when the background is light and even:
#   1. white-balance: scale each colour channel so the background becomes
#      pure white (255), which "multiply" makes invisible;
#   2. trim: crop to the pixels that differ from white, plus a small margin.
# Busy or dark backgrounds (e.g. a photo of a person) are left untouched.

LIGHT_MIN = 190        # background must be at least this bright on every channel
EVEN_SHARE = 0.6       # ...and this share of edge pixels must be close to it
CLOSE = 24             # "close to the background" = within this on every channel
CONTENT_DIFF = 18      # a pixel this far from white counts as part of the item
MARGIN = 0.03          # keep 3% padding around the trimmed item


def _edge_pixels(image, step=4):
    """Sample pixels along all four edges of the image."""
    w, h = image.size
    px = image.load()
    edges = [px[x, 0] for x in range(0, w, step)] + [px[x, h - 1] for x in range(0, w, step)]
    edges += [px[0, y] for y in range(0, h, step)] + [px[w - 1, y] for y in range(0, h, step)]
    return edges


def clean_background(image):
    """White-balance a light, even background to pure white and trim margins."""
    edges = _edge_pixels(image)
    # Median per channel: robust against a few item pixels touching the edge.
    bg = tuple(sorted(p[c] for p in edges)[len(edges) // 2] for c in range(3))
    close = sum(all(abs(p[c] - bg[c]) <= CLOSE for c in range(3)) for p in edges)
    if min(bg) < LIGHT_MIN or close / len(edges) < EVEN_SHARE:
        return image  # not a plain light background: leave the photo alone

    # 1. White-balance: e.g. a background of 231 becomes 255 (x 1.10).
    bands = [band.point(lambda v, s=255 / level: min(255, round(v * s)))
             for band, level in zip(image.split(), bg)]
    image = Image.merge("RGB", bands)

    # 2. Trim: everything noticeably darker than white is "item".
    white = Image.new("RGB", image.size, "white")
    mask = ImageChops.difference(image, white).convert("L").point(
        lambda v: 255 if v > CONTENT_DIFF else 0)
    # Erode the mask: thin lines and specks (a border, JPEG noise, a
    # watermark dot) would otherwise stretch the crop box to the edges.
    mask = mask.filter(ImageFilter.MinFilter(7))
    box = mask.getbbox()
    if not box:
        return image  # blank image; nothing to trim to
    pad = round(max(image.size) * MARGIN)
    left, top, right, bottom = box
    return image.crop((max(0, left - pad), max(0, top - pad),
                       min(image.width, right + pad), min(image.height, bottom + pad)))
