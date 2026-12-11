"""The cloud returns typed text HTML-escaped; reading a recipe must undo that."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine_cloud"))

from mcbridge.payload import recipe_from_api  # noqa: E402


def test_recipe_text_is_unescaped():
    recipe = recipe_from_api({"title": "Mac &amp; Cheese", "servingSizes": [{
        "ingredientGroups": [{"name": "So&amp;e", "ingredients": [{"name": "Salz &amp; Pfeffer", "amount": 1}]}],
        "steps": [{"title": "A &amp; B", "description": "&quot;kurz&quot;"}]}]})
    assert recipe.title == "Mac & Cheese"
    assert recipe.groups[0].name == "So&e"
    assert recipe.groups[0].ingredients[0].name == "Salz & Pfeffer"
    assert recipe.groups[0].ingredients[0].amount == "1"
    assert (recipe.steps[0].title, recipe.steps[0].description) == ("A & B", '"kurz"')
