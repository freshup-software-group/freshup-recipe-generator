import json
from pathlib import Path

import pytest

from app.themealdb import looks_vegetarian, map_category, parse_meal

SAMPLE_PATH = Path(__file__).parent / "data" / "themealdb_sample.json"


@pytest.fixture
def sample_meals():
    """Meals from the saved API sample, keyed by idMeal."""
    with SAMPLE_PATH.open(encoding="utf-8") as f:
        return {meal["idMeal"]: meal for meal in json.load(f)["meals"]}


def make_meal(ingredients):
    """Build a minimal API meal dict from a list of (ingredient, measure) slots."""
    meal = {"idMeal": "1", "strMeal": "Test meal", "strInstructions": "Cook it."}
    for slot, (name, measure) in enumerate(ingredients, start=1):
        meal[f"strIngredient{slot}"] = name
        meal[f"strMeasure{slot}"] = measure
    return meal


def test_parses_recipe_fields(sample_meals):
    recipe = parse_meal(sample_meals["53150"])
    assert recipe["external_id"] == "53150"
    assert recipe["title"] == "Padron peppers"
    assert recipe["instructions"].startswith("step 1")


def test_parses_cuisine_image_and_source(sample_meals):
    recipe = parse_meal(sample_meals["53150"])
    assert recipe["cuisine"] == "Spanish"
    assert recipe["image_url"] == (
        "https://www.themealdb.com/images/media/meals/0ljvc51763248075.jpg"
    )
    assert recipe["source_url"] == "https://www.bbcgoodfood.com/recipes/padron-peppers"


def test_null_source_becomes_none(sample_meals):
    # Bakewell tart has "strSource": null in the real API data.
    assert parse_meal(sample_meals["52767"])["source_url"] is None


@pytest.mark.parametrize("empty", ["", "   ", None])
def test_empty_optional_fields_become_none(empty):
    meal = make_meal([])
    meal.update(strArea=empty, strMealThumb=empty, strSource=empty)
    recipe = parse_meal(meal)
    assert (recipe["cuisine"], recipe["image_url"], recipe["source_url"]) == (None, None, None)


def test_missing_optional_keys_become_none():
    recipe = parse_meal(make_meal([]))  # no strArea / strMealThumb / strSource keys
    assert (recipe["cuisine"], recipe["image_url"], recipe["source_url"]) == (None, None, None)


def test_optional_fields_are_trimmed():
    meal = make_meal([])
    meal["strArea"] = "  Italian "
    assert parse_meal(meal)["cuisine"] == "Italian"


def test_name_without_comma_is_normalized_and_measure_kept(sample_meals):
    ingredients = parse_meal(sample_meals["52767"])["ingredients"]
    assert ("ground almonds", "ground almond", "125g/4½oz") in ingredients  # ½ = "½"


def test_name_with_comma_moves_note_into_quantity(sample_meals):
    ingredients = parse_meal(sample_meals["52767"])["ingredients"]
    assert ("free-range egg", "free-range egg", "1, beaten") in ingredients


def test_comma_note_with_empty_measure_becomes_quantity():
    recipe = parse_meal(make_meal([("Garlic, crushed", " ")]))
    assert recipe["ingredients"] == [("Garlic", "garlic", "crushed")]


def test_ingredient_name_keeps_original_case_before_the_comma():
    recipe = parse_meal(make_meal([("  Cherry Tomatoes , halved", "200g")]))
    assert recipe["ingredients"] == [("Cherry Tomatoes", "cherry tomato", "200g, halved")]


def test_ingredient_fields_match_model_column_names():
    [ingredient] = parse_meal(make_meal([("Eggs", "2")]))["ingredients"]
    assert ingredient.ingredient_name == "Eggs"
    assert ingredient.normalized_name == "egg"
    assert ingredient.quantity == "2"


def test_unused_slots_are_skipped(sample_meals):
    # Bakewell tart: slots 1-10 used, 11-15 are "" and 16-20 are null.
    assert len(parse_meal(sample_meals["52767"])["ingredients"]) == 10
    # Padron peppers: slots 3-20 have "" names and " " measures.
    assert len(parse_meal(sample_meals["53150"])["ingredients"]) == 2


def test_whitespace_only_and_null_names_are_skipped():
    meal = make_meal([("   ", "1 tsp"), (None, None), ("Salt", "Pinch")])
    assert parse_meal(meal)["ingredients"] == [("Salt", "salt", "Pinch")]


