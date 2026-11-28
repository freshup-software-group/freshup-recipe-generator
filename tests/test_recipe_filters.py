# Tests for the recipe filters (UC-10, #13)
from types import SimpleNamespace

from app.recipes.service import filter_recipes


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
