
import pytest

from app.extensions import db
from app.models import PantryItem, User
from app.pantry import service


@pytest.fixture
def user(app):
    with app.app_context():
        user = User(email="pantry@example.com", password_hash="x")
        db.session.add(user)
        db.session.commit()
        return user.id


def test_add_ingredient_saves_to_pantry(app, user):
    with app.app_context():
        result = service.add_ingredient(user, "Tomatoes")

        assert len(result["added"]) == 1
        assert result["added"][0].ingredient_name == "Tomatoes"
        assert result["added"][0].normalized_name == "tomato"
        assert result["duplicates"] == []

        stored = PantryItem.query.filter_by(user_id=user).one()
        assert stored.normalized_name == "tomato"


def test_add_ingredient_normalizes_name(app, user):
    with app.app_context():
        result = service.add_ingredient(user, "  Cherry   Tomatoes  ")

        assert result["added"][0].normalized_name == "cherry tomato"


def test_duplicate_ingredient_is_rejected_after_normalization(app, user):
    with app.app_context():
        service.add_ingredient(user, "Tomatoes")

        result = service.add_ingredient(user, "Tomato")

        assert result["added"] == []
        assert result["duplicates"] == ["Tomato"]
        assert len(service.get_pantry_items(user)) == 1


def test_empty_ingredient_is_rejected(app, user):
    with app.app_context():
        with pytest.raises(service.InvalidIngredientError):
            service.add_ingredient(user, "   ")


def test_get_pantry_ingredients_returns_names(app, user):
    with app.app_context():
        service.add_ingredient(user, "Tomatoes")
        service.add_ingredient(user, "Pasta")

        ingredients = service.get_pantry_ingredients(user)

        assert sorted(ingredients) == ["Pasta", "Tomatoes"]


def test_get_pantry_items_returns_user_items_only(app, user):
    with app.app_context():
        other = User(email="other@example.com", password_hash="x")
        db.session.add(other)
        db.session.commit()

        service.add_ingredient(user, "Tomatoes")
        service.add_ingredient(other.id, "Pasta")

        items = service.get_pantry_items(user)

        assert [item.ingredient_name for item in items] == ["Tomatoes"]


def test_remove_ingredient_removes_item(app, user):
    with app.app_context():
        result = service.add_ingredient(user, "Tomatoes")
        item = result["added"][0]

        removed = service.remove_ingredient(item.id, user)

        assert removed is True
        assert service.get_pantry_items(user) == []


def test_user_cannot_remove_another_users_ingredient(app, user):
    with app.app_context():
        other = User(email="other@example.com", password_hash="x")
        db.session.add(other)
        db.session.commit()

        result = service.add_ingredient(other.id, "Pasta")
        item = result["added"][0]

        removed = service.remove_ingredient(item.id, user)

        assert removed is False
        assert len(service.get_pantry_items(other.id)) == 1


def test_remove_nonexistent_ingredient_returns_false(app, user):
    with app.app_context():
        result = service.remove_ingredient(9999, user)

        assert result is False


def test_add_multiple_ingredients_from_comma_separated_input(app, user):
    with app.app_context():
        result = service.add_ingredient(
            user,
            "Eggs, Tomatoes, Garlic",
        )

        assert len(result["added"]) == 3
        assert result["duplicates"] == []

        ingredients = [
            item.ingredient_name
            for item in service.get_pantry_items(user)
        ]

        assert sorted(ingredients) == ["Eggs", "Garlic", "Tomatoes"]


def test_add_multiple_ingredients_skips_duplicates(app, user):
    with app.app_context():
        service.add_ingredient(user, "Tomatoes")

        result = service.add_ingredient(
            user,
            "Eggs, Tomato, Garlic",
        )

        assert len(result["added"]) == 2
        assert result["duplicates"] == ["Tomato"]

        ingredients = [
            item.ingredient_name
            for item in service.get_pantry_items(user)
        ]

        assert sorted(ingredients) == ["Eggs", "Garlic", "Tomatoes"]
