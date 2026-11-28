"""Routes for recipe search (UC-08), pantry search (UC-07) and recipe details (UC-09)."""
from flask import abort, flash, render_template, request
from flask_login import current_user, login_required

from app.models import PantryItem
from app.recipes import bp
from app.recipes.search import pantry_message
from app.recipes.service import (
    get_recipe,
    search_recipes,
    search_recipes_for_user,
    split_have_missing,
    split_instructions,
)

# Ranking puts the best matches first; pagination is future work.
MAX_RESULTS = 20


@bp.route("/")
def search():
    """Show the search form; with ?ingredients=..., also the best matches."""
    text = request.args.get("ingredients")
    # Filter choices from the dropdowns (UC-10)
    filters = {"meal_type": request.args.get("meal_type", ""),
               "diet": request.args.get("diet", "")}
    if text is None:  # first visit: no search submitted yet
        return render_template("recipes/search.html", query="", results=None,
                               total=0, filters=filters)
    try:
        results = search_recipes(text, filters)
    except ValueError as error:
        # UC-08 alternative flow: nothing usable entered. The message is
        # EMPTY_INPUT_MESSAGE, written to be shown to the user as-is.
        flash(str(error), "error")
        return render_template("recipes/search.html", query=text, results=None,
                               total=0, filters=filters)
    return render_template(
        "recipes/search.html",
        query=text,
        results=results[:MAX_RESULTS],
        total=len(results),
        filters=filters,
    )


@bp.route("/pantry")
@login_required
def pantry_search():
    """Show the recipes that best match the logged-in user's pantry (UC-07)."""
    outcome = search_recipes_for_user(current_user.id)
    return render_template(
        "recipes/pantry.html",
        status=outcome.status,
        message=pantry_message(outcome.status),
        results=outcome.results[:MAX_RESULTS],
        total=len(outcome.results),
    )


# Recipe details page (UC-09)
@bp.route("/<int:recipe_id>")
def detail(recipe_id):
    recipe = get_recipe(recipe_id)
    if recipe is None:
        abort(404)
    # Compare with the pantry of a logged-in user (FR-4.3, FR-4.4)
    have, missing = [], []
    if current_user.is_authenticated:
        items = PantryItem.query.filter_by(user_id=current_user.id).all()
        pantry = [item.ingredient_name for item in items]
        have, missing = split_have_missing(recipe.ingredient_names, pantry)
    return render_template("recipes/detail.html", recipe=recipe,
                           have=have, missing=missing,
                           steps=split_instructions(recipe.instructions))
