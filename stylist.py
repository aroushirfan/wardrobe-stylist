"""
Prompt -> filters: the "styling assistant" part of the app.

The user types something like "cosy for a rainy day". We turn it into
structured filters that db.get_items() understands:

    {
      "warmth":     ["warm"],
      "style":      ["casual"],
      "colour":     [],          # empty list = "any colour"
      "categories": ["top", "bottom", "outerwear", ...],  # which panels to show
    }

Two ways to get there:
1. LLM with *structured output*: we send a JSON schema whose fields are
   enums of the wardrobe's vocabulary (built-in tags + the user's own),
   so the model can only answer with values that exist in the database.
2. Keyword fallback: a readable lookup table. Used when there's no API
   key, the API errors, or it times out, so the app always works.

Division of labour: the model only reads the *mood* (warmth, style,
colour). Which panels to show is a plain rule in code (panels_for), so
it's predictable and testable, not something the model can get wrong.

Whatever comes back (even from the LLM) goes through clean_filters(),
so the rest of the app never trusts raw model output.

The vocabulary is read from the database on every call (db.get_vocabulary),
so a custom tag like "boho" works in the next prompt without a restart.

Provider: any OpenAI-compatible API, chosen in .env (Groq by default;
a local llama.cpp / Ollama server works by changing LLM_BASE_URL).
"""
import json
import os

import db
from config import CATEGORIES, WARMTH


def tag_vocabulary():
    """What a prompt may filter on: {"warmth": [...], "style": [...], "colour": [...]}."""
    vocab = db.get_vocabulary()
    # Prompts only ask for light/warm; "any" is an *item* tag, not a filter.
    return {"warmth": list(WARMTH), "style": vocab["style"], "colour": vocab["colour"]}


# --- Shared rules ---------------------------------------------------------

def clean_filters(raw, vocab=None):
    """Keep only known keys and allowed values (in vocabulary order, no duplicates)."""
    vocab = vocab or tag_vocabulary()
    cleaned = {}
    for key, allowed in vocab.items():
        values = raw.get(key) or []
        if isinstance(values, str):  # tolerate "warm" instead of ["warm"]
            values = [values]
        cleaned[key] = [v for v in allowed if v in values]
    cleaned["categories"] = panels_for(cleaned)
    return cleaned


def panels_for(filters):
    """Which category panels to show. Only rule: no coats when it's clearly hot."""
    if filters["warmth"] == ["light"]:
        return [c for c in CATEGORIES if c != "outerwear"]
    return list(CATEGORIES)


def describe(filters):
    """Human-readable summary of filters, e.g. 'Showing warm · casual.'"""
    parts = filters["warmth"] + filters["style"] + filters["colour"]
    return "Showing " + (" · ".join(parts) if parts else "everything") + "."


# --- 1. Keyword fallback --------------------------------------------------
# Each rule: if any of these words appears in the prompt, add (key, value).
# Deliberately simple and easy to read; the LLM handles the nuance.
KEYWORD_RULES = [
    (["rain", "rainy", "cold", "chilly", "cosy", "cozy", "winter", "snow",
      "freezing", "autumn", "windy"],                       "warmth", "warm"),
    (["hot", "summer", "sunny", "heat", "beach", "spring"], "warmth", "light"),
    (["gym", "sport", "sporty", "run", "running", "workout", "hike",
      "hiking", "training", "yoga"],                        "style", "sporty"),
    (["smart", "office", "work", "interview", "meeting", "formal",
      "dinner", "date", "presentation", "wedding"],         "style", "smart"),
    (["casual", "comfy", "comfortable", "relaxed", "chill", "weekend",
      "lazy", "home", "errands"],                           "style", "casual"),
]


def keyword_filters(prompt):
    """Map words in the prompt to filters using KEYWORD_RULES."""
    vocab = tag_vocabulary()
    text = " " + " ".join(prompt.lower().replace(",", " ").replace(".", " ").split()) + " "
    words = set(text.split())
    raw = {"warmth": [], "style": []}
    for keywords, key, value in KEYWORD_RULES:
        if words & set(keywords):  # any overlap between the two sets
            raw[key].append(value)
    # Tag names (built-in or custom, even two words like "dusty rose") are
    # matched directly if they appear in the prompt as whole words.
    raw["colour"] = [c for c in vocab["colour"] if f" {c} " in text]
    raw["style"] += [s for s in vocab["style"] if f" {s} " in text]
    return clean_filters(raw, vocab)


