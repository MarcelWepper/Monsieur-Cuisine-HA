"""A recipe from the app reaches the Monsieur Cuisine account with its machine steps (time, temperature, speed, direction).

A recipe without any machine step still exports as plain steps. Only the export can make a recipe
linked to the appliance, which openRecipeOnSmart needs.
"""
from __future__ import annotations

import copy
import uuid
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant

from custom_components.monsieur_cuisine_cloud import firebase_sync, lidl_export
from custom_components.monsieur_cuisine_cloud.kitchen_store import KitchenStore

APP_RECIPE: dict[str, Any] = {
    "id": 7,
    "firebaseId": "app-1",
    "firebaseSource": "own",
    "name": "Tomatensuppe",
    "updatedAtMs": 1_797_000_000_000,
    "servingSizes": [{
        "amount": 2, "isDefault": True, "preparationTime": 10, "readyInTime": 30,
        "ingredientGroups": [{"name": "", "ingredients": [{"name": "Tomaten", "amount": 500}]}],
        "steps": [
            {"description": "Zwiebeln anschwitzen.", "mode": {"type": "customized", "deviceSettings": [
                {"time": 180, "temperature": 120, "speed": 2, "clockwise": True}]}},
            {"description": "Mit Brühe ablöschen, kochen.", "mode": {"type": "customized", "deviceSettings": [
                {"time": 900, "temperature": 100, "speed": 1, "clockwise": False}]}},
            {"description": "Abschmecken."},
        ],
    }],
}


def _client() -> AsyncMock:
    client = AsyncMock()
    client.language = "de-DE"
    client.create_recipe.return_value = {"id": 900}
    client.upload_cover.return_value = 5
    client.get_own_recipe.side_effect = lambda recipe_id: {"id": recipe_id}
    return client


async def _export(hass: HomeAssistant, rec: dict[str, Any]) -> AsyncMock:
    # A unique store per run: the store keeps its file, so a fixed name would carry last run's export marks.
    store = KitchenStore(hass, f"machine_{uuid.uuid4().hex}")
    key = str(rec.get("firebaseId"))
    async with store._lock:
        data = await store._ensure()
        # A copy: the export writes its marks into the stored record, and APP_RECIPE must stay untouched.
        data["recipes"][key] = copy.deepcopy(rec)
    client = _client()
    with patch.object(lidl_export, "default_cover", return_value={"details": b"d", "thumbnail": b"t"}):
        written = await lidl_export.export_to_lidl(hass, client, store)
    assert written == 1
    return client


async def test_machine_steps_reach_the_account_payload(hass: HomeAssistant) -> None:
    client = await _export(hass, APP_RECIPE)

    payload = client.update_recipe.await_args.args[1]
    steps = payload["servingSizes"][0]["steps"]
    assert [s["description"] for s in steps] == ["Zwiebeln anschwitzen.", "Mit Brühe ablöschen, kochen.", "Abschmecken."]
    assert steps[0]["mode"]["deviceSettings"] == [{"order": 0, "temperature": 120, "speed": 2, "time": 180, "clockwise": True}]
    assert steps[1]["mode"]["deviceSettings"][0]["clockwise"] is False  # reverse in the app = counter-clockwise
    assert steps[1]["mode"]["deviceSettings"][0]["time"] == 900
    assert "mode" not in steps[2]  # a step without a machine stays a plain step


async def test_a_recipe_without_any_machine_step_still_exports(hass: HomeAssistant) -> None:
    plain = {**APP_RECIPE, "id": 8, "firebaseId": "app-plain", "servingSizes": [{**APP_RECIPE["servingSizes"][0], "steps": [
        {"description": "Alles in den Topf, kochen."}, {"description": "Servieren."}]}]}

    client = await _export(hass, plain)

    payload = client.update_recipe.await_args.args[1]
    steps = payload["servingSizes"][0]["steps"]
    assert [s["description"] for s in steps] == ["Alles in den Topf, kochen.", "Servieren."]
    assert all("mode" not in s for s in steps)


def test_app_machine_steps_round_trip_through_the_cloud_mapping() -> None:
    # HA recipe -> cloud doc (durationSec, tempC, speed, reverse) -> HA recipe again: the machine values survive.
    cloud_doc = firebase_sync.ha_recipe_to_firebase(APP_RECIPE)
    first_step = cloud_doc["steps"][0]
    assert (first_step["durationSec"], first_step["tempC"], first_step["speed"], first_step["reverse"]) == (180, 120, 2, False)

    recipe = lidl_export.recipe_from_doc(cloud_doc)
    setting = recipe.steps[0].setting
    assert setting is not None
    assert (setting.time_s, setting.temperature, setting.speed, setting.clockwise) == (180, 120, 2, True)
    assert recipe.steps[2].setting is None  # plain step stays plain
