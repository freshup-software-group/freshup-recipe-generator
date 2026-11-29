"""Turn TheMealDB API data (https://www.themealdb.com) into Freshup recipe data."""
import json
import re
import string
import unicodedata
from typing import NamedTuple
from urllib.request import Request, urlopen

from app.common.ingredients import normalize_ingredient

# Official API, free test key "1" (educational use). One request per first letter.
SEARCH_URL = "https://www.themealdb.com/api/json/v1/1/search.php?f={letter}"
REQUEST_TIMEOUT_SECONDS = 10
# Generic client name; urllib's default "Python-urllib/x.y" is blocked by some servers.
USER_AGENT = "recipe-loader/1.0"

# TheMealDB stores ingredients in numbered slots strIngredient1..20 / strMeasure1..20.
MAX_INGREDIENT_SLOTS = 20

# TheMealDB has one strCategory per meal. Most categories give a meal type, the
# diet categories give a meal type and diet tags; the rest (Miscellaneous,
# unknown names) map to neither.
MAIN_DISH_CATEGORIES = {"beef", "chicken", "seafood", "pork", "lamb", "goat", "pasta"}
# Assumption (#44): a Vegetarian or Vegan meal has no category left to say what
# kind of dish it is, and most of them are main dishes, so they default to
# "main". Without a meal type, every meal type + diet filter found nothing.
DIET_CATEGORIES_MEAL_TYPE = "main"
MEAL_TYPE_BY_CATEGORY = {
    "breakfast": "breakfast",
    "dessert": "dessert",
    "starter": "starter",
    "side": "side",
    **{category: "main" for category in MAIN_DISH_CATEGORIES},
    "vegetarian": DIET_CATEGORIES_MEAL_TYPE,
    "vegan": DIET_CATEGORIES_MEAL_TYPE,
}
# Vegan food is also vegetarian, so a "vegetarian" filter must find vegan recipes.
DIET_TAGS_BY_CATEGORY = {
    "vegetarian": ["vegetarian"],
    "vegan": ["vegan", "vegetarian"],
}

# Recipes outside the Vegetarian/Vegan categories are tagged vegetarian when no
# ingredient name and not the title contains one of these words (#44). It is a
# keyword heuristic, decided as follows:
# - cheeses usually made with animal rennet (parmesan, manchego, gruyere) count
#   as vegetarian; mincemeat (traditionally made with suet) does not;
# - TheMealDB sometimes leaves the meat out of the ingredients ("Cubano pork
#   belly"), so the title is checked too;
# - "goat" also matches goat cheese, so those recipes stay non-vegetarian.
MEAT_WORDS = (
    "beef", "steak", "veal", "brisket", "sirloin", "oxtail", "mince", "meat",
    "mincemeat", "pork", "bacon", "ham", "gammon", "pancetta", "prosciutto",
    "chorizo", "salami", "pepperoni", "sausage", "lamb", "mutton", "goat",
    "chicken", "turkey", "duck", "goose", "venison", "rabbit", "liver",
    "kidney", "rib", "lard", "suet", "gelatine", "gelatin", "bone",
    "meatball", "burger", "hamburger", "frankfurter", "hotdog", "kielbasa",
    "bratwurst", "merguez", "mortadella", "guanciale", "lardon", "speck",
    "jamon", "nduja", "haggis", "tripe", "tongue", "sweetbread", "giblet",
    "pheasant", "pigeon", "quail", "partridge", "grouse", "biltong", "spam",
)
# Fish, seafood and other animals eaten like them (frog).
FISH_WORDS = (
    "fish", "codfish", "saltfish", "monkfish", "salmon", "tuna", "cod",
    "haddock", "mackerel", "sardine", "anchovy", "anchovie", "herring",
    "trout", "tilapia", "bass", "halibut", "plaice", "kipper", "barramundi",
    "pilchard", "eel", "roe", "caviar", "whitebait", "swordfish", "snapper",
    "pollock", "bream", "seafood", "prawn", "shrimp", "crab", "lobster",
    "langoustine", "crayfish", "mussel", "clam", "cockle", "oyster",
    "scallop", "conch", "squid", "octopus", "calamari", "frog",
)
# Words checked in the title only: "sushi rice" is an ingredient, not fish.
TITLE_ONLY_WORDS = ("sushi",)


def _word_regex(words):
    """Match any of words as a whole word, with an optional plural s/es."""
    alternatives = "|".join(map(re.escape, words))
    return re.compile(rf"\b(?:{alternatives})(?:s|es)?\b")