# --- 2. LLM (any OpenAI-compatible API) -----------------------------------

def _enum_list(values, max_items):
    """Schema for 'a short list of these values'. maxItems stops repetition loops."""
    return {"type": "array", "maxItems": max_items,
            "items": {"type": "string", "enum": values}}


def response_schema(vocab):
    """JSON schema for the model's answer, built from the current vocabulary."""
    return {
        "type": "object",
        "properties": {
            "warmth": _enum_list(vocab["warmth"], 1),
            "style": _enum_list(vocab["style"], 2),
            "colour": _enum_list(vocab["colour"], 3),
            "explanation": {"type": "string"},
        },
        "required": ["warmth", "style", "colour", "explanation"],
        "additionalProperties": False,
    }


def system_prompt(vocab):
    """Instructions for the model, listing the current vocabulary."""
    return f"""You help a person choose clothes from their own wardrobe.
Turn their request (a mood, the weather, an occasion or a style) into filters.
Reply with JSON only, matching this shape:
{{"warmth": [...], "style": [...], "colour": [...], "explanation": "..."}}

Rules:
- warmth: at most one of {vocab["warmth"]}. "warm" for cold/rainy/cosy, "light" for hot/sunny.
- style: up to two of {vocab["style"]}. "smart but comfy" -> ["smart", "casual"].
  Pick a style only if it clearly fits the request.
- colour: only colours the person explicitly asks for, from {vocab["colour"]}.
- explanation: one short, friendly sentence saying how you read the request.
- Use an empty list when the request doesn't say. Empty means "any": prefer it over guessing."""


def llm_filters(prompt):
    """
    Ask the LLM for filters. Returns (filters, explanation).
    Raises on any problem (no key, network, bad JSON); the caller falls back.
    """
    api_key = os.environ.get("LLM_API_KEY")
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set")

    from openai import OpenAI  # imported here so the app starts without it

    client = OpenAI(
        api_key=api_key,
        base_url=os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
        timeout=15,      # seconds; then we fall back to keywords
        max_retries=1,
    )
    vocab = tag_vocabulary()
    messages = [{"role": "system", "content": system_prompt(vocab)},
                {"role": "user", "content": prompt}]
    model = os.environ.get("LLM_MODEL", "openai/gpt-oss-20b")

    # Strict JSON-schema output where the model supports it; some models
    # only offer plain "JSON mode", so retry with that. Either way the
    # answer is validated by clean_filters() below.
    try:
        response = client.chat.completions.create(
            model=model, messages=messages, temperature=0,
            response_format={"type": "json_schema", "json_schema": {
                "name": "outfit_filters", "schema": response_schema(vocab)}},
        )
    except Exception as err:
        if getattr(err, "status_code", None) != 400:
            raise  # network/auth problems: let the caller fall back
        response = client.chat.completions.create(
            model=model, messages=messages, temperature=0,
            response_format={"type": "json_object"},
        )

    data = json.loads(response.choices[0].message.content)
    return clean_filters(data, vocab), str(data.get("explanation", "")).strip()


# --- Public entry point ---------------------------------------------------

def prompt_to_filters(prompt):
    """
    Turn a free-text prompt into filters. Never raises.

    Returns {"filters": {...}, "explanation": str, "source": "llm" | "keywords" | "none"}.
    """
    prompt = (prompt or "").strip()[:300]  # cap length: cost + prompt-injection surface
    if not prompt:
        return {"filters": clean_filters({}), "explanation": "Showing everything.",
                "source": "none"}

    try:
        filters, explanation = llm_filters(prompt)
        return {"filters": filters, "explanation": explanation or describe(filters),
                "source": "llm"}
    except Exception as err:  # any LLM failure -> keyword fallback
        print(f"[stylist] LLM unavailable ({type(err).__name__}: {err}); using keywords")
        filters = keyword_filters(prompt)
        return {"filters": filters, "explanation": describe(filters),
                "source": "keywords"}
