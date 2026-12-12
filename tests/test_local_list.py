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


def test_compact_plan_uses_plain_names_and_keeps_the_count_outside():
    from mcbridge.local_list import plan_compact
    soup = (1, "Suppe", [("500", "g", "Zwiebeln, halbiert"), ("2", "", "Zwiebel"), ("1", "Tl", "Salz")])
    cake = (2, "Kuchen", [("700", "g", "Weizenmehl"), ("1", "", "Ei")])
    plan, ledger = plan_compact([soup, cake], [], {})
    added = {item["summary"]: item["description"] for item in plan.add}
    assert added["Zwiebeln"] == "500 g + 2"
    assert added["Mehl"] == "700 g" and added["Eier"] == "1" and added["Salz"] == "1 Tl"

    # The app lists them now; another recipe adds up, the same recipe again changes nothing.
    existing = [{"uid": f"u{n}", "summary": name, "description": text, "status": "needs_action"}
                for n, (name, text) in enumerate(added.items())]
    bread = (3, "Brot", [("500", "g", "Mehl")])
    plan, ledger = plan_compact([bread, cake], existing, ledger)
    assert [(item["summary"], item["description"]) for item in plan.update] == [("Mehl", "1,2 kg")]
    assert plan.unchanged == 1 and not plan.add

    # Ticked off in the app: it starts afresh.
    ticked = [{**item, "status": "completed"} if item["summary"] == "Mehl" else item for item in existing]
    plan, _ = plan_compact([bread], ticked, ledger)
    assert [(item["summary"], item["description"]) for item in plan.add] == [("Mehl", "500 g")]


def test_compact_plan_keeps_what_was_typed_by_hand():
    from mcbridge.local_list import plan_compact
    by_hand = [{"uid": "m", "summary": "Milch", "description": "1 Packung", "status": "needs_action"}]
    plan, ledger = plan_compact([(4, "Soße", [("300", "g", "Milch")])], by_hand, {})
    assert plan.update == [{"uid": "m", "summary": "Milch", "description": "1 Packung + 300 g"}]
    plan, _ = plan_compact([(5, "Brei", [("200", "g", "Milch")])], by_hand, ledger)
    assert plan.update[0]["description"] == "1 Packung + 500 g"


def test_bring_names_put_ingredients_into_supermarket_sections():
    from mcbridge.local_list import bring_name
    cases = {"Babyspinat": "Spinat", "blanchierte Mandeln": "Mandeln", "Eigelb": "Eier", "Eiweiß (Größe M)": "Eier",
             "Hackfleisch oder Veggie-Hack": "Hackfleisch", "Knoblauchzehen": "Knoblauch", "Orzo (Kritharaki)": "Nudeln",
             "Oregano, getrocknet": "Oregano", "Pfeffer, schwarz, gemahlen": "Pfeffer", "Pflanzenöl": "Öl",
             "Gemüsebrühe": "Brühe", "Kartoffeln, mehligkochend": "Kartoffeln", "stückige Tomaten": "Dosentomaten",
             "Vanillepuddingpulver": "Pudding", "Zitronensaft": "Zitrone", "Magerquark": "Quark",
             "Möhren, in Scheiben": "Karotten", "italienische Kräuter": "Kräuter", "Schupfnudeln": "Schupfnudeln",
             "Backoblaten (4 cm Ø)": "Backoblaten", "Kokosraspeln": "Kokosraspeln", "Olivenöl": "Olivenöl"}
    assert {name: bring_name(name) for name in cases} == cases


def test_compact_plan_keeps_the_recipe_wording_next_to_the_amount():
    from mcbridge.local_list import plan_compact
    cookies = (1, "Kipferl", [("4", "Stück", "Eigelb (Größe M)"), ("2", "Stück", "Eier (Größe L)"),
                              ("200", "g", "Babyspinat"), ("400", "g", "Hackfleisch oder Veggie-Hack")])
    plan, _ = plan_compact([cookies], [], {})
    added = {item["summary"]: item["description"] for item in plan.add}
    assert added == {"Eier": "4 Eigelb + 2", "Spinat": "200 g Babyspinat",
                     "Hackfleisch": "400 g Hackfleisch oder Veggie-Hack"}



def test_amounts_scale_with_the_servings():
    from mcbridge.local_list import scale_rows

    rows = [("400", "g", "Lauch"), ("2", "", "Zwiebeln"), ("1,5", "El", "Öl"), ("1/2", "Tl", "Salz"), ("", "", "Pfeffer"),
            ("nach Geschmack", "", "Kräuter")]
    assert scale_rows(rows, 1.5) == [("600", "g", "Lauch"), ("3", "", "Zwiebeln"), ("2,25", "El", "Öl"),
                                     ("0,75", "Tl", "Salz"), ("", "", "Pfeffer"), ("nach Geschmack", "", "Kräuter")]
    assert scale_rows(rows, 1) is rows
