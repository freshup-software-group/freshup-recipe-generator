"""Tests for GET /recipes/pantry, the pantry search page (UC-07, #2)."""
from urllib.parse import urlparse

import pytest

from app.extensions import db
from app.models import PantryItem, Recipe, RecipeIngredient, User
from app.recipes.routes import MAX_RESULTS
from app.recipes.search import EMPTY_PANTRY_MESSAGE, NO_MATCHES_MESSAGE

URL = "/recipes/pantry"


def add_recipe(title, *names):
    recipe = Recipe(
        title=title,
        instructions="Cook it.",
        ingredients=[RecipeIngredient(ingredient_name=n, normalized_name=n) for n in names],
    )
    db.session.add(recipe)
    return recipe


@pytest.fixture
def saved_recipes(app):
    recipes = [
        add_recipe("Omelette", "egg", "milk", "butter"),
        add_recipe("Boiled egg", "egg"),
        add_recipe("Plain rice", "rice"),
    ]
    db.session.commit()
    return {recipe.title: recipe.id for recipe in recipes}


def stock_pantry(*names):
    """Put normalized names in the pantry of logged_in_client's user."""
    user = User.query.filter_by(email="test@example.com").one()
    for name in names:
        db.session.add(PantryItem(user=user, ingredient_name=name.title(), normalized_name=name))
    db.session.commit()


def test_guest_is_redirected_to_login(client, saved_recipes):
    response = client.get(URL)
    assert response.status_code == 302
    location = urlparse(response.headers["Location"])
    assert location.path == "/auth/login"
    assert "next=" in location.query  # come back here after logging in


def test_guest_redirect_lands_on_the_login_page(client):
    response = client.get(URL, follow_redirects=True)
    assert response.status_code == 200
    assert "Please log in to access that page." in response.get_data(as_text=True)


def test_empty_pantry_shows_its_message(logged_in_client, saved_recipes):
    response = logged_in_client.get(URL)
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert EMPTY_PANTRY_MESSAGE in page
    assert "matching recipes" not in page
    assert "Omelette" not in page


def test_no_matches_shows_its_message(logged_in_client, saved_recipes):
    stock_pantry("chocolate")
    page = logged_in_client.get(URL).get_data(as_text=True)
    assert NO_MATCHES_MESSAGE in page
    assert EMPTY_PANTRY_MESSAGE not in page
    assert "matching recipes" not in page


def test_matches_show_ranked_results_with_view_recipe_links(logged_in_client, saved_recipes):
    stock_pantry("egg", "milk")
    page = logged_in_client.get(URL).get_data(as_text=True)
    assert "Showing 2 of 2 matching recipes" in page
    assert page.index("Boiled egg") < page.index("Omelette")  # best match first
    assert "Plain rice" not in page
    for title in ("Boiled egg", "Omelette"):
        assert f'href="/recipes/{saved_recipes[title]}">View recipe</a>' in page
    assert "<strong>Missing:</strong> butter" in page
    assert EMPTY_PANTRY_MESSAGE not in page
    assert NO_MATCHES_MESSAGE not in page


def test_shows_at_most_max_results_but_counts_all(logged_in_client, app):
    for number in range(MAX_RESULTS + 5):
        add_recipe(f"Egg dish {number:02d}", "egg")
    db.session.commit()
    stock_pantry("egg")
    page = logged_in_client.get(URL).get_data(as_text=True)
    assert f"Showing {MAX_RESULTS} of {MAX_RESULTS + 5} matching recipes" in page
    assert page.count("<h2>Egg dish") == MAX_RESULTS


# ---------- next-step links (UC-07 alternative flows) ----------

# Exact anchors, because the nav bar also links to /pantry/ and /recipes/.
ADD_TO_PANTRY_LINK = 'href="/pantry/">Add ingredients to my pantry</a>'
MANUAL_SEARCH_LINK = 'href="/recipes/">search recipes by typing ingredients</a>'


def test_empty_pantry_links_to_the_pantry_page(logged_in_client, saved_recipes):
    page = logged_in_client.get(URL).get_data(as_text=True)
    assert ADD_TO_PANTRY_LINK in page
    assert MANUAL_SEARCH_LINK not in page


def test_no_matches_links_to_pantry_and_manual_search(logged_in_client, saved_recipes):
    stock_pantry("chocolate")
    page = logged_in_client.get(URL).get_data(as_text=True)
    assert ADD_TO_PANTRY_LINK in page
    assert MANUAL_SEARCH_LINK in page


def test_results_page_has_no_next_step_links(logged_in_client, saved_recipes):
    stock_pantry("egg")
    page = logged_in_client.get(URL).get_data(as_text=True)
    assert ADD_TO_PANTRY_LINK not in page
    assert MANUAL_SEARCH_LINK not in page


def test_pantry_link_target_is_reachable(logged_in_client):
    assert logged_in_client.get("/pantry/").status_code == 200
