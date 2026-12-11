"""Recipes to a Home Assistant to-do list."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine_cloud"))

from mcbridge.local_list import ingredients_of, lines_from_steps, plan_local  # noqa: E402


def test_rows_of_groups_nested_names_and_no_steps():
    size = {"ingredientGroups": [{"name": "Teig", "ingredients": [
        {"amount": "250", "unit": "g", "name": "Butter &amp; mehr", "ingredientCategory": {"name": "Kühlregal"}},
        {"amount": 2, "unit": {"name": "El"}, "ingredient": {"name": "Zucker"}}]}],
        "steps": [{"ingredients": [{"name": "nicht doppelt"}]}]}
    assert ingredients_of(size) == [("250", "g", "Butter & mehr"), ("2", "El", "Zucker")]


def test_rows_from_steps_when_there_is_no_list():
    size = {"steps": [
        {"description": "1000 g mehligkochende Kartoffeln abwiegen, schälen und in den Mixbehälter geben.",
         "deviceSetting": {"mode": "scale"}},
        {"description": "2 Tl Zitronensaft und 1 P. Vanillezucker (8 g) dazugeben."},
        {"description": "50 walnussgroße Stücke vom Teig abstechen."}]}
    assert lines_from_steps(size) == [("1000", "g", "mehligkochende Kartoffeln"), ("2", "Tl", "Zitronensaft"),
                                      ("1", "P.", "Vanillezucker (8 g)")]


def test_equal_ingredients_add_up_and_a_recipe_counts_once():
    first = plan_local("a", [(1, "Kuchen", [("250", "g", "Butter")]), (2, "Kekse", [("200", "g", "butter")])], [])
    assert [item["summary"] for item in first.add] == ["450 g Butter"]
    existing = [{"uid": "u", "status": "needs_action", **first.add[0]}]
    again = plan_local("a", [(1, "Kuchen", [("250", "g", "Butter")])], existing)
    assert (again.add, again.update, again.unchanged) == ([], [], 1)
    more = plan_local("a", [(3, "Brot", [("50", "g", "Butter")])], existing)
    assert [(item["uid"], item["summary"]) for item in more.update] == [("u", "500 g Butter")]
    assert more.update[0]["description"].startswith("Kuchen · Kekse · Brot\n")
    # A ticked-off line is history: the recipe goes on the list again.
    done = plan_local("a", [(1, "Kuchen", [("250", "g", "Butter")])], [{**existing[0], "status": "completed"}])
    assert [item["summary"] for item in done.add] == ["250 g Butter"]


def test_amounts_without_a_number_stay_apart():
    plan = plan_local("a", [(1, "A", [("", "", "Salz"), ("etwas", "", "Öl")]), (2, "B", [("", "", "Salz")])], [])
    assert sorted(item["summary"] for item in plan.add) == ["Salz", "etwas Öl"]


def test_one_product_is_one_line_and_headings_are_left_out():
    plan = plan_local("a", [(1, "A", [("400", "g", "Butter"), ("1", "", "Ei (für den Boden)"), ("", "", "AUSSERDEM")]),
                            (2, "B", [("210", "g", "Butter, in Stücken"), ("100", "g", "Butter, kalt, in Stücken"),
                                      ("2", "", "Eier (Größe L)")])], [])
    assert sorted(item["summary"] for item in plan.add) == ["3 Eier", "710 g Butter"]


def test_catalogue_rows_are_beside_the_headings():
    size = {"ingredientGroups": [{"id": 1, "order": 0, "name": "AUSSERDEM"}], "ingredients": [
        {"amount": "200", "unit": "g", "systemIngredientId": 46887, "name": "Kokosraspeln"},
        {"amount": "45", "unit": "Stück", "name": "Backoblaten (4 cm Ø)", "ingredientGroupId": 1}]}
    assert ingredients_of(size) == [("200", "g", "Kokosraspeln"), ("45", "Stück", "Backoblaten (4 cm Ø)")]


def test_grams_and_kilograms_add_up_and_large_sums_read_in_kilograms():
    first = plan_local("a", [(1, "A", [("500", "g", "Zwiebeln")]), (2, "B", [("500", "g", "Zwiebeln")])], [])
    assert [item["summary"] for item in first.add] == ["1 kg Zwiebeln"]
    # The next recipe adds to the stored grams, whatever unit it uses.
    more = plan_local("a", [(3, "C", [("0,5", "kg", "Zwiebeln")])], [{"uid": "u", **first.add[0]}])
    assert [item["summary"] for item in more.update] == ["1,5 kg Zwiebeln"]
    soup = plan_local("a", [(1, "A", [("1", "l", "Brühe")]), (2, "B", [("200", "ml", "Brühe")])], [])
    assert [item["summary"] for item in soup.add] == ["1,2 l Brühe"]
