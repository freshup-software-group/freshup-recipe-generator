
from sqlalchemy.exc import IntegrityError

from app.common.ingredients import normalize_ingredient
from app.pantry.repository import PantryRepository


class DuplicateIngredientError(Exception):
    """Raised when an ingredient already exists in the user's pantry."""


class InvalidIngredientError(Exception):
    """Raised when an ingredient name is empty or invalid."""


def _repo(repository):
    return repository or PantryRepository()


def add_ingredient(user_id, ingredient_name, repository=None):
    """Add one or more comma-separated ingredients to a user's pantry."""
    repository = _repo(repository)

    if not isinstance(ingredient_name, str) or not ingredient_name.strip():
        raise InvalidIngredientError("Please enter an ingredient name.")

    names = [
        " ".join(name.split())
        for name in ingredient_name.split(",")
        if name.strip()
    ]

    if not names:
        raise InvalidIngredientError("Please enter an ingredient name.")

    added = []
    duplicates = []

    for name in names:
        normalized_name = normalize_ingredient(name)

        if not normalized_name:
            continue

        existing = repository.get_by_normalized_name(
            user_id,
            normalized_name,
        )

        if existing is not None:
            duplicates.append(name)
            continue

        try:
            item = repository.add(
                user_id,
                name,
                normalized_name,
            )
            added.append(item)

        except IntegrityError:
            repository.session.rollback()
            duplicates.append(name)

    if not added and not duplicates:
        raise InvalidIngredientError("Please enter valid ingredient names.")

    return {
        "added": added,
        "duplicates": duplicates,
    }


def get_pantry_ingredients(user_id, repository=None):
    """Return a list of ingredient names in the user's pantry."""
    if user_id is None:
        return []

    items = _repo(repository).list_for_user(user_id)
    return [item.ingredient_name for item in items]


def get_pantry_items(user_id, repository=None):
    """Return the user's pantry item records."""
    return _repo(repository).list_for_user(user_id)


def remove_ingredient(item_id, user_id, repository=None):
    """Remove an ingredient from the user's pantry."""
    if user_id is None:
        return False

    return _repo(repository).delete(item_id, user_id)