NOT_VEGETARIAN_RE = _word_regex(MEAT_WORDS + FISH_WORDS)
TITLE_NOT_VEGETARIAN_RE = _word_regex(MEAT_WORDS + FISH_WORDS + TITLE_ONLY_WORDS)


def _fold(text):
    """Lowercase text and strip accents, so "Jamón" compares as "jamon"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def looks_vegetarian(title, ingredient_names):
    """Return True if a recipe has ingredients and none of them, nor the title,
    names meat or fish. A recipe without ingredients is not tagged."""
    if not ingredient_names:
        return False
    if TITLE_NOT_VEGETARIAN_RE.search(_fold(title or "")):
        return False
    return not any(NOT_VEGETARIAN_RE.search(_fold(name)) for name in ingredient_names)


def _clean(value):
    """Return value trimmed, treating None (JSON null) as an empty string."""
    return (value or "").strip()


def _optional(value):
    """Return value trimmed, or None if it is null, empty or only whitespace."""
    return _clean(value) or None


class ParsedIngredient(NamedTuple):
    """One recipe ingredient; field names match the RecipeIngredient columns."""

    ingredient_name: str  # as written by TheMealDB, before any comma
    normalized_name: str  # normalize_ingredient(ingredient_name), used for matching
    quantity: str         # measure plus any comma note, "" if neither


def _parse_ingredient(raw_name, raw_measure):
    """Return a ParsedIngredient for one slot, or None if the slot is unused.

    A note after the first comma ("egg, beaten") is moved into the quantity
    text ("1, beaten") so the name matches the pantry but nothing is lost.
    """
    name_part, _, note = _clean(raw_name).partition(",")
    ingredient_name = name_part.strip()
    normalized_name = normalize_ingredient(ingredient_name)
    if not normalized_name:
        return None
    quantity_parts = [part for part in (_clean(raw_measure), note.strip()) if part]
    return ParsedIngredient(ingredient_name, normalized_name, ", ".join(quantity_parts))


def map_category(category):
    """Map a TheMealDB strCategory to a Freshup meal_type and diet_tags list."""
    key = _clean(category).lower()
    return {
        "meal_type": MEAL_TYPE_BY_CATEGORY.get(key),
        # list() returns a copy, so callers can't modify the shared constant.
        "diet_tags": list(DIET_TAGS_BY_CATEGORY.get(key, [])),
    }


def parse_meal(meal):
    """Convert one meal dict from the API into recipe data (no database access)."""
    ingredients = []
    for slot in range(1, MAX_INGREDIENT_SLOTS + 1):
        ingredient = _parse_ingredient(
            meal.get(f"strIngredient{slot}"), meal.get(f"strMeasure{slot}")
        )
        if ingredient is not None:
            ingredients.append(ingredient)
    return {
        "external_id": _clean(meal.get("idMeal")),
        "title": _clean(meal.get("strMeal")),
        "instructions": _clean(meal.get("strInstructions")),
        # Optional columns: stored as NULL rather than "" when TheMealDB has nothing.
        "cuisine": _optional(meal.get("strArea")),
        "image_url": _optional(meal.get("strMealThumb")),
        "source_url": _optional(meal.get("strSource")),
        "ingredients": ingredients,
    }


class TheMealDBError(Exception):
    """TheMealDB could not be reached or sent a response we cannot use."""


def _fetch_letter(letter):
    """Return the list of raw meal dicts whose name starts with letter."""
    url = SEARCH_URL.format(letter=letter)
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            payload = json.load(response)
    except OSError as error:
        # OSError covers URLError, HTTPError, timeouts and dropped connections.
        raise TheMealDBError(f"Could not reach TheMealDB ({url}): {error}") from error
    except ValueError as error:
        # ValueError covers invalid JSON and undecodable bytes.
        raise TheMealDBError(f"TheMealDB sent invalid JSON ({url}): {error}") from error

    if not isinstance(payload, dict) or "meals" not in payload:
        raise TheMealDBError(f"TheMealDB sent an unexpected response ({url})")
    meals = payload["meals"]
    if meals is None:
        return []  # {"meals": null} means no meal starts with this letter
    if not isinstance(meals, list):
        raise TheMealDBError(f"TheMealDB sent an unexpected response ({url})")
    return meals


def fetch_all_meals():
    """Download every meal (letters a-z) and return them as one list.

    All or nothing: if any request fails, TheMealDBError is raised and no meals
    are returned, so the caller never saves a partial dataset.
    """
    meals = []
    for letter in string.ascii_lowercase:
        meals.extend(_fetch_letter(letter))
    return meals
