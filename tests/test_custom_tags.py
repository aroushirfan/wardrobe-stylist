"""The user's own colour/style tags."""
import pytest

import db
import stylist


def test_custom_tags_are_normalised_and_saved(client, add_item):
    response = add_item(colour="  Dusty   ROSE ", colour_swatch="#C8A2C8", style="Boho")
    assert response.status_code == 302

    vocab = db.get_vocabulary()
    assert "dusty rose" in vocab["colour"] and "boho" in vocab["style"]
    assert vocab["swatches"]["dusty rose"] == "#c8a2c8"
    item = db.get_items()[0]
    assert (item["colour"], item["style"]) == ("dusty rose", "boho")


def test_reusing_a_custom_tag_does_not_duplicate_it(client, add_item):
    add_item(style="boho")
    add_item(style="boho")
    assert db.get_vocabulary()["style"].count("boho") == 1


@pytest.mark.parametrize("bad", ["<script>", "a" * 25, "123", "rose!", ""])
def test_invalid_custom_tags_are_rejected(client, add_item, bad):
    assert add_item(style=bad).status_code == 400
    assert db.get_items() == []


def test_bad_swatch_value_is_ignored(client, add_item):
    add_item(colour="teal", colour_swatch="red; background:url(x)")
    assert db.get_vocabulary()["swatches"]["teal"] == "#d9cfd2"  # neutral default


def test_custom_tags_appear_on_the_form(client, add_item):
    add_item(style="boho")
    html = client.get("/add").get_data(as_text=True)
    assert 'value="boho"' in html and "+ your own" in html


def test_filters_and_llm_schema_know_custom_tags(client, add_item):
    add_item(colour="dusty rose", style="boho")
    f = stylist.keyword_filters("boho picnic in dusty rose")
    assert f["style"] == ["boho"] and f["colour"] == ["dusty rose"]

    vocab = stylist.tag_vocabulary()
    assert "boho" in stylist.response_schema(vocab)["properties"]["style"]["items"]["enum"]
    assert "dusty rose" in stylist.system_prompt(vocab)
