
from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.pantry import bp
from app.pantry.service import (
    InvalidIngredientError,
    add_ingredient,
    get_pantry_items,
    remove_ingredient,
)


@bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    """Display the user's pantry and handle adding ingredients."""
    if request.method == "POST":
        ingredient_name = request.form.get("ingredient_name", "")

        try:
            result = add_ingredient(current_user.id, ingredient_name)

            if result["added"]:
                added_names = [
                    item.ingredient_name for item in result["added"]
                ]
                flash(
                    f"Added to your pantry: {', '.join(added_names)}.",
                    "success",
                )

            if result["duplicates"]:
                flash(
                    "Already in your pantry: "
                    f"{', '.join(result['duplicates'])}.",
                    "error",
                )

        except InvalidIngredientError as error:
            flash(str(error), "error")

        return redirect(url_for("pantry.index"))

    items = get_pantry_items(current_user.id)
    return render_template("pantry/add.html", items=items)


@bp.route("/<int:item_id>/remove", methods=["POST"])
@login_required
def remove(item_id):
    """Remove an ingredient from the logged-in user's pantry."""
    removed = remove_ingredient(item_id, current_user.id)

    if removed:
        flash("Ingredient removed from your pantry.", "success")
    else:
        flash("Ingredient could not be found.", "error")

    return redirect(url_for("pantry.index"))
