"""
Run the background clean-up (white-balance + trim) on items uploaded
before it existed. New uploads are cleaned automatically.

    python scripts/clean_uploads.py                 # real wardrobe.db
    $env:WARDROBE_DB = "demo.db"; python scripts/clean_uploads.py

Copies of the current images go to backups/uploads-<timestamp>/ first.
Running it twice is harmless: an already-clean image barely changes.
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image

import config
import db
from images import clean_background, save_sizes, thumb_name

backup_dir = config.BASE_DIR / "backups" / f"uploads-{datetime.now():%Y%m%d-%H%M%S}"
backup_dir.mkdir(parents=True)

for item in db.get_items():
    path = config.UPLOAD_DIR / item["filename"]
    if not path.exists():
        print(f"skip #{item['id']}: file missing")
        continue
    for name in (item["filename"], thumb_name(item["filename"])):
        if (config.UPLOAD_DIR / name).exists():
            shutil.copy2(config.UPLOAD_DIR / name, backup_dir / name)

    with Image.open(path) as image:
        before = image.size
        cleaned = clean_background(image.convert("RGB"))
    save_sizes(cleaned, item["filename"])  # overwrite in place: same filename
    print(f"#{item['id']:<3} {item['category']:<10} {before} -> {cleaned.size}")

print(f"Done. Originals backed up in {backup_dir}")
