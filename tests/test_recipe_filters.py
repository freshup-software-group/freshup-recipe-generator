# Tests for the recipe filters (UC-10, #13)
from types import SimpleNamespace

from app.extensions import db
from app.models import Recipe, RecipeIngredient
from app.recipes.service import filter_recipes, search_recipes


# Make a simple recipe-like object for the tests
def make_recipe(title, meal_type="", diet_tags=""):
    return SimpleNamespace(title=title, meal_type=meal_type,
                           diet_tags=diet_tags)


RECIPES = [
    make_recipe("Pancakes", "breakfast", "vegetarian"),
    make_recipe("Brownies", "dessert", "vegan,vegetarian"),
    make_recipe("Steak", "main", ""),
]


def titles(recipes):
    return [recipe.title for recipe in recipes]


# No filters keeps every recipe
def test_no_filters_keeps_all():
    assert titles(filter_recipes(RECIPES)) == ["Pancakes", "Brownies", "Steak"]


# Meal type keeps only matching recipes, ignoring case
def test_meal_type_filter():
    result = filter_recipes(RECIPES, {"meal_type": "Dessert"})
    assert titles(result) == ["Brownies"]


# Diet keeps recipes that have that tag
def test_diet_filter():
    result = filter_recipes(RECIPES, {"diet": "vegetarian"})
    assert titles(result) == ["Pancakes", "Brownies"]


# Both filters must match together
def test_meal_type_and_diet_together():
    result = filter_recipes(RECIPES, {"meal_type": "breakfast", "diet": "vegan"})
    assert titles(result) == []


# Empty choices act like no filter
def test_empty_choices_keep_all():
    result = filter_recipes(RECIPES, {"meal_type": "", "diet": ""})
    assert len(result) == 3


# Save a recipe with one ingredient (egg) in the test database
def add_db_recipe(title, meal_type):
    recipe = Recipe(title=title, meal_type=meal_type, instructions="Cook it.",
                    ingredients=[RecipeIngredient(ingredient_name="egg",
                                                  normalized_name="egg")])
    db.session.add(recipe)
    db.session.commit()
    return recipe


# Search without filters works exactly as before
def test_search_without_filters_returns_all(client):
    add_db_recipe("Egg muffin", "breakfast")
    add_db_recipe("Egg custard", "dessert")
    assert len(search_recipes("egg")) == 2


# Search with a meal type keeps only matching recipes
def test_search_with_meal_type_filter(client):
    add_db_recipe("Egg muffin", "breakfast")
    add_db_recipe("Egg custard", "dessert")
    results = search_recipes("egg", {"meal_type": "dessert"})
    assert [result.title for result in results] == ["Egg custard"]


# The search page applies the meal type from the URL
def test_search_page_applies_meal_type(client):
    add_db_recipe("Egg muffin", "breakfast")
    add_db_recipe("Egg custard", "dessert")
    response = client.get("/recipes/?ingredients=egg&meal_type=dessert")
    assert response.status_code == 200
    assert b"Egg custard" in response.data
    assert b"Egg muffin" not in response.data


# The dropdowns keep the chosen values after searching
def test_dropdowns_keep_choice(client):
    add_db_recipe("Egg custard", "dessert")
    response = client.get("/recipes/?ingredients=egg&meal_type=dessert")
    assert b'value="dessert" selected' in response.data


# When filters remove everything, say so and offer to clear them
def test_no_results_because_of_filters(client):
    add_db_recipe("Egg muffin", "breakfast")
    response = client.get("/recipes/?ingredients=egg&meal_type=dessert")
    assert b"No recipes match these filters" in response.data
    assert b"Clear filters" in response.data
