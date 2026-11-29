"""Recipe services: search (UC-08) and lookups for details, search and shopping lists."""
import re
from dataclasses import dataclass, field

from sqlalchemy.orm import selectinload

from app.common.ingredients import normalize_ingredient
from app.models import Recipe
from app.pantry.service import get_pantry_items
from app.recipes.search import parse_ingredient_input, rank_recipes, search_with_pantry


def _load_recipes():
    # selectinload fetches all ingredients in one extra query, instead of one
    # query per recipe when rank_recipes() reads recipe.ingredient_names (N+1).
    return Recipe.query.options(selectinload(Recipe.ingredients)).all()


def search_recipes(text, filters=None):
    """Return every recipe sharing an ingredient with text, best match first.

    Raises ValueError(EMPTY_INPUT_MESSAGE) for empty input, before touching
    the database. The caller decides how many results to show.
    """
    user_ingredients = parse_ingredient_input(text)
    # Filter before ranking so only matching recipes are ranked (UC-10)
    recipes = filter_recipes(_load_recipes(), filters)
    return rank_recipes(user_ingredients, recipes)


def search_recipes_for_user(user_id):
    """Search recipes with the user's pantry (UC-07); returns a PantrySearchResult.

    Uses each pantry item's stored normalized_name, not the display names from
    get_pantry_ingredients(). An empty pantry returns empty_pantry without
    querying recipes. The caller decides how many results to show.
    """
    pantry_names = [item.normalized_name for item in get_pantry_items(user_id)]
    if not pantry_names:
        return search_with_pantry([], [])
    return search_with_pantry(pantry_names, _load_recipes())


# A recipe as the rest of the app sees it
@dataclass
class RecipeDetails:
    id: int
    title: str
    ingredient_names: list = field(default_factory=list)
    instructions: str = ""
    meal_type: str = ""
    diet_tags: list = field(default_factory=list)
    cuisine: str = ""
    image_url: str = ""


# diet_tags may be stored as "vegan,vegetarian" or as a list
# Always return a clean list like ["vegan", "vegetarian"]
def _split_tags(tags):
    if not tags:
        return []
    if isinstance(tags, str):
        tags = tags.split(",")
    return [tag.strip() for tag in tags if tag.strip()]


# Turn a Recipe database row into a RecipeDetails object
# Missing optional fields become empty strings
def to_details(recipe):
    return RecipeDetails(
        id=recipe.id,
        title=recipe.title,
        ingredient_names=[item.ingredient_name for item in recipe.ingredients],
        instructions=recipe.instructions or "",
        meal_type=recipe.meal_type or "",
        diet_tags=_split_tags(recipe.diet_tags),
        cuisine=recipe.cuisine or "",
        image_url=recipe.image_url or "",
    )


# Return the recipe with this id, or None if it does not exist
# Imports are inside the function so this file works before the
# models (F5) are merged
def get_recipe(recipe_id):
    from app.extensions import db
    from app.models import Recipe

    recipe = db.session.get(Recipe, recipe_id)
    if recipe is None:
        return None
    return to_details(recipe)


# Split a recipe's ingredients into the ones the user has and the ones
# they are missing (FR-4.3, FR-4.4)
# Names are compared with the shared normalize_ingredient() (FR-3.4)
def split_have_missing(recipe_ingredients, pantry_ingredients,
                       normalize=normalize_ingredient):
    pantry = {normalize(name) for name in pantry_ingredients}
    have = []
    missing = []
    for name in recipe_ingredients:
        if normalize(name) in pantry:
            have.append(name)
        else:
            missing.append(name)
    return have, missing


# A line holding only a step label: "3", "3.", "3)", "Step 3", "STEP 3:" (any case)
_STEP_LABEL = re.compile(r"(step\s*)?\d+[.):]?", re.IGNORECASE)

# A step label at the start of a line, before the step's text: "1. ", "3) ",
# "Step 2: ". The punctuation is required, so "2 eggs, beaten." keeps its
# number, and (?!\d) keeps quantities like "1.5 cups" or times like "10:30"
_LEADING_LABEL = re.compile(r"(step\s*)?\d+[.):](?!\d)\s*", re.IGNORECASE)


# Split recipe instructions into a list of steps, one per line
# TheMealDB keeps line breaks (\r\n) and often puts step numbers on their own
# lines, e.g. "1\r\nFirst, pan fry...\r\n2\r\nAdd..."; those label lines
# and blank lines are dropped. A label in front of a step's text, as in
# "1. Boil water.", is removed too, so a numbered list shows each number once.
# Empty text or None gives an empty list
def split_instructions(text):
    steps = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or _STEP_LABEL.fullmatch(line):
            continue
        label = _LEADING_LABEL.match(line)
        if label:
            line = line[label.end():]
        steps.append(line)
    return steps


# Keep only recipes that match the chosen meal type and diet (UC-10)
# An empty choice means no filter for that field
def filter_recipes(recipes, filters=None):
    filters = filters or {}
    meal_type = (filters.get("meal_type") or "").strip().lower()
    diet = (filters.get("diet") or "").strip().lower()
    kept = []
    for recipe in recipes:
        if meal_type and (recipe.meal_type or "").lower() != meal_type:
            continue
        tags = [tag.lower() for tag in _split_tags(recipe.diet_tags)]
        if diet and diet not in tags:
            continue
        kept.append(recipe)
    return kept