@pytest.mark.parametrize("category", ["Breakfast", "Dessert", "Starter", "Side"])
def test_meal_type_category_sets_meal_type(category):
    assert map_category(category) == {"meal_type": category.lower(), "diet_tags": []}


def test_vegetarian_category_is_main_with_vegetarian_tag():
    assert map_category("Vegetarian") == {"meal_type": "main", "diet_tags": ["vegetarian"]}


def test_vegan_category_is_main_and_also_tagged_vegetarian():
    assert map_category("Vegan") == {"meal_type": "main", "diet_tags": ["vegan", "vegetarian"]}


def test_diet_tags_are_a_fresh_list_each_call():
    map_category("Vegan")["diet_tags"].append("changed")
    assert map_category("Vegan")["diet_tags"] == ["vegan", "vegetarian"]


@pytest.mark.parametrize(
    "category", ["Beef", "Chicken", "Seafood", "Pork", "Lamb", "Goat", "Pasta"]
)
def test_protein_and_pasta_categories_are_main(category):
    assert map_category(category) == {"meal_type": "main", "diet_tags": []}


@pytest.mark.parametrize("category", ["  BEEF ", "chicken", "\tPasta\n", " sEaFoOd"])
def test_main_category_match_ignores_case_and_whitespace(category):
    assert map_category(category)["meal_type"] == "main"


@pytest.mark.parametrize("category", ["Vegetarian", "Vegan"])
def test_diet_categories_default_to_main_meal_type(category):
    assert map_category(category)["meal_type"] == "main"


def test_miscellaneous_category_still_has_no_meal_type():
    assert map_category("Miscellaneous")["meal_type"] is None


@pytest.mark.parametrize("category", ["Miscellaneous", "Unknown", "", None])
def test_other_category_sets_neither(category):
    assert map_category(category) == {"meal_type": None, "diet_tags": []}


def test_category_match_ignores_case_and_whitespace():
    assert map_category("  VEGAN ")["diet_tags"] == ["vegan", "vegetarian"]


def test_sample_meals_map_to_expected_categories(sample_meals):
    assert map_category(sample_meals["52767"]["strCategory"])["meal_type"] == "dessert"
    assert map_category(sample_meals["53150"]["strCategory"])["diet_tags"] == [
        "vegan", "vegetarian",
    ]


# looks_vegetarian(): the keyword rule for recipes outside the diet categories (#44).
DESSERT = ["plain flour", "butter", "caster sugar", "egg", "ground almond"]


def test_dessert_without_meat_or_fish_is_vegetarian():
    assert looks_vegetarian("Bakewell tart", DESSERT) is True


@pytest.mark.parametrize("name", [
    "beef", "chicken stock", "fish sauce", "anchovies", "prawns", "mincemeat",
    "frogs leg", "frozen seafood mix", "hamburger bun",
])
def test_meat_or_fish_ingredient_blocks_vegetarian(name):
    assert looks_vegetarian("Some dish", DESSERT + [name]) is False


def test_matches_whole_words_only():
    # "graham" contains "ham", but is not ham.
    assert looks_vegetarian("Cheesecake", DESSERT + ["graham cracker"]) is True


def test_codfish_is_blocked_as_its_own_word():
    # Whole-word matching means "cod" alone would not catch "codfish".
    assert looks_vegetarian("Deviled eggs", ["egg", "codfish bulljaw"]) is False


def test_accents_are_ignored():
    assert looks_vegetarian("Croquetas", ["milk", "jamón ibérico"]) is False


@pytest.mark.parametrize("title", ["Slow-cooked Cubano pork belly", "Sushi"])
def test_title_naming_meat_or_fish_blocks_vegetarian(title):
    assert looks_vegetarian(title, ["sushi rice", "cucumber", "salt"]) is False


def test_sushi_rice_ingredient_alone_does_not_block():
    assert looks_vegetarian("Rice pudding", ["sushi rice", "milk", "sugar"]) is True


def test_rennet_cheese_counts_as_vegetarian():
    # Decision (#44): parmesan, manchego, gruyere and similar are vegetarian.
    assert looks_vegetarian("Fettuccine Alfredo", ["fettuccine", "parmesan"]) is True


def test_goat_cheese_stays_non_vegetarian_known_case():
    # Known false negative: "goat" also matches goat cheese. Accepted (#44);
    # change this test only together with the keyword rule.
    assert looks_vegetarian("Three-cheese souffles", ["egg", "goats cheese"]) is False


def test_recipe_without_ingredients_is_not_vegetarian():
    assert looks_vegetarian("Mystery dish", []) is False
