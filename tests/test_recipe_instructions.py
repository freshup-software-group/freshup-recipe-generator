"""Tests for the instructions list on the recipe details page (#37)."""
import re

from app.extensions import db
from app.models import Recipe

# TheMealDB style: Windows line breaks, step numbers on their own lines,
# a blank line and an inline "3. " label.
MEALDB_TEXT = (
    "1\r\nFirst, pan fry the onion.\r\n2\r\nAdd a good amount of salt.\r\n"
    "\r\n3. Simmer for 10 minutes."
)


def add_recipe(instructions):
    recipe = Recipe(title="Onion soup", instructions=instructions)
    db.session.add(recipe)
    db.session.commit()
    return recipe.id


def instructions_section(client, recipe_id):
    """The HTML of the Instructions card only, so other lists on the page don't count."""
    page = client.get(f"/recipes/{recipe_id}").get_data(as_text=True)
    return page[page.index("<h2>Instructions</h2>"):]


def list_items(html):
    return [item.strip() for item in re.findall(r"<li>(.*?)</li>", html, re.DOTALL)]


def test_steps_render_as_one_list_item_each_in_order(client):
    section = instructions_section(client, add_recipe(MEALDB_TEXT))
    assert '<ol class="instructions">' in section
    assert list_items(section) == [
        "First, pan fry the onion.",
        "Add a good amount of salt.",
        "Simmer for 10 minutes.",
    ]


def test_no_bare_step_numbers_are_shown(client):
    section = instructions_section(client, add_recipe(MEALDB_TEXT))
    assert all(not re.fullmatch(r"\d+\.?", item) for item in list_items(section))
    assert "3. Simmer" not in section  # the inline label is gone too
    # Every number left in the card belongs to the step text ("10 minutes").
    text = re.sub(r"<[^>]+>", " ", section)
    assert re.findall(r"\d+", text) == ["10"]


def test_single_paragraph_is_one_step(client):
    section = instructions_section(client, add_recipe("Mix and bake for 20 minutes."))
    assert list_items(section) == ["Mix and bake for 20 minutes."]


def test_step_text_is_html_escaped(client):
    section = instructions_section(client, add_recipe("Heat <b>gently</b> & stir."))
    assert list_items(section) == ["Heat &lt;b&gt;gently&lt;/b&gt; &amp; stir."]


# Empty list: the page keeps its old fallback, a paragraph instead of a list.
def test_no_steps_keeps_the_fallback_text(client):
    section = instructions_section(client, add_recipe(""))
    assert "<ol" not in section
    assert '<p class="instructions">No instructions available.</p>' in section


def test_labels_only_shows_the_original_text_as_before(client):
    section = instructions_section(client, add_recipe("1\r\n2"))
    assert "<ol" not in section
    assert '<p class="instructions">1\r\n2</p>' in section
