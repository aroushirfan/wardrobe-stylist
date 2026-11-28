"""Prompt -> filters (keyword fallback, validation, LLM schema) and the style page."""
import re

import pytest

import db
import stylist


@pytest.mark.parametrize("prompt, warmth, style, colour", [
    ("cosy for a rainy day", ["warm"], [], []),
    ("smart but comfy", [], ["smart", "casual"], []),
    ("hot summer beach", ["light"], [], []),
    ("job interview, something in navy", [], ["smart"], ["navy"]),
    ("I feel a bit sad today", [], [], []),
])
def test_keyword_fallback(client, prompt, warmth, style, colour):
    f = stylist.keyword_filters(prompt)
    assert f["warmth"] == warmth
    assert sorted(f["style"]) == sorted(style)
    assert f["colour"] == colour


def test_hot_weather_hides_outerwear_panel(client):
    assert "outerwear" not in stylist.keyword_filters("hot sunny day")["categories"]
    assert "outerwear" in stylist.keyword_filters("rainy day")["categories"]


def test_clean_filters_drops_invented_values(client):
    """Even if the LLM answers with nonsense, only known tags survive."""
    raw = {"warmth": "warm", "style": ["boho", "smart", "smart"], "colour": ["neon"], "evil": 1}
    f = stylist.clean_filters(raw)
    assert f["warmth"] == ["warm"] and f["style"] == ["smart"] and f["colour"] == []
    assert "evil" not in f


def test_llm_schema_only_allows_known_values(client):
    schema = stylist.response_schema(stylist.tag_vocabulary())
    assert schema["properties"]["style"]["items"]["enum"] == ["casual", "smart", "sporty"]
    assert schema["additionalProperties"] is False


def test_no_api_key_falls_back_to_keywords(client):
    result = stylist.prompt_to_filters("cosy rainy day")
    assert result["source"] == "keywords"
    assert result["filters"]["warmth"] == ["warm"]


def test_any_weather_items_match_every_warmth(client, add_item):
    add_item(category="top", warmth="warm")
    add_item(category="bag", warmth="any")
    assert {i["category"] for i in db.get_items({"warmth": ["light"]})} == {"bag"}
    assert {i["category"] for i in db.get_items({"warmth": ["warm"]})} == {"top", "bag"}


def test_style_page_shows_only_matching_items(client, add_item):
    add_item(category="top", warmth="warm")     # id 1
    add_item(category="top", warmth="light")    # id 2
    add_item(category="bottom", warmth="warm")  # id 3
    html = client.get("/style?prompt=cosy+rainy+day").get_data(as_text=True)
    ids = sorted(int(i) for i in re.findall(r'data-item-id="(\d+)"', html))
    assert ids == [1, 3]
    assert "keyword match" in html
