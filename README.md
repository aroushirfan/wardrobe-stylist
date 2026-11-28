# ✿ Wardrobe Stylist

**A personal styling assistant for my own closet.** I photograph my clothes, type a mood or the weather ("cosy for a rainy day", "smart but comfy"), and an LLM narrows each category down to the pieces that fit. Then *I* do the styling: I pick one item per slot on an outfit board, try combinations, and save the looks I like.

It's deliberately **not** an auto-outfit generator. The AI filters, and the human pairs.

![Outfit board with a full look picked from AI-filtered panels](docs/screenshots/outfit-board.jpg)

| Saved outfits | Add an item |
|---|---|
| ![Saved outfits gallery](docs/screenshots/saved-outfits.png) | ![Add item form with tag pills](docs/screenshots/add-item.png) |

*(Screenshots use the drawn demo items from `scripts/seed_demo.py`.)*

---

## Features

- **Closet**: upload a photo, tag it with category, colour, weather and style. You can add your **own colour/style tags** (with a colour picker).
- **Automatic photo clean-up**: off-white product-photo backgrounds become pure white and the empty margins are cropped, so items fill the board. Transparent PNGs are flattened onto white.
- **Prompt → filters**: free text goes to an LLM, which returns structured filters. There's a keyword fallback when no LLM is reachable.
- **Filtered panels**: one panel per category (tops, bottoms, outerwear, shoes, bags, accessories, hair), showing only matching items.
- **Outfit board**: a flat-lay collage. Click an item to place it; × hides slots you don't want (e.g. no coat today); picks survive a new prompt.
- **Saved outfits** gallery, drawn as the same collage.
- Works on a phone browser, where the upload button can open the camera.

## How it works

```
 prompt ──► stylist.prompt_to_filters() ──► db.get_items(filters) ──► panels per category
              │  LLM (structured output)                                    │ click
              │  └─ fails? keyword fallback                                 ▼
              └─ clean_filters(): drop anything unknown               board.js (state + render)
                                                                            │ Save
                                                                            ▼
                                                     POST /save-outfit ─► validated ─► outfit table
```

### 1. Prompt → filters (`stylist.py`)
- The LLM is asked for **structured output**: a JSON schema whose fields are `enum`s of the wardrobe's actual tag vocabulary (built-in tags + the user's custom ones). The model *can't* answer "boho" unless "boho" exists.
- **Division of labour:** the model reads only the *mood* (`warmth`, `style`, `colour`). Which panels to show is a plain rule in code (`panels_for`, e.g. no outerwear when it's hot), so it's predictable and testable.
- **Never trust the output:** every answer, even schema-constrained, passes through `clean_filters()`, which keeps only known keys and values.
- **Always works:** no key, timeout or API error → `keyword_filters()`, a readable word → tag table. The UI shows whether "AI" or "keyword match" produced the result.
- **Provider-agnostic:** it uses the OpenAI-compatible API, so switching between Groq (default) and a local model (llama.cpp / Ollama) is a `.env` change.
- Prompts are capped at 300 characters (cost, and less room for prompt injection; the worst a prompt can do is pick different filters).

### 2. Data model (`db.py`, SQLite, plain SQL)

| table | columns | notes |
|---|---|---|
| `item` | id, filename, category, colour, warmth, style, created_at | `CHECK` constraints on category and warmth |
| `outfit` | id, name, item_ids (JSON list), created_at | an outfit is always read whole, so JSON beats a join table at this size |
| `custom_tag` | id, kind, value, swatch | the user's own colours/styles |

- **Two layers of validation:** the Flask routes give friendly errors, and the database refuses bad data anyway.
- **Migrations:** the schema version lives in SQLite's `PRAGMA user_version`; `init_db()` upgrades old databases on start-up (SQLite can't alter a `CHECK`, so it uses rename → create → copy). This is tested against a v1 database.
- **No N+1 queries:** the gallery loads the items for *all* outfits in one query.

