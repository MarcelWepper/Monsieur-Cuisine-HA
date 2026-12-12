"""Coverage tests for mcbridge data modules: status, translator, local_list, account, steps, sources, shopping_copy, cover, payload, models."""
from __future__ import annotations

from datetime import date, timezone
import json
import struct

import pytest

from custom_components.monsieur_cuisine_cloud.mcbridge.account import (
    ShoppingEntry,
    aisle,
    planner_windows,
    search_key,
    shopping_entries,
    shopping_groups,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.cover import default_cover, jpeg_bytes
from custom_components.monsieur_cuisine_cloud.mcbridge.local_list import (
    ingredients_of,
    lines_from_steps,
    load_bring_articles,
    plan_compact,
    plan_local,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.models import (
    Ingredient,
    IngredientGroup,
    MachineSetting,
    Recipe,
    Step,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.payload import (
    STATUS_DRAFT,
    STATUS_PRIVATE,
    build_payload,
    plain,
    recipe_from_api,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.shopping_copy import marker, plan_copy
from custom_components.monsieur_cuisine_cloud.mcbridge.sources import find_schema_recipe, from_schema_org
from custom_components.monsieur_cuisine_cloud.mcbridge.status import (
    START_LAB,
    TAG_ERR_CODE,
    TAG_LID_STATE,
    TAG_MODE,
    TAG_MONITOR,
    TAG_NTC_TEMPERATURE,
    TAG_SCALE_FUNCTION,
    TAG_SCALE_WEIGHT,
    TAG_SET_TIME,
    TAG_STATE,
    TAG_TEMPERATURE,
    TAG_TICK_TIME,
    McStatusError,
    decode_main,
    decode_status,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.steps import (
    portionsgroesse_waehlen,
    schritt_text,
    schritte_lesen,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.translator import (
    map_ingredient,
    parse_setting,
    split_amounts,
)


def _build_tlv_frame(tlvs: list[tuple[int, bytes]], opcode: int = 0x20, seq: int = 1) -> str:
    payload = b"".join(struct.pack("<HB", tag, len(val)) + val for tag, val in tlvs)
    body = bytes([opcode, seq]) + struct.pack("<H", len(payload)) + bytes([len(tlvs)]) + payload
    chk = sum(body) % 256
    return (START_LAB + bytes([chk]) + body).hex().upper()


def test_status_tlv_and_extra_info() -> None:
    hex_frame = _build_tlv_frame([
        (TAG_MODE, bytes([1, 2])),
        (TAG_SET_TIME, struct.pack("<I", 180)),
        (TAG_MONITOR, bytes([1, 4])),
        (TAG_TEMPERATURE, bytes([1, 100, 1])),
        (TAG_STATE, bytes([2, 1])),
        (TAG_SCALE_FUNCTION, bytes([1])),
        (TAG_SCALE_WEIGHT, struct.pack("<h", 250)),
        (TAG_NTC_TEMPERATURE, struct.pack("<H", 85)),
        (TAG_LID_STATE, bytes([1])),
        (TAG_ERR_CODE, struct.pack("<H", 0)),
        (TAG_TICK_TIME, struct.pack("<I", 120)),
    ])
    decoded = decode_main(hex_frame)
    assert decoded is not None
    # Ack frame returns unusable status
    assert decode_main(_build_tlv_frame([], opcode=0x40)).usable is False
    with pytest.raises(McStatusError):
        decode_main("0000")

    hex_cmd = json.dumps({"main": hex_frame})
    extra = json.dumps({
        "commandType": "running",
        "recipeId": 42,
        "recipeName": "Tomatensuppe",
        "stepIndex": 2,
        "totalStep": 5,
        "currentServingSizeId": 1,
        "mode": "manual",
        "targetTemp": 100,
        "currentTemp": 85,
        "speed": 2,
        "remainingSeconds": 120,
        "preheating": True,
        "scale": True,
    })
    st = decode_status(hex_cmd, extra, "MC3.0")
    assert st.usable is True
    assert st.command_type == "running" and st.cook_mode == "manuell"
    assert decode_status("not-json", "not-json", "MC3.0").usable is False


def test_translator_and_sources() -> None:
    # parse_setting variants
    for text in (
        "10 Min. / 100 °C / Linkslauf / Stufe 2",
        "5 Sek. / Stufe 5",
        "mit der Anbraten-Taste 7 Minuten bei 130 °C anbraten",
        "400 g Kartoffeln einwiegen.",
        "2 min / 90 °C / reverse / speed 1",
        "Teig kneten 2 Min.",
        "Nur umrühren ohne Gerät",
    ):
        parse_setting(text)

    # map_ingredient variants (DE & EN)
    for name, amt, unit, lang in (
        ("Milch", "0.5", "l", "de-DE"),
        ("Mehl", "1", "kg", "de-DE"),
        ("Sahne", "200", "ml", "de-DE"),
        ("Salz", "1", "TL", "de-DE"),
        ("Öl", "2", "EL", "de-DE"),
        ("Tomaten", "1", "Dose", "de-DE"),
        ("Water", "500", "ml", "en-US"),
        ("Flour", "1", "kg", "en-US"),
        ("Salt", "1", "tsp", "en-US"),
    ):
        ing = map_ingredient(name, amt, unit, language=lang)
        assert ing.name

    # split_amounts
    steps = [
        Step(title="Würzen", description="1 TL Salz und 2 EL Öl zugeben, dann 10 Min. / 100 °C / Stufe 2 kochen.",
             setting=MachineSetting(mode="cooking", time_s=600, temperature=100, speed=2)),
        Step(title="Servieren", description="Heiß servieren.", setting=None),
    ]
    split = split_amounts(steps)
    assert len(split) >= 2

    # sources: find_schema_recipe + from_schema_org
    html = """
    <html><head><script type="application/ld+json">
    {"@graph": [{"@type": ["Recipe"], "name": "Linsensuppe", "description": "Herzhaft",
      "recipeYield": ["4 Portionen"], "prepTime": "PT15M", "totalTime": "PT45M",
      "recipeCategory": "Suppen & Eintöpfe",
      "recipeIngredient": ["250 g rote Linsen", "1 l Gemüsebrühe", "1 TL Salz"],
      "recipeInstructions": [
        {"@type": "HowToSection", "name": "Kochen", "itemListElement": [
          {"@type": "HowToStep", "name": "Anbraten", "text": "mit der Anbraten-Taste 3 Minuten bei 130 °C anbraten."},
          {"@type": "HowToStep", "name": "Köcheln", "text": "20 Min. / 100 °C / Linkslauf / Stufe 1"}
        ]}
      ]}]}
    </script></head></html>
    """
    found = find_schema_recipe(html)
    assert found is not None and found["name"] == "Linsensuppe"
    rec = from_schema_org(found, language="de-DE")
    assert rec.title == "Linsensuppe" and rec.preview()
    assert find_schema_recipe("<html>no jsonld</html>") is None


def test_account_local_list_shopping_copy_steps_and_payload() -> None:
    assert search_key("Käse-Lauch-Suppe") == "kase-lauch-suppe"
    assert aisle("Obst & Gemüse", "500 g Tomaten") == "produce"
    assert aisle(None, "1 TL Salz") == "staples"
    assert aisle("Fleisch", "400 g Hackfleisch") == "meat"
    assert aisle("Milchprodukte", "200 g Sahne") == "dairy"
    assert aisle("Backwaren", "1 Baguette") == "bakery"
    assert aisle("Sonstiges", "Unbekanntes Ding") == "other"
    assert len(list(planner_windows(date(2026, 12, 1), date(2026, 12, 31), timezone.utc))) >= 1

    shopping = {
        "shoppingListRecipes": [
            {
                "id": 100,
                "recipe": {"id": 42, "name": "Tomatensuppe"},
                "ingredients": [
                    {"id": 1, "name": "Tomaten", "amount": "500", "unit": "g", "isChecked": False, "category": "Gemüse"},
                    {"id": 2, "name": "Salz", "amount": "1", "unit": "TL", "isChecked": False, "category": "Gewürze"},
                ],
            }
        ],
        "shoppingListCustomItems": [
            {"id": 200, "name": "Butter", "isChecked": False},
            {"id": 201, "name": "Erledigt", "isChecked": True},
        ],
    }
    entries = shopping_entries(shopping)
    assert len(entries) >= 2
    cats, recs = shopping_groups(shopping)
    assert cats

    # shopping_copy.plan_copy (add, unchanged, update, skip staples)
    plan1 = plan_copy("acc1", cats, [], include_staples=False)
    assert plan1.add
    existing = [
        {"uid": "u1", "summary": plan1.add[0]["summary"], "description": plan1.add[0]["description"], "status": "needs_action"},
    ]
    plan2 = plan_copy("acc1", cats, existing, include_staples=False)
    assert plan2.unchanged >= 1
    assert marker("acc1", "tomaten") == "monsieur-cuisine:acc1:tomaten"

    # local_list: ingredients_of, lines_from_steps, plan_local, plan_compact
    size = {
        "id": 1,
        "ingredientGroups": [{"name": "Zutaten", "ingredients": [{"amount": "500", "unit": "g", "name": "Tomaten"}, {"amount": "2", "unit": "", "name": "Zwiebeln"}]}],
        "steps": [{"description": "500 g Tomaten und 2 Zwiebeln einwiegen."}],
    }
    rows = ingredients_of(size)
    assert len(rows) == 2
    assert isinstance(lines_from_steps(size), list)
    lp = plan_local("acc1", [(42, "Tomatensuppe", rows)], [])
    assert lp.add
    load_bring_articles()
    cp, ledger = plan_compact([(42, "Tomatensuppe", rows)], [], {})
    assert cp.add and ledger

    # steps.py
    rezept = {
        "defaultServingSizeId": 2,
        "servingSizes": [
            {"id": 1, "steps": [{"description": "A"}]},
            {"id": 2, "steps": [{"name": "Dampfgaren"}, {"title": "Ende"}]},
        ],
    }
    assert portionsgroesse_waehlen(rezept, 1)["id"] == 1
    assert portionsgroesse_waehlen(rezept, None)["id"] == 2
    assert portionsgroesse_waehlen({}, None) is None
    assert len(schritte_lesen(rezept, 2)) == 2
    assert schritt_text({"name": "Dampfgaren"}) == "Dampfgaren"
    assert schritt_text({"title": "Ende"}) == "Ende"
    assert schritt_text({}) is None

    # payload.py & cover.py & models.py
    assert plain("Hallo &amp; Welt") == "Hallo & Welt"
    r = Recipe(
        title="Test",
        language="de-DE",
        servings=4,
        preparation_min=10,
        ready_in_min=20,
        groups=[IngredientGroup(name="Zutaten", ingredients=[Ingredient(name="Wasser", amount="500", unit="g")])],
        steps=[Step(title="Kochen", description="10 Min.", setting=MachineSetting(mode="cooking", time_s=600, temperature=100, speed=1, clockwise=False))],
    )
    assert r.steps[0].setting.describe("de-DE")
    assert r.steps[0].setting.describe("en-US")
    payload = build_payload(r, status=STATUS_PRIVATE)
    rebuilt = recipe_from_api(payload)
    assert rebuilt.title == "Test"

    cov = default_cover()
    assert set(cov) == {"details", "thumbnail"}
    import base64
    assert jpeg_bytes(base64.b64encode(cov["thumbnail"]).decode("ascii")).startswith(b"\xff\xd8")
    with pytest.raises(ValueError):
        jpeg_bytes("not-base64-jpeg")