### 3. Images (`images.py`)
- EXIF rotation is fixed (phone photos), and every upload is saved as two JPEGs: display (≤1000 px) and thumbnail (≤300 px).
- `clean_background()`: if the photo's edges show a light, even background, it white-balances that to pure 255 white, then crops to the item. A mask erosion step stops thin lines or specks from defeating the crop. Busy or dark backgrounds are left alone.
- On the board, CSS `mix-blend-mode: multiply` makes white disappear, so items look cut out without any ML.
- Random (`uuid`) filenames mean no overwrites and no path tricks.

### 4. The outfit board (`static/board.js`)
- **State + render:** `board = {slot: item | null}` and a `hidden` set are the only source of truth. Clicks change state, then `render()` redraws everything from it (the idea React is built on, in ~150 lines of vanilla JS).
- Card → slot mapping comes from `data-category` on each card; one delegated click listener handles the whole page.
- Slot positions live in CSS as percentages of a 3:4 canvas, so the live board and the gallery cards share the same layout rules.
- **Save** sends JSON to `/save-outfit`. The server re-checks that the ids exist, there's one item per slot, a top and a bottom are included, and the payload really is JSON (which also blocks plain cross-site form posts).

## Tech stack
Python 3 · Flask · SQLite (`sqlite3`) · Pillow · OpenAI-compatible LLM API (Groq) · Jinja2 · vanilla JS · CSS · pytest

## Run it locally (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env      # then paste your Groq key into .env (optional)
.\.venv\Scripts\python app.py    # open http://localhost:5000
```

No API key? The app still works using the keyword fallback. Get a free Groq key at <https://console.groq.com/keys>.

**Demo mode** (separate database with drawn items, your real closet untouched):

```powershell
$env:WARDROBE_DB = "demo.db"
.\.venv\Scripts\python scripts\seed_demo.py
.\.venv\Scripts\python app.py
```

**Other scripts:** `scripts\try_prompts.py "beach day"` tests prompt → filters in the terminal; `scripts\clean_uploads.py` runs the photo clean-up on older uploads (it backs them up first).

## Tests

```powershell
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest
```

40 tests, each with its own temporary database, and the real LLM is never called. They cover upload validation and image processing, keyword filters and LLM-output validation, the save-outfit checks (including `[true]` sneaking in as id 1, since `bool` is an `int` in Python), custom tags (including HTML-injection attempts), and upgrading an old database.

## Project structure

```
app.py          Flask routes (thin: validate, then call db / images / stylist)
stylist.py      prompt -> filters: LLM structured output + keyword fallback
db.py           SQLite schema, migrations, queries, tag vocabulary
images.py       upload pipeline: rotate, flatten, clean background, resize
config.py       built-in tag vocabulary and settings (single source of truth)
static/         board.js (outfit board), add_item.js (custom tags), style.css
templates/      Jinja2 pages + shared macros
scripts/        seed_demo, try_prompts, clean_uploads
tests/          pytest suite
```

## Design decisions
- **The AI narrows; the human chooses.** Auto-generated outfits feel random, while filtering keeps the fun part (styling) for the user.
- **Constrain the model, then validate anyway.** Enum schemas stop invented tags, and `clean_filters` means nothing downstream trusts raw model output.
- **Fixed vs. custom vocabulary:** category and weather stay fixed because the code depends on them (board slots, "no coat when hot"). Colour and style are open, so the user can add their own.
- **SQLite + local files:** perfect for one user, zero setup. Hosting would need a server that keeps files on disk and a login.

## Roadmap
- **Version B: an avatar.** Background removal (e.g. `rembg`) for true cut-outs, layered on a body. The board is already slot-based state + a swappable `render()`, and `images.save_upload` has a single place to add the cut-out step.
- "✨ Suggest a name" for outfits (LLM), weather API to pre-fill the prompt, outfit calendar.
- Login + hosting to use it from anywhere.
