"""Run separately from the stubbed unit suite, with Home Assistant Core installed."""
import asyncio
import base64
import json
import sys
from io import BytesIO
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType
from unittest import IsolatedAsyncioTestCase, main
import base64
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from unittest.mock import AsyncMock, MagicMock, Mock, patch
from zoneinfo import ZoneInfo

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer
from homeassistant.config_entries import ConfigEntries, ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from custom_components.monsieur_cuisine_cloud import async_setup, async_setup_entry
from custom_components.monsieur_cuisine_cloud.calendar import McWeeklyPlanner
from custom_components.monsieur_cuisine_cloud.const import (
    CONF_SMART_PAIRINGS, DATA_ACCOUNT, DATA_LIVE, DOMAIN, PAIR_QR_FIELD, SERVICE_OPEN_RECIPE, SERVICE_SEND_RECIPE,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.grpcstatus import DeviceStatus
from custom_components.monsieur_cuisine_cloud.smart_setup import SmartOptionsFlow
from custom_components.monsieur_cuisine_cloud.mcbridge import client as client_module
from custom_components.monsieur_cuisine_cloud.mcbridge import auth as auth_module

FIXTURE_PUBLIC_KEY = base64.b64encode(rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
                                      .public_bytes(serialization.Encoding.DER,
                                                    serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
from custom_components.monsieur_cuisine_cloud.mcbridge.status import DeviceLiveStatus
from custom_components.monsieur_cuisine_cloud.sensor import McLiveMode
from custom_components.monsieur_cuisine_cloud.todo import McShoppingList


class CyprusAccount(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.hass = HomeAssistant(temp)
        old_zone = dt_util.DEFAULT_TIME_ZONE
        dt_util.set_default_time_zone(ZoneInfo("Asia/Nicosia"))
        self.addCleanup(dt_util.set_default_time_zone, old_zone)
        self.entry = ConfigEntry(domain=DOMAIN, title="CY fixture", source="user", unique_id="test",
                                 state=ConfigEntryState.SETUP_IN_PROGRESS,
                                 data={"region": "CY", "jwt": "fixture", "companion_app_id": "fixture"},
                                 options={}, version=2, minor_version=1,
                                 discovery_keys=MappingProxyType({}), subentries_data=[])

        self.requests = []
        self.list_writes = []
        self.planner_writes = []
        self.shopping = {
            "shoppingListRecipes": [{"id": 41, "recipe": {"ingredients": [
                {"id": 7, "amount": "½", "unit": "cup", "name": "peas", "isTicked": False}]}}],
            "shoppingListCustomItems": [{"id": 9, "name": "lemons", "amount": 2, "isTicked": True}],
        }
        self.planner = {"weeklyPlanner": [
            {"id": 1, "plannedTime": "2026-10-24 00:00:00", "recipe": {"name": "Pasta"}},
            {"id": 2, "plannedTime": "2026-10-25 00:00:00", "recipe": {"name": "Pea soup", "duration": 30}},
        ]}
        self.page_recipe_title = "Soup"
        self.writes = []
        self.devices = []
        self.device_calls = []
        self.device_http_status = 200
        self.connect_reply = None
        self.catalogue_error = (409, 40002)
        self.private_recipe = {"id": 18, "translationId": 918, "title": "Fixture potato soup",
                               "status": "private-publish", "languageLocale": "en-US"}

        async def handle(request):
            self.requests.append((request.method, request.path, request.headers.get("Accept-Language")))
            if request.path == "/hop":
                raise web.HTTPFound("http://10.0.0.1/secret")
            if request.path == "/soup":
                recipe = {"@type": "Recipe", "name": self.page_recipe_title, "recipeInstructions": "Mix for 30 seconds on speed 5."}
                return web.Response(text='<script type="application/ld+json">' + json.dumps(recipe) + '</script>',
                                    content_type="text/html")
            if request.path.endswith("/devices"):
                data = {"devices": self.devices}
            elif request.path == "/iot/v1/sendCommand":
                body = await request.json()
                token = request.headers.get("X-Command-Token")
                self.device_calls.append((body, token))
                if self.device_http_status != 200:
                    return web.json_response({"code": 1}, status=self.device_http_status)
                if body["Command"] == "PAIR":
                    data = {"DeviceId": "test-smart", "IotCommandToken": "fixture-device-token"}
                elif body["Command"] == "CONNECT":
                    if body != {"Command": "CONNECT", "command": "CONNECT", "DeviceId": "test-smart",
                                "CompanionAppId": "fixture", "CompanionAppName": "ha-monsieur-cuisine",
                                "timestamp": 0, "user_id": 0} or token != "fixture-device-token":
                        return web.json_response({"code": 422}, status=400)
                    if self.connect_reply is not None:
                        # Timestamp the simulated device response when the device receives CONNECT.
                        self.connect_reply.event_timestamp = int(datetime.now(UTC).timestamp())
                        self.runtime[DATA_LIVE]._verarbeiten(self.connect_reply)
                    data = "OK"
                else:
                    # The companion serialises ExecuteInfo to text before Retrofit
                    # serialises the outer request. Reject a nested JSON object.
                    execution = body.get("ExecuteInfo")
                    if not isinstance(execution, str):
                        return web.json_response({"code": 422}, status=400)
                    execution = json.loads(execution)
                    if execution.get("command") != 2 or not isinstance(execution.get("data"), str):
                        return web.json_response({"code": 422}, status=400)
                    data = "OK"
            elif request.path == "/api/v1/authkey/server/request-public-key":
                data = {"serverPublicKey": FIXTURE_PUBLIC_KEY}
            elif request.path == "/api/encrypt/v3/bookmarks/recipe/details/page/1/size/30":
                # The favourites list (list 0). The fixture answers in plain JSON.
                data = {"bookmarks":[{"translationId":1017,"recipe":{"id":17,"name":"Green soup"}}], "totalPage":1}
            elif request.path == "/api/v1/recipes/search/page/1/size/30":
                data = {"recipes":[{"id":17,"source":"member","name":"Green soup"},
                                   {"id":88,"source":"official","name":"Pea soup"}], "totalPage":1}
            elif request.path == "/api/v2/recipes/17":
                data = {"recipe": {"id": 17, "name": "Fixture recipe"}}
            elif request.path == "/api/v2/recipes/18":
                status, code = self.catalogue_error
                return web.json_response({"code": code}, status=status)
            elif request.path == "/api/v2/recipes/123":
                return web.json_response({"code": 40002}, status=409)
            elif request.path == "/api/v3/auth/user/recipes/18":
                if self.private_recipe is None:
                    return web.json_response({"code": 403}, status=403)
                data = {"recipe": self.private_recipe}
            elif request.path == "/api/v3/auth/user/recipes/123":
                if request.method == "PUT":
                    self.writes.append(await request.json())
                    self.stored_status = self.writes[-1]["status"]
                # Like the service, keep a new recipe as a draft until it is saved again.
                data = {"recipe": {**self.writes[-1], "id": 123, "status": self.stored_status}}
            elif "/shoppingList/" in request.path and request.method in ("PATCH", "DELETE"):
                # Companion app routes: tick a recipe row or a free item, delete a free item or a recipe.
                parts = request.path.split("/shoppingList/")[1].split("/")
                body = await request.json() if request.method == "PATCH" else None
                self.list_writes.append((request.method, "/".join(parts), body))
                if parts[0] == "recipes" and request.method == "PATCH":
                    for entry in self.shopping["shoppingListRecipes"]:
                        for row in entry["recipe"]["ingredients"]:
                            if entry.get("id") == int(parts[1]) and row["id"] == int(parts[3]):
                                row["isTicked"] = body["isTicked"]
                elif parts[0] == "recipes":
                    self.shopping["shoppingListRecipes"] = [e for e in self.shopping["shoppingListRecipes"] if e.get("id") != int(parts[1])]
                elif request.method == "PATCH":
                    for item in self.shopping["shoppingListCustomItems"]:
                        if item["id"] == int(parts[1]):
                            item["isTicked"] = body["isTicked"]
                else:
                    self.shopping["shoppingListCustomItems"] = [i for i in self.shopping["shoppingListCustomItems"] if i["id"] != int(parts[1])]
                data = None
            elif request.path.endswith("/shoppingList"):
                if request.method == "DELETE":
                    self.list_writes.append(("DELETE", "all", None))
                    self.shopping = {"shoppingListRecipes": [], "shoppingListCustomItems": []}
                data = self.shopping
            elif "/weeklyPlanner/detail/" in request.path:
                data = self.planner
            elif request.path.rstrip("/").endswith("/weeklyPlanner"):
                body = await request.json()
                self.planner_writes.append((request.method, body))
                data = {}
            elif request.path.rstrip("/").endswith("/recipes"):
                if request.method == "POST":
                    self.writes.append(await request.json())
                    self.stored_status = "draft"
                    data = {"recipe": {"id": 123, "status": "draft"}}
                else:
                    data = {"recipes": [], "total": 0}
            else:
                raise web.HTTPNotFound()
            return web.json_response({"code": 0, "data": data})

        app = web.Application()
        app.router.add_route("*", "/{path:.*}", handle)
        self.server = await self.enterAsyncContext(TestServer(app))
        self.session = await self.enterAsyncContext(ClientSession())
        self.enterContext(patch.object(client_module, "API_BASE", str(self.server.make_url("")).rstrip("/")))
        self.enterContext(patch.object(auth_module, "API_BASE", str(self.server.make_url("")).rstrip("/")))
        # The fixture web server runs on loopback: allow exactly that address, judge all others for real.
        from custom_components.monsieur_cuisine_cloud import recipe_fetch
        self.address_allowed = recipe_fetch.address_allowed
        self.enterContext(patch.object(recipe_fetch, "address_allowed",
                                       lambda host: host == "127.0.0.1" or self.address_allowed(host)))
        self.enterContext(patch.object(client_module, "MIN_INTERVAL_S", 0))
        prefix = "custom_components.monsieur_cuisine_cloud"
        self.enterContext(patch(prefix + ".async_get_clientsession", return_value=self.session))
        self.enterContext(patch(prefix + ".McLiveCoordinator.async_start"))  # no physical appliance
        self.hass.config_entries = Mock()
        self.hass.config_entries.async_entries.return_value = [self.entry]
        self.hass.config_entries.async_forward_entry_setups = AsyncMock()
        self.hass.data[DOMAIN] = {"view_registered": True}
        from homeassistant.helpers import device_registry as dr
        dr.async_setup(self.hass)
        await dr.async_load(self.hass, load_empty=True)
        await async_setup(self.hass, {})
        await async_setup_entry(self.hass, self.entry)
        # Set up outside the config entry manager: mark the entry loaded by hand.
        self.entry._async_set_state(self.hass, ConfigEntryState.LOADED, None)
        self.runtime = self.entry.runtime_data

    async def test_diagnostics_hold_no_credentials_or_ids(self):
        from custom_components.monsieur_cuisine_cloud.diagnostics import async_get_config_entry_diagnostics
        self.devices = [{"id": "test-smart", "modelName": "MC3.0", "iotConnectionStatus": "CONNECT"}]
        await self.runtime["coordinator"].async_refresh()
        diag = await async_get_config_entry_diagnostics(self.hass, self.entry)
        text = json.dumps(diag)
        for secret in [str(v) for v in self.entry.data.values() if isinstance(v, str) and len(v) > 8]:
            if secret not in ("CY", "en-CY"):
                self.assertNotIn(secret, text)
        self.assertNotIn("test-smart", text)
        self.assertEqual(diag["entry"]["data"]["jwt"], "**REDACTED**")
        self.assertEqual(diag["entry"]["data"]["companion_app_id"], "**REDACTED**")
        self.assertEqual(diag["account_poll"]["devices"], {"device_1": {"modelName": "MC3.0",
                                                                         "iotConnectionStatus": "CONNECT"}})

    async def test_real_options_flow_and_recipe_service_require_pairing_and_local_reply(self):
        self.devices = [{"id": "test-smart", "modelName": "MC3.0"}]
        await self.runtime["coordinator"].async_refresh()
        service = self.hass.services.async_call
        with self.assertRaises(HomeAssistantError):
            await service(DOMAIN, SERVICE_OPEN_RECIPE, {"recipe_id": 17}, blocking=True)
        self.assertFalse(self.device_calls)

        flow = SmartOptionsFlow(self.entry)
        flow.hass = self.hass
        flow.handler = self.entry.entry_id
        form = await flow.async_step_pair()
        self.assertIn("flow_id=", form["description_placeholders"]["scan_link"])
        code = {"deviceID": "another-device", "aesKey": base64.b64encode(bytes(range(16))).decode(),
                "iv": base64.b64encode(bytes(16)).decode(), "cipherText": "fixture-display-record"}
        invalid = await flow.async_step_pair({PAIR_QR_FIELD: json.dumps(code)})
        self.assertTrue(invalid["errors"])
        self.assertFalse(self.device_calls)
        code["deviceID"] = "test-smart"
        paired = await flow.async_step_pair({PAIR_QR_FIELD: json.dumps(code)})
        self.assertEqual(paired["type"], "create_entry")
        private_data = self.hass.config_entries.async_update_entry.call_args.kwargs["data"]
        self.assertEqual(private_data[CONF_SMART_PAIRINGS]["test-smart"]["companion_id"], "fixture")
        self.assertNotIn("fixture-display-record", str(private_data))
        self.assertNotIn("fixture-device-token", str(paired))
        object.__setattr__(self.entry, "data", MappingProxyType(private_data))

        self.runtime[DATA_LIVE]._verarbeiten(DeviceStatus(
            device_id="test-smart", app_connecting_id="fixture", iot_connection_status="CONNECT",
            event_timestamp=int(datetime.now(UTC).timestamp()),
        ))
        result = await service(DOMAIN, SERVICE_OPEN_RECIPE, {"recipe_id": 17}, blocking=True, return_response=True)
        self.assertEqual(result.pop("started"), self.runtime[DATA_LIVE].recipe_requests.by_device["test-smart"].started)
        self.assertEqual(result, {"recipe_id": 17, "title": "Fixture recipe", "status": "awaiting_confirmation"})
        with self.assertRaises(HomeAssistantError):
            await service(DOMAIN, SERVICE_OPEN_RECIPE, {"recipe_id": 17}, blocking=True)
        self.assertEqual(len(self.device_calls), 2)
        pair, send = self.device_calls
        self.assertIsNone(pair[1])
        self.assertEqual(pair[0]["PairingRecord"], code["cipherText"])
        self.assertEqual(send[1], "fixture-device-token")
        self.assertEqual(send[0]["DeviceId"], "test-smart")
        self.assertIsInstance(send[0]["ExecuteInfo"], str)
        execution = json.loads(send[0]["ExecuteInfo"])
        self.assertEqual(execution["command"], 2)
        self.assertEqual(json.loads(execution["data"]),
                         {"RecipeId": 17, "RecipeName": "Fixture recipe", "language": "en-US"})
        live = self.runtime[DATA_LIVE]
        live._verarbeiten(DeviceStatus(device_id="test-smart", app_connecting_id="fixture",
                                       event_timestamp=int(datetime.now(UTC).timestamp()),
                                       extra_info='{"command":2,"isAllowed":true,"recipeID":17}'))
        self.assertEqual(live.recipe_requests.by_device["test-smart"].status, "accepted")

        self.device_http_status = 401
        with self.assertRaises(HomeAssistantError) as rejected:
            await service(DOMAIN, SERVICE_OPEN_RECIPE, {"recipe_id": 17}, blocking=True)
        self.assertEqual(rejected.exception.translation_placeholders, {"reason": "HTTP 401, code 1"})
        self.assertEqual(len(self.device_calls), 3)
        self.assertEqual(live.recipe_requests.by_device["test-smart"].status, "request_failed")
        self.device_http_status = 504
        with self.assertRaises(HomeAssistantError):
            await service(DOMAIN, SERVICE_OPEN_RECIPE, {"recipe_id": 17}, blocking=True)
        with self.assertRaises(HomeAssistantError):
            await service(DOMAIN, SERVICE_OPEN_RECIPE, {"recipe_id": 17}, blocking=True)
        self.assertEqual(len(self.device_calls), 4)
        self.assertEqual(live.recipe_requests.by_device["test-smart"].status, "delivery_unknown")
        live.recipe_requests.close()

    async def test_open_private_recipe_uses_its_owner_and_its_original_id(self):
        self.devices = [{"id": "test-smart", "modelName": "MC3.0"}]
        await self.runtime["coordinator"].async_refresh()
        data = {**self.entry.data, CONF_SMART_PAIRINGS: {
            "test-smart": {"companion_id": "fixture", "token": "fixture-device-token"}}}
        object.__setattr__(self.entry, "data", MappingProxyType(data))
        service = self.hass.services.async_call
        params = {"recipe_id": 18, "connect_if_needed": True}
        saved_recipe = self.private_recipe
        owner_path = "/api/v3/auth/user/recipes/18"

        for error in [(403, 40002), (409, 99999), (503, 40002)]:
            with self.subTest(catalogue_error=error):
                self.catalogue_error = error
                self.requests.clear()
                with self.assertRaises(HomeAssistantError) as failed:
                    await service(DOMAIN, SERVICE_OPEN_RECIPE, params, blocking=True)
                self.assertEqual(failed.exception.translation_key, "catalogue_unavailable")
                self.assertNotIn(owner_path, [path for _, path, _ in self.requests])
                self.assertEqual(self.device_calls, [])

        self.catalogue_error = (409, 40002)
        for record in [None, {**saved_recipe, "status": "draft"}, {**saved_recipe, "id": 19}]:
            with self.subTest(record=record):
                self.private_recipe = record
                self.requests.clear()
                with self.assertRaises(HomeAssistantError) as failed:
                    await service(DOMAIN, SERVICE_OPEN_RECIPE, params, blocking=True)
                self.assertEqual(failed.exception.translation_key, "catalogue_unavailable")
                self.assertIn(("GET", owner_path, "en-US"), self.requests)
                self.assertEqual(self.device_calls, [])

        self.private_recipe = saved_recipe
        live = self.runtime[DATA_LIVE]
        self.addCleanup(live.recipe_requests.close)
        live._verarbeiten(DeviceStatus(device_id="test-smart", app_connecting_id="fixture",
                                       iot_connection_status="CONNECT", event_timestamp=int(datetime.now(UTC).timestamp())))
        self.requests.clear()
        result = await service(DOMAIN, SERVICE_OPEN_RECIPE, params, blocking=True, return_response=True)
        self.assertEqual([path for _, path, _ in self.requests],
                         ["/api/v2/recipes/18", owner_path, "/iot/v1/sendCommand"])
        self.assertEqual(result["status"], "awaiting_confirmation")
        self.assertEqual(result["recipe_id"], 18)
        self.assertEqual(len(self.device_calls), 1)
        command = json.loads(self.device_calls[0][0]["ExecuteInfo"])
        self.assertEqual(json.loads(command["data"]),
                         {"RecipeId": 18, "RecipeName": "Fixture potato soup", "language": "en-US"})
        live._verarbeiten(DeviceStatus(device_id="test-smart", app_connecting_id="fixture",
                                       event_timestamp=int(datetime.now(UTC).timestamp()),
                                       extra_info='{"command":2,"isAllowed":true,"recipeID":18}'))
        self.assertEqual(live.recipe_requests.by_device["test-smart"].status, "accepted")

    async def test_switch_requires_consent_and_a_matching_device_confirmation(self):
        self.devices = [{"id": "test-smart", "modelName": "MC3.0"}]
        await self.runtime["coordinator"].async_refresh()
        data = {**self.entry.data, CONF_SMART_PAIRINGS: {
            "test-smart": {"companion_id": "fixture", "token": "fixture-device-token"}}}
        object.__setattr__(self.entry, "data", MappingProxyType(data))
        service = self.hass.services.async_call
        recipe = {"recipe_id": 17}
        with self.assertRaises(HomeAssistantError) as required:
            await service(DOMAIN, SERVICE_OPEN_RECIPE, recipe, blocking=True)
        self.assertEqual(required.exception.translation_key, "connection_required")
        self.assertEqual(self.device_calls, [])

        switch = {**recipe, "connect_if_needed": True}
        self.connect_reply = DeviceStatus(device_id="test-smart", app_connecting_id="phone",
                                          iot_connection_status="CONNECT",
                                          event_timestamp=int(datetime.now(UTC).timestamp()))
        tracker_module = "custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests"
        with patch(tracker_module + ".CONNECT_WINDOW_SECONDS", 0.02), self.assertRaises(HomeAssistantError) as silent:
            await service(DOMAIN, SERVICE_OPEN_RECIPE, switch, blocking=True)
        self.assertEqual(silent.exception.translation_key, "connection_unconfirmed")
        self.assertEqual([body["Command"] for body, _ in self.device_calls], ["CONNECT"])

        self.connect_reply.app_connecting_id = "fixture"
        result = await service(DOMAIN, SERVICE_OPEN_RECIPE, switch, blocking=True, return_response=True)
        self.assertEqual(result["connection"], "confirmed")
        self.assertEqual(result["status"], "awaiting_confirmation")
        self.assertEqual([body["Command"] for body, _ in self.device_calls], ["CONNECT", "CONNECT", "EXECUTE"])
        self.runtime[DATA_LIVE].recipe_requests.close()

    async def test_kitchen_entities_publish_freshness_without_new_frames(self):
        from custom_components.monsieur_cuisine_cloud.binary_sensor import McCloudConnection
        from custom_components.monsieur_cuisine_cloud.sensor import McKitchenStatus

        self.devices = [{"id": "smart", "modelName": "MC3.0", "iotConnectionStatus": "DISCONNECT"}]
        poll = self.runtime["coordinator"]
        await poll.async_refresh()
        live = self.runtime[DATA_LIVE]
        kitchen = McKitchenStatus(live, "smart")
        other = McKitchenStatus(live, "other")
        connection = McCloudConnection(poll, "smart", live)
        updates = []
        unsubscribe = live.async_add_listener(lambda: updates.append(kitchen.available))
        self.addCleanup(unsubscribe)
        self.addAsyncCleanup(live.async_stop)
        with patch("custom_components.monsieur_cuisine_cloud.coordinator.LIVE_STALE_AFTER",
                   timedelta(milliseconds=20)):
            live._verarbeiten(DeviceStatus(device_id="smart", extra_info=json.dumps({
                "commandType": "running", "remainingTime": 20000, "isUpwardTimer": False})))
            self.assertEqual(kitchen.extra_state_attributes["remaining_seconds"], 20)
            self.assertNotIn("ingredients", kitchen.extra_state_attributes)
            live.recipes["smart"] = {"servingSizes": [{"id": 1, "ingredientGroups": [{"ingredients": [
                {"amount": "200", "unit": "g", "name": "Spinat"}, {"amount": "200", "unit": "g", "name": "Feta"}]}]}]}
            self.assertEqual(kitchen.extra_state_attributes["ingredients"], [
                {"amount": "200", "unit": "g", "name": "Spinat"}, {"amount": "200", "unit": "g", "name": "Feta"}])
            self.assertFalse(other.available)
            self.assertTrue(connection.is_on)
            live._verarbeiten(DeviceStatus(device_id="smart", extra_info=json.dumps({
                "commandType": "step_done", "remainingTime": 20000, "isUpwardTimer": False})))
            self.assertEqual(kitchen.native_value, "step_done")
            self.assertNotIn("remaining_seconds", kitchen.extra_state_attributes)
            await asyncio.sleep(.05)
        self.assertEqual(updates, [True, True, False])
        self.assertIsNone(connection.is_on)
        self.assertIsNotNone(connection.extra_state_attributes["last_usable_at"])

    async def test_notification_blueprint_native_inputs(self):
        from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
        from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
        from homeassistant.util.yaml import load_yaml

        path = Path(__file__).resolve().parents[1] / "blueprints/automation/monsieur_cuisine_cloud/koch_benachrichtigung.yaml"
        raw = await self.hass.async_add_executor_job(load_yaml, str(path))
        blueprint = Blueprint(raw, schema=AUTOMATION_BLUEPRINT_SCHEMA, expected_domain="automation")
        inputs = BlueprintInputs(blueprint, {"use_blueprint": {"input": {
            "kochzustand": "sensor.cook_state", "dienst": "notify.test"}}})
        inputs.validate()
        config = inputs.async_substitute()
        self.assertEqual(config["variables"]["v_language"], "auto")
        self.assertEqual(config["triggers"][0]["entity_id"], "sensor.cook_state")

    async def test_english_mode_display_preserves_legacy_state_keys(self):
        live = self.runtime[DATA_LIVE]
        live.data["fixture"] = DeviceLiveStatus(device_mode="dämpfen")
        english = McLiveMode(live, "fixture", english=True)
        self.assertEqual(english.native_value, "steam")
        self.assertEqual(McLiveMode(live, "fixture").native_value, "dämpfen")
        file = Path(__file__).resolve().parents[1] / "custom_components/monsieur_cuisine_cloud/translations/en.json"
        labels = json.loads(file.read_text())["entity"]["sensor"]["device_mode"]["state"]
        self.assertEqual(set(english.options), set(labels))
        self.assertEqual(labels[english.native_value], "Steam")

    async def test_shopping_calendar_locale_and_local_days(self):
        account = self.runtime[DATA_ACCOUNT]
        client = self.runtime["client"]
        todo = McShoppingList(account, self.entry.entry_id)
        calendar = McWeeklyPlanner(account, client, self.entry.entry_id)
        self.assertTrue(todo.available and calendar.available)
        self.assertEqual([(item.summary, item.status.value) for item in todo.todo_items],
                         [("½ cup peas", "needs_action"), ("2 lemons", "completed")])
        # October 25 has 25 hours in Cyprus. October 24 21:00 UTC is local midnight.
        start = datetime(2026, 10, 24, 21, tzinfo=UTC)
        end = datetime(2026, 10, 25, 22, tzinfo=UTC)
        events = await calendar.async_get_events(self.hass, start, end)
        self.assertEqual([(e.summary, e.start, e.end, e.description) for e in events],
                         [("Pea soup", date(2026, 10, 25), date(2026, 10, 26), "Duration: 30 min")])
        self.assertEqual(len(await calendar.async_get_events(self.hass, start + timedelta(hours=6), end)), 1)
        self.assertTrue(all(lang == "en-US" for _, _, lang in self.requests))
        self.assertEqual(self.requests[-1][1],
                         f"/api/v1/users/weeklyPlanner/detail/{int(start.timestamp())}/{int(end.timestamp())}")
        events = await calendar.async_get_events(self.hass, start, end + timedelta(days=40))
        self.assertEqual([event.summary for event in events], ["Pea soup"])
        first, second = [tuple(map(int, path.rsplit("/", 2)[1:])) for _, path, _ in self.requests[-2:]]
        self.assertEqual(first[1], second[0])
        self.assertLessEqual(first[1] - first[0], 30 * 86400)

        self.planner = {"unexpected": []}
        await account.async_refresh()
        self.assertTrue(todo.available)
        self.assertFalse(calendar.available)
        with self.assertRaises(HomeAssistantError):
            await calendar.async_get_events(self.hass, start, end)
        self.planner = {"weeklyPlanner": []}
        self.shopping = {"unknown": []}
        await account.async_refresh()
        self.assertFalse(todo.available)
        self.assertTrue(calendar.available)
        self.shopping = {"shoppingListRecipes": [], "shoppingListCustomItems": []}
        await account.async_refresh()
        self.assertTrue(todo.available)
        self.assertEqual(todo.todo_items, [])

        today = date.today()
        d1 = (today + timedelta(days=1)).isoformat()
        d2 = (today + timedelta(days=2)).isoformat()
        await self.hass.services.async_call(
            DOMAIN, "add_to_weekly_planner", {"recipe_id": 18, "date": d1},
            blocking=True, return_response=True)
        await self.hass.services.async_call(
            DOMAIN, "move_in_weekly_planner", {"entry_id": 2, "date": d2},
            blocking=True, return_response=True)
        await self.hass.services.async_call(
            DOMAIN, "remove_from_weekly_planner", {"entry_id": 2},
            blocking=True, return_response=True)
        self.assertEqual(self.planner_writes, [
            ("POST", {"recipeId": 18, "plannedTime": f"{d1} 00:00:00"}),
            ("PATCH", [{"id": 2, "plannedTime": f"{d2} 00:00:00", "status": True}]),
            ("PATCH", [{"id": 2, "status": False}]),
        ])

    async def test_private_import_verifies_image_ingredients_and_steps(self):
        image = base64.b64encode(bytes.fromhex("ffd8ffe0ffd9")).decode()
        cover = {"details":image, "thumbnail":image, "ai_generated":True}
        fields = {"recipe":{"name":"Peas", "recipeIngredient":["100 g peas"],
                            "recipeInstructions":"Add peas."}, "private_cover":cover}
        with patch.object(self.runtime["client"], "upload_cover", AsyncMock(side_effect=[20,21])) as upload:
            # The manufacturer refuses a private recipe without both times. Nothing is uploaded or written.
            for times in ({}, {"totalTime": "PT20M"}, {"prepTime": "PT5M"}):
                with self.subTest(times=times), self.assertRaises(HomeAssistantError) as refused:
                    await self.hass.services.async_call(
                        DOMAIN, SERVICE_SEND_RECIPE, {**fields, "recipe": {**fields["recipe"], **times}},
                        blocking=True, return_response=True)
                self.assertEqual(str(refused.exception), "recipe_times_required")
            upload.assert_not_called()
            self.assertEqual(self.writes, [])
            fields["recipe"].update(prepTime="PT5M", totalTime="PT20M")
            result = await self.hass.services.async_call(DOMAIN, SERVICE_SEND_RECIPE, fields,
                                                         blocking=True, return_response=True)
        self.assertEqual(result["status"], "private-publish")
        self.assertEqual(self.writes[0]["servingSizes"][0]["preparationTime"], 5)
        self.assertEqual(self.writes[0]["servingSizes"][0]["readyInTime"], 20)
        self.assertEqual(self.writes[0]["thumbnail"]["landscapeMediaId"], 21)
        # One create, then one private save of the same recipe with both images kept.
        self.assertEqual([path for method, path, _ in self.requests if method in ("POST", "PUT")],
                         ["/api/v3/auth/user/recipes/", "/api/v3/auth/user/recipes/123"])
        self.assertEqual(len(self.writes), 2)
        self.assertEqual(self.writes[1]["status"], "private-publish")
        for field in ("thumbnail", "detailsImage"):
            self.assertEqual(self.writes[1][field], self.writes[0][field])

    async def test_private_without_photo_uses_default_cover_and_opens_on_smart(self):
        import struct
        from inspect import unwrap
        from homeassistant.core import Context
        from custom_components.monsieur_cuisine_cloud.recipe_panel import panel_command

        def jpeg_size(data: bytes) -> tuple[int, int]:
            self.assertTrue(data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"))
            pos = 2
            while pos < len(data) - 2:
                marker = data[pos + 1]
                length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
                if marker == 0xC0:
                    height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
                    return width, height
                pos += 2 + length
            self.fail("Missing SOF0 marker")

        self.devices = [{"id": "test-smart", "modelName": "MC3.0"}]
        await self.runtime["coordinator"].async_refresh()
        data = {**self.entry.data, CONF_SMART_PAIRINGS: {
            "test-smart": {"companion_id": "fixture", "token": "fixture-device-token"}}}
        object.__setattr__(self.entry, "data", MappingProxyType(data))
        live = self.runtime[DATA_LIVE]
        self.addCleanup(live.recipe_requests.close)
        live._verarbeiten(DeviceStatus(device_id="test-smart", app_connecting_id="fixture",
                                       iot_connection_status="CONNECT",
                                       event_timestamp=int(datetime.now(UTC).timestamp())))

        recipe = {"name": "Quick peas", "prepTime": "PT5M", "totalTime": "PT15M",
                  "recipeIngredient": ["200 g peas"], "recipeInstructions": "Cook 5 min / 100 °C / speed 1."}
        uploaded = []

        async def record_upload(image: bytes, role: str) -> int:
            uploaded.append((role, image))
            return 30 if role == "details" else 31

        service = self.hass.services.async_call
        with patch.object(self.runtime["client"], "upload_cover", side_effect=record_upload):
            saved = await service(DOMAIN, SERVICE_SEND_RECIPE, {"recipe": recipe, "private": True},
                                  blocking=True, return_response=True)
        self.assertEqual(saved["recipe_id"], 123)
        self.assertEqual(saved["status"], "private-publish")
        self.assertEqual([role for role, _ in uploaded], ["details", "thumbnail"])
        self.assertEqual(jpeg_size(uploaded[0][1]), (1560, 945))
        self.assertEqual(jpeg_size(uploaded[1][1]), (780, 473))
        self.assertFalse(self.writes[0]["detailsImage"]["landscapeIsAiGenerated"])
        self.assertFalse(self.writes[0]["thumbnail"]["landscapeIsAiGenerated"])

        # Second call: open the newly created private recipe straight on the Smart.
        opened = await service(DOMAIN, SERVICE_OPEN_RECIPE, {"recipe_id": saved["recipe_id"]},
                               blocking=True, return_response=True)
        self.assertEqual(opened["recipe_id"], 123)
        self.assertEqual(opened["title"], "Quick peas")
        self.assertEqual(opened["status"], "awaiting_confirmation")
        self.assertEqual(len(self.device_calls), 1)
        execution = json.loads(self.device_calls[0][0]["ExecuteInfo"])
        self.assertEqual(json.loads(execution["data"]),
                         {"RecipeId": 123, "RecipeName": "Quick peas", "language": "en-US"})

        # Panel save with private=True and no photo uses the same default-cover path.
        connection = Mock()
        connection.user = Mock(is_admin=True, id="panel-user")
        connection.context.return_value = Context(user_id=connection.user.id)
        self.hass.auth = Mock()
        self.hass.auth.async_get_user = AsyncMock(return_value=connection.user)
        self.runtime["coordinator"].async_request_refresh = AsyncMock()

        async def command(action, **values):
            await unwrap(panel_command)(self.hass, connection, {
                "id": 1, "account": self.entry.entry_id, "query": "", "page": 1,
                "action": action, **values})
            return connection.send_result.call_args.args[1]

        preview = await command("preview", recipe=recipe)
        uploaded.clear()
        with patch.object(self.runtime["client"], "upload_cover", side_effect=record_upload):
            panel_saved = await command("save", token=preview["token"], private=True)
        self.assertEqual(panel_saved["status"], "private-publish")
        self.assertEqual([role for role, _ in uploaded], ["details", "thumbnail"])

    async def test_panel_frozen_preview_and_recovery_after_lost_reply(self):
        from inspect import unwrap
        from homeassistant.core import Context
        from custom_components.monsieur_cuisine_cloud.recipe_panel import panel_command

        connection = Mock()
        connection.user = Mock(is_admin=True, id="panel-user")
        connection.context.return_value = Context(user_id=connection.user.id)
        self.hass.auth = Mock()
        self.hass.auth.async_get_user = AsyncMock(return_value=connection.user)
        self.runtime["coordinator"].async_request_refresh = AsyncMock()

        async def command(action, **values):
            await unwrap(panel_command)(self.hass, connection, {
                "id": 1, "account": self.entry.entry_id, "query": "", "page": 1,
                "action": action, **values})
            return connection.send_result.call_args.args[1]

        shopping = self.runtime[DATA_ACCOUNT].data["shopping"]
        shopping["shoppingListRecipes"][0]["recipe"].update(id=99, name="Classic lángos")
        for query in ("lang", "langos", "LÁNGOS"):
            matches = await command("search", query=query)
            self.assertIn((99, "Classic lángos"), [(r["id"], r["title"]) for r in matches["items"]])
        original = shopping["shoppingListRecipes"][0]
        extra = [{"recipe": {"id": n, "name": f"Soup {n:02}", "duration": 25}} for n in range(1, 34)]
        shopping["shoppingListRecipes"].extend(extra + [extra[0]])
        try:
            first = await command("search", query="soup")
            second = await command("search", query="soup", page=2)
            self.assertEqual(first["total"], 33)
            self.assertEqual(len(first["items"]), 30)
            self.assertEqual([r["id"] for r in second["items"]], [31,32,33])
            self.assertEqual(first["items"][0]["duration"], 25)
        finally:
            shopping["shoppingListRecipes"] = [original]
        full = await command("search", query="soup", include_catalog=True)
        self.assertFalse(full["incomplete"])
        green, pea = full["items"]
        self.assertEqual((green["favorite"], green["catalog_source"]), (True, "community"))
        self.assertEqual((pea["favorite"], pea["source"]), (False, "official"))
        favourites = await command("list_recipes", list_id=0)
        self.assertEqual([(r["id"], r["title"], r["translation_id"]) for r in favourites["items"]],
                         [(17, "Green soup", 1017)])
        self.assertFalse(favourites["has_more"])
        client = self.runtime["client"]
        with patch.object(client, "add_recipes_to_list", AsyncMock()) as add, \
                patch.object(client, "remove_recipes_from_list", AsyncMock()) as remove, \
                patch.object(client, "get_own_recipe", AsyncMock(return_value={"id": 3, "translationId": 1003})):
            await command("list_add", list_id=0, recipe_id=3)
            add.assert_awaited_once_with([1003], list_id=0)
            await command("list_remove", list_id=0, translation_id=1017)
            remove.assert_awaited_once_with([1017], list_id=0)
        # A new photo for an own recipe: read, upload both sizes, save with the new media IDs.
        jpeg = base64.b64encode(b"\xff\xd8\xff" + b"0" * 32 + b"\xff\xd9").decode()
        stored = {"id": 3, "title": "Soup", "status": "private-publish", "languageLocale": "de-DE",
                  "servingSizes": [{"id": 9, "amount": 2, "unit": "Portionen", "preparationTime": 5,
                                    "readyInTime": 20, "ingredientGroups": [], "steps": []}],
                  "thumbnail": {"landscapeMedia": {"url": "https://fixture.invalid/new.jpg"}}}
        with patch.object(client, "get_own_recipe", AsyncMock(return_value=stored)), \
                patch.object(client, "upload_cover", AsyncMock(side_effect=[41, 42])) as upload, \
                patch.object(client, "update_recipe", AsyncMock()) as update:
            changed = await command("cover", recipe_id=3, private_cover={"details": jpeg, "thumbnail": jpeg})
        self.assertEqual(changed, {"image": "https://fixture.invalid/new.jpg", "status": "private-publish"})
        self.assertEqual([c.args[1] for c in upload.await_args_list], ["details", "thumbnail"])
        sent = update.await_args.args[1]
        self.assertEqual((sent["detailsImage"]["landscapeMediaId"], sent["thumbnail"]["landscapeMediaId"]), (41, 42))
        self.assertEqual(sent["status"], "private-publish")
        # Without a picture the title cover is drawn again; a recipe with more than we rebuild is refused.
        with patch.object(client, "get_own_recipe", AsyncMock(return_value=stored)), \
                patch.object(client, "upload_cover", AsyncMock(side_effect=[43, 44])) as upload, \
                patch.object(client, "update_recipe", AsyncMock()):
            await command("cover", recipe_id=3)
        self.assertTrue(upload.await_args_list[0].args[0].startswith(b"\xff\xd8\xff"))
        # A draft is published privately with the picture it already has.
        draft = {**stored, "status": "draft", "thumbnail": {"landscapeMedia": {"id": 7, "url": "https://fixture.invalid/new.jpg"}},
                 "detailsImage": {"landscapeMedia": {"id": 8}}}
        with patch.object(client, "get_own_recipe", AsyncMock(return_value=draft)), \
                patch.object(client, "upload_cover", AsyncMock()) as upload, \
                patch.object(client, "update_recipe", AsyncMock()) as update:
            await command("cover", recipe_id=3, private=True)
        upload.assert_not_awaited()
        sent = update.await_args.args[1]
        self.assertEqual((sent["status"], sent["detailsImage"]["landscapeMediaId"], sent["thumbnail"]["landscapeMediaId"]),
                         ("private-publish", 8, 7))
        two_sizes = {**stored, "servingSizes": stored["servingSizes"] * 2}
        with patch.object(client, "get_own_recipe", AsyncMock(return_value=two_sizes)), \
                patch.object(client, "update_recipe", AsyncMock()) as update, self.assertRaises(HomeAssistantError):
            await command("cover", recipe_id=3)
        update.assert_not_awaited()
        # The editor: read the fields, change them, and the pictures and status stay.
        full_stored = {**draft, "status": "private-publish", "title": "Kaese", "servingSizes": [{
            "id": 9, "amount": 2, "unit": "Portionen", "preparationTime": 5, "readyInTime": 20,
            "ingredientGroups": [{"id": 4, "name": "Zutaten", "ingredients": [{"name": "Kaese", "amount": "100", "unit": "g"}]}],
            "steps": [{"title": "Mixen", "description": "Alles mixen.", "mode": {"type": "customized", "modeSetting": None,
                       "deviceSettings": [{"order": 0, "temperature": 90, "speed": 2, "time": 60, "clockwise": False}]}}]}]}
        with patch.object(client, "get_own_recipe", AsyncMock(return_value=full_stored)), \
                patch.object(client, "update_recipe", AsyncMock()) as update:
            view = await command("recipe_get", recipe_id=3)
            self.assertEqual((view["title"], view["editable"], view["steps"][0]["setting"]["temperature"]),
                             ("Kaese", True, 90))
            changed_view = {key: view[key] for key in ("title", "description", "servings", "serving_unit",
                                                       "preparation_min", "ready_in_min", "groups", "steps")}
            changed_view["title"] = "Käse"
            await command("recipe_save", recipe_id=3, recipe=changed_view)
        sent = update.await_args.args[1]
        self.assertEqual((sent["title"], sent["status"], sent["thumbnail"]["landscapeMediaId"]), ("Käse", "private-publish", 7))
        step = sent["servingSizes"][0]["steps"][0]["mode"]["deviceSettings"][0]
        self.assertEqual((step["temperature"], step["speed"], step["time"], step["clockwise"]), (90, 2, 60, False))
        # Chosen recipes go on the shopping list with their serving size; listed ones are skipped.
        size = {"servingSizes": [{"id": 3, "amount": 4}]}
        with patch.object(client, "get_recipe", AsyncMock(return_value=size)), \
                patch.object(client, "add_shopping_recipe", AsyncMock()) as add, \
                patch.object(self.runtime["account"], "async_refresh", AsyncMock()), \
                patch.object(self.runtime["account"], "data", {"shopping": {"shoppingListRecipes": []}}):
            done = await command("shopping_add", recipe_ids=[501, 501, 502])
        self.assertEqual([call.args for call in add.await_args_list], [(501, "3"), (502, "3")])
        self.assertEqual((done["lidl"]["added"], done["lidl"]["failed"], done["lidl"]["skipped"]), (2, 0, 0))
        # Both lists: the Home Assistant list is filled even when the cloud refuses.
        McApiError = sys.modules[type(client).__module__].McApiError
        weighed = {"name": "Suppe", "servingSizes": [{"id": 3, "ingredientGroups": [
            {"ingredients": [{"amount": "100", "unit": "g", "name": "Linsen"}]}]}]}
        self.hass.states.async_set("todo.einkauf", "0", {"supported_features": 127})
        added = []

        async def add_item(call):
            added.append(call.data["item"])

        async def get_items(call):
            return {"todo.einkauf": {"items": []}}

        self.hass.services.async_register("todo", "add_item", add_item)
        self.hass.services.async_register("todo", "get_items", get_items, supports_response=SupportsResponse.ONLY)
        registry = MagicMock(async_get=MagicMock(return_value=None))
        with patch("homeassistant.helpers.entity_registry.async_get", return_value=registry), \
                patch.object(client, "get_recipe", AsyncMock(return_value=weighed)), \
                patch.object(client, "add_shopping_recipe", AsyncMock(side_effect=McApiError(400, 1))), \
                patch.object(self.runtime["account"], "async_refresh", AsyncMock()), \
                patch.object(self.runtime["account"], "data", {"shopping": {"shoppingListRecipes": []}}):
            done = await command("shopping_add", recipe_ids=[501, 502], targets=["local", "lidl"], target="todo.einkauf")
        self.assertEqual((added, done["local"]["added"], done["lidl"]["error"]),
                         (["200 g Linsen"], 1, "shopping_write_failed"))
        # One recipe for another number of servings: 100 g for 2 become 300 g for 6.
        scaled = {"name": "Suppe", "servingSizes": [{"id": 3, "amount": 2, "ingredientGroups": [{"ingredients": [
            {"amount": "100", "unit": "g", "name": "Linsen"}]}]}]}
        added.clear()
        with patch("homeassistant.helpers.entity_registry.async_get", return_value=registry), \
                patch.object(client, "get_recipe", AsyncMock(return_value=scaled)):
            await command("shopping_add", recipe_ids=[504], targets=["local"], target="todo.einkauf", servings=6)
        self.assertEqual(added, ["300 g Linsen"])
        with self.assertRaises(HomeAssistantError):  # one number of servings fits one recipe only
            await command("shopping_add", recipe_ids=[504, 505], targets=["local"], target="todo.einkauf", servings=6)
        # Option: staples such as salt stay off the list.
        salty = {"name": "Suppe", "servingSizes": [{"id": 3, "ingredientGroups": [{"ingredients": [
            {"amount": "100", "unit": "g", "name": "Linsen"}, {"amount": "1", "unit": "TL", "name": "Salz"}]}]}]}
        added.clear()
        with patch.object(self.hass.config_entries, "async_get_entry",
                          MagicMock(return_value=MagicMock(options={"skip_staples": True, "list_style": "lines"}))), \
                patch("homeassistant.helpers.entity_registry.async_get", return_value=registry), \
                patch.object(client, "get_recipe", AsyncMock(return_value=salty)):
            done = await command("shopping_add", recipe_ids=[503], targets=["local"], target="todo.einkauf")
        self.assertEqual((added, done["local"]["skipped_staples"]), (["100 g Linsen"], 1))
        # A catalogue recipe can be read with its device settings; nothing is written.
        catalogue = {"id": 5, "name": "Linsen &amp; mehr", "source": "official", "averageRating": 4.4,
                     "servingSizes": [{"id": 1, "amount": 4, "ingredientGroups": [
                         {"ingredients": [{"amount": "250", "unit": "g", "name": "Linsen"}]}],
                         "steps": [{"title": "Kochen", "description": "Kochen.", "mode": {"type": "customized"}}]}]}
        with patch.object(client, "get_recipe", AsyncMock(return_value=catalogue)):
            shown = await command("catalog_get", recipe_id=5)
        self.assertEqual(shown["ingredient_rows"], [{"amount": "250", "unit": "g", "name": "Linsen"}])
        self.assertEqual((shown["title"], shown["ingredients"], shown["ratings"], shown["steps"][0]["mode"]),
                         ("Linsen & mehr", ["250 g Linsen"], {"averageRating": 4.4}, {"type": "customized"}))
        # Trashed recipes are counted by the cloud but not returned: count and page what is there.
        pages = [{"total": 37, "recipes": [{"id": n, "title": f"R{n}"} for n in range(1, 12)]},
                 {"total": 37, "recipes": [{"id": n, "title": f"R{n}"} for n in range(12, 15)]}]
        with patch.object(client, "list_own_recipes", AsyncMock(side_effect=pages)):
            listed = await command("search", query="")
        self.assertEqual((len(listed["items"]), listed["total"], listed["has_more"]), (14, 14, False))
        # Deleting moves an own recipe to the trash; anything unreadable is left alone.
        with patch.object(client, "get_own_recipe", AsyncMock(return_value=full_stored)), \
                patch.object(client, "trash_recipe", AsyncMock()) as trash:
            self.assertEqual(await command("recipe_delete", recipe_id=3), {"deleted": 3})
        trash.assert_awaited_once_with(3)
        with patch.object(client, "get_own_recipe", AsyncMock(side_effect=KeyError)), \
                patch.object(client, "trash_recipe", AsyncMock()) as trash, self.assertRaises(HomeAssistantError):
            await command("recipe_delete", recipe_id=3)
        trash.assert_not_awaited()
        # A new recipe from the four steps: a draft first, then picture and private status.
        info = await command("recipe_new")
        english = client.language.startswith("en")
        self.assertEqual([row["id"] for row in info["options"]["difficulties"]], [22, 16, 20] if english else [142, 99, 104])
        level, category = info["options"]["difficulties"][0]["id"], info["options"]["categories"][4]["id"]
        new_recipe = {"title": "Linsen", "description": "", "servings": 2, "serving_unit": "Portionen",
                      "preparation_min": 5, "ready_in_min": 25, "complexity_id": level, "category_ids": [category],
                      "groups": [{"name": "", "ingredients": [{"name": "Brühe", "amount": "1,5", "unit": "ml"},
                                                              {"name": "Linsen", "amount": "0,2", "unit": "kg"}]}],
                      "steps": [{"title": "", "description": "Kochen.", "setting": None}]}
        with self.assertRaises(HomeAssistantError):
            await command("recipe_create", private=True, recipe={**new_recipe, "steps": []})
        with self.assertRaises(HomeAssistantError):
            await command("recipe_create", recipe={**new_recipe, "complexity_id": 5})
        self.assertFalse(self.writes)
        with patch.object(client, "upload_cover", AsyncMock(side_effect=[51, 52])):
            made = await command("recipe_create", private=True, recipe=new_recipe)
        self.assertEqual((made["recipe_id"], made["status"], made["complete"]), (123, "private-publish", True))
        self.assertEqual([write["status"] for write in self.writes], ["draft", "private-publish"])
        size = self.writes[-1]["servingSizes"][0]
        self.assertEqual([(i["name"], i["amount"], i["unit"]) for i in size["ingredientGroups"][0]["ingredients"]],
                         [("Brühe (ml)", "1.5", ""), ("Linsen", "200", "g")])
        self.assertEqual((size["ingredientGroups"][0]["name"], size["steps"][0]["title"]), ("Ingredients" if english else "Zutaten", "Kochen."))
        self.assertEqual((self.writes[-1]["categoryIds"], self.writes[-1]["thumbnail"]["landscapeMediaId"]), ([category], 52))
        # A failure after the first write is reported, not raised, so nothing is created twice.
        self.writes.clear()
        with patch.object(client, "upload_cover", AsyncMock(side_effect=TimeoutError)):
            half = await command("recipe_create", private=True, recipe=new_recipe)
        self.assertEqual((half["recipe_id"], half["status"], half["complete"], len(self.writes)), (123, "draft", False, 1))
        self.writes.clear()
        groups = await command("shopping")
        self.assertEqual(groups["recipes"][0]["name"], "Classic lángos")
        url = str(self.server.make_url("/soup"))
        preview = await command("preview", url=url)
        self.assertIn("Soup", preview["preview"])
        self.assertFalse(self.writes)
        result = await command("save", token=preview["token"])
        self.assertEqual(result["recipe_id"], 123)
        with self.assertRaises(HomeAssistantError):
            await command("save", token=preview["token"])
        self.assertEqual([r[1] for r in self.requests].count("/soup"), 1)
        self.assertEqual(len(self.writes), 1)
        self.page_recipe_title = " Soup  "
        preview = await command("preview", url=url)
        create_recipe = self.runtime["client"].create_recipe

        async def lose_reply_after_write(payload):
            await create_recipe(payload)
            raise TimeoutError

        with patch.object(self.runtime["client"], "create_recipe", side_effect=lose_reply_after_write):
            # A lost reply is reported as an incomplete save; the journal keeps the draft to reconcile.
            with self.assertRaises(HomeAssistantError) as lost:
                await command("save", token=preview["token"])
            self.assertEqual(lost.exception.translation_key, "recipe_save_failed")
        # Recreate the Store object as after an integration restart.
        self.hass.data.pop(DOMAIN + "_draft_journals")
        state = await command("search")
        self.assertEqual(state["pending"]["title"].strip(), "Soup")
        another = await command("preview", url=url)
        with self.assertRaises(HomeAssistantError):
            await command("save", token=another["token"])
        with self.assertRaises(HomeAssistantError):
            await command("recover", token="old")
        self.assertNotIn("token", state["pending"])
        review = await command("search", query="Soup")
        await command("recover", token=review["pending"]["token"])
        self.assertIsNone((await command("search"))["pending"])
        self.assertEqual(len(self.writes), 2)  # Two reviewed saves, zero automatic retries.

    async def test_panel_private_account_access_and_media(self):
        from inspect import unwrap
        from homeassistant.exceptions import Unauthorized
        from custom_components.monsieur_cuisine_cloud.recipe_panel import _summary, panel_command

        image = "https://example.invalid/cover"
        for field in ({"landscapeMedia": {"url": image}}, {"landscape": image}, image):
            self.assertEqual(_summary({"thumbnail":field})["image"], image)
        self.assertIsNone(_summary({"thumbnail":{"landscapeMedia":{"url":"javascript:alert(1)"}}})["image"])
        connection = Mock()
        connection.user.is_admin = False
        permissions = connection.user.permissions
        permissions.check_entity.side_effect = lambda entity, policy: policy == "read"
        registry = Mock()
        registry.async_get_entity_id.return_value = "sensor.own"
        with patch("custom_components.monsieur_cuisine_cloud.recipe_panel.er.async_get", return_value=registry):
            command = unwrap(panel_command)
            await command(self.hass, connection, {"id":1, "action":"accounts"})
            [account] = connection.send_result.call_args.args[1]
            self.assertEqual(account["id"], self.entry.entry_id)
            self.assertFalse(account["write"])
            with self.assertRaises(Unauthorized):
                await command(self.hass, connection, {"id":2,"action":"save","account":self.entry.entry_id})
            permissions.check_entity.side_effect = lambda *_: False
            await command(self.hass, connection, {"id":3,"action":"accounts"})
            self.assertEqual(connection.send_result.call_args.args[1], [])
            before = len(self.requests)
            with self.assertRaises(Unauthorized):
                await command(self.hass, connection, {"id":4,"action":"search","account":self.entry.entry_id})
            self.assertEqual(len(self.requests), before)

    async def test_shopping_list_ticks_deletes_and_clears_through_the_app_routes(self):
        from homeassistant.components.todo import TodoItem, TodoItemStatus
        from custom_components.monsieur_cuisine_cloud.todo import McShoppingList
        account = self.runtime[DATA_ACCOUNT]
        todo = McShoppingList(account, self.entry.entry_id, client=self.runtime["client"])
        todo.hass = self.hass
        peas, lemons = todo.todo_items
        await todo.async_update_todo_item(TodoItem(uid=peas.uid, summary=peas.summary, status=TodoItemStatus.COMPLETED))
        # The entity reloads the list itself right after writing.
        self.assertEqual(self.list_writes[-1], ("PATCH", "recipes/41/ingredients/7", {"isTicked": True}))
        self.assertEqual(todo.todo_items[0].status, TodoItemStatus.COMPLETED)
        with self.assertRaises(HomeAssistantError) as renamed:
            await todo.async_update_todo_item(TodoItem(uid=lemons.uid, summary="limes", status=TodoItemStatus.COMPLETED))
        self.assertEqual(renamed.exception.translation_key, "shopping_rename_unsupported")
        with self.assertRaises(HomeAssistantError) as recipe_line:
            await todo.async_delete_todo_items([todo.todo_items[0].uid])
        self.assertEqual(recipe_line.exception.translation_key, "shopping_delete_recipe_line")
        with self.assertRaises(HomeAssistantError) as unknown:
            await todo.async_update_todo_item(TodoItem(uid="r:404", summary=None, status=TodoItemStatus.COMPLETED))
        self.assertEqual(unknown.exception.translation_key, "shopping_item_unknown")
        await todo.async_delete_todo_items([lemons.uid])
        self.assertEqual(self.list_writes[-1], ("DELETE", "customItems/9", None))
        # Panel actions: a foreign or missing recipe id and a stale or missing list version write nothing.
        from inspect import unwrap
        from custom_components.monsieur_cuisine_cloud.recipe_panel import panel_command
        connection = Mock()
        connection.user = Mock(is_admin=True, id="panel-user")
        registry = Mock()
        registry.async_get_entity_id.return_value = "todo.shopping"
        self.enterContext(patch("custom_components.monsieur_cuisine_cloud.recipe_panel.er.async_get", return_value=registry))

        async def command(action, **values):
            await unwrap(panel_command)(self.hass, connection, {"id": 1, "account": self.entry.entry_id, "query": "",
                                                                 "page": 1, "action": action, **values})
            return connection.send_result.call_args.args[1]

        writes = len(self.list_writes)
        for values in ({"recipe_item": 999}, {}):
            with self.assertRaises(HomeAssistantError) as refused:
                await command("remove_recipe", **values)
            self.assertEqual(refused.exception.translation_key, "shopping_list_changed")
        for values in ({"version": "stale"}, {}):
            with self.assertRaises(HomeAssistantError):
                await command("clear", **values)
        self.assertEqual(len(self.list_writes), writes)
        await command("remove_recipe", recipe_item=41)
        version = (await command("shopping"))["version"]
        await command("clear", version=version)
        self.assertEqual(self.list_writes[-2:], [("DELETE", "recipes/41", None), ("DELETE", "all", None)])

    async def test_copy_shopping_list_to_a_household_todo_without_duplicates(self):
        from homeassistant.core import SupportsResponse
        items, calls = [], []

        async def get_items(call):
            snapshot = [dict(item) for item in items]
            await asyncio.sleep(0.01)  # let a parallel copy read the same state if nothing serializes them
            return {"todo.household": {"items": snapshot}}

        async def add_item(call):
            calls.append(("add", call.data["item"]))
            items.append({"uid": f"u{len(items)}", "summary": call.data["item"],
                          "description": call.data["description"], "status": "needs_action"})

        async def update_item(call):
            calls.append(("update", call.data["item"], call.data["rename"]))

        self.hass.services.async_register("todo", "get_items", get_items, supports_response=SupportsResponse.ONLY)
        self.hass.services.async_register("todo", "add_item", add_item)
        self.hass.services.async_register("todo", "update_item", update_item)
        self.hass.states.async_set("todo.household", "0", {"supported_features": 127})
        service = self.hass.services.async_call
        data = {"target": "todo.household"}
        preview = await service(DOMAIN, "copy_shopping_list", {**data, "dry_run": True}, blocking=True, return_response=True)
        self.assertEqual((preview["added"], calls), (1, []))
        # Two copies at the same time (panel and an automation) add the item once.
        first, twin = await asyncio.gather(*(service(DOMAIN, "copy_shopping_list", data, blocking=True, return_response=True)
                                             for _ in range(2)))
        self.assertEqual(sorted([first["added"], twin["added"]]), [0, 1])
        if not first["added"]:
            first = twin
        self.assertEqual(calls, [("add", "½ cup peas")])
        self.assertIn(f"monsieur-cuisine:{self.entry.entry_id}:peas", items[0]["description"])
        again = await service(DOMAIN, "copy_shopping_list", data, blocking=True, return_response=True)
        self.assertEqual((again["added"], again["updated"], again["unchanged"]), (0, 0, 1))
        account = self.runtime[DATA_ACCOUNT]
        for recipe in self.shopping["shoppingListRecipes"]:
            for row in recipe["recipe"]["ingredients"]:
                if row.get("name") == "peas":
                    row["amount"] = "1"
        await account.async_refresh()
        changed = await service(DOMAIN, "copy_shopping_list", data, blocking=True, return_response=True)
        self.assertEqual((changed["added"], changed["updated"]), (0, 1))
        self.assertEqual(calls[-1], ("update", "u0", "1 cup peas"))
        self.hass.states.async_set("todo.plain", "0", {"supported_features": 1})
        with self.assertRaises(HomeAssistantError) as refused:
            await service(DOMAIN, "copy_shopping_list", {"target": "todo.plain"}, blocking=True, return_response=True)
        self.assertEqual(refused.exception.translation_key, "copy_target_unsupported")
        # The integration's own list (tick and delete only) is never a copy target.
        self.hass.states.async_set("todo.own", "0", {"supported_features": 6})
        with self.assertRaises(HomeAssistantError) as own:
            await service(DOMAIN, "copy_shopping_list", {"target": "todo.own"}, blocking=True, return_response=True)
        self.assertEqual(own.exception.translation_key, "copy_target_unsupported")

    async def test_recipe_links_reach_only_public_addresses(self):
        from custom_components.monsieur_cuisine_cloud.recipe_fetch import check_public
        for host in ("127.0.0.1", "192.168.1.10", "10.0.0.1", "169.254.169.254", "100.64.0.1", "::1", "::ffff:127.0.0.1",
                     "64:ff9b::7f00:1", "fec0::1", "2002:c0a8:10a::1", "2001:0:4136:e378:8000:63bf:3fff:fdd2",
                     "224.0.0.1", "0.0.0.0", "not-an-address"):
            self.assertFalse(self.address_allowed(host), host)
        self.assertTrue(self.address_allowed("8.8.8.8"))
        for url in ("http://192.168.1.10/recipe", "ftp://example.com/x", "http://exa mple.com/x"):
            with self.assertRaises(HomeAssistantError, msg=url):
                await check_public(self.hass, url)
        await check_public(self.hass, "https://8.8.8.8/recipe")
        # The connection's own name resolution keeps public addresses only (no rebinding to a local one).
        from custom_components.monsieur_cuisine_cloud.recipe_fetch import PublicResolver
        resolver = PublicResolver()
        resolver._inner = Mock(resolve=AsyncMock(return_value=[{"host": "10.0.0.1"}, {"host": "8.8.8.8"}]))
        self.assertEqual(await resolver.resolve("recipes.example"), [{"host": "8.8.8.8"}])
        resolver._inner.resolve.return_value = [{"host": "192.168.1.2"}]
        with self.assertRaises(OSError):
            await resolver.resolve("recipes.example")
        # A redirect is checked again before it is followed.
        with self.assertRaises(HomeAssistantError) as hop:
            await self.hass.services.async_call(DOMAIN, SERVICE_SEND_RECIPE, {
                "url": str(self.server.make_url("/hop")), "dry_run": True}, blocking=True, return_response=True)
        self.assertEqual(hop.exception.translation_key, "recipe_page_not_public")

    async def test_service_preview_write_and_explicit_account(self):
        service = self.hass.services.async_call
        data = {"recipe": {"@type": "Recipe", "name": "Soup", "recipeInstructions": ["30 sec/speed 5"]},
                "dry_run": True}
        result = await service(DOMAIN, SERVICE_SEND_RECIPE, data, blocking=True, return_response=True)
        self.assertEqual(result["steps"][0]["setting"], "30 sec / speed 5")
        url_data = {"url": str(self.server.make_url("/soup")), "dry_run": True}
        imported = await service(DOMAIN, SERVICE_SEND_RECIPE, url_data, blocking=True, return_response=True)
        self.assertEqual(imported["steps"][0], {"title": "Mix", "setting": "30 sec / speed 5"})
        self.assertFalse(self.writes)
        other = Mock(entry_id="second-account", state=ConfigEntryState.LOADED,
                     runtime_data={**self.runtime, "client": Mock()})
        self.hass.config_entries.async_entries.return_value.append(other)
        with self.assertRaises(HomeAssistantError):
            await service(DOMAIN, SERVICE_SEND_RECIPE, data, blocking=True, return_response=True)
        self.runtime["coordinator"].async_request_refresh = AsyncMock()
        data.update(dry_run=False, config_entry_id=self.entry.entry_id)
        result = await service(DOMAIN, SERVICE_SEND_RECIPE, data, blocking=True, return_response=True)
        self.assertEqual(result["recipe_id"], 123)
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.writes[0]["languageLocale"], "en-US")
        self.assertEqual(self.writes[0]["status"], "draft")
        self.runtime["coordinator"].async_request_refresh.assert_awaited_once()

        # Update exactly the newly returned account draft, before private completion.
        data["recipe_id"] = result["recipe_id"]
        updated = await service(DOMAIN, SERVICE_SEND_RECIPE, data, blocking=True, return_response=True)
        self.assertEqual(updated["recipe_id"], result["recipe_id"])
        writes = [(method, path) for method, path, _ in self.requests if method in ("POST", "PUT")]
        self.assertEqual(writes, [("POST", "/api/v3/auth/user/recipes/"),
                                  ("PUT", "/api/v3/auth/user/recipes/123")])
        self.assertEqual(self.writes[0]["servingSizes"][0]["steps"], self.writes[1]["servingSizes"][0]["steps"])


class PhotoAITask(IsolatedAsyncioTestCase):
    """The photo functions use the public AI Task call of the supported Home Assistant version (H025, H026)."""

    async def test_the_public_call_gets_the_photo_and_checks_the_user(self):
        from homeassistant import auth, bootstrap, loader
        from homeassistant.auth.const import GROUP_ID_READ_ONLY
        from homeassistant.components import ai_task
        from homeassistant.components.ai_task.const import DATA_COMPONENT, DATA_PREFERENCES
        from homeassistant.core import Context
        from homeassistant.exceptions import Unauthorized
        from homeassistant.setup import async_setup_component
        from PIL import Image

        from custom_components.monsieur_cuisine_cloud.pantry_index import analyze_chat_photo

        config = Path(self.enterContext(TemporaryDirectory()))
        (config / "custom_components").symlink_to(Path(__file__).resolve().parents[1] / "custom_components")
        hass = HomeAssistant(str(config))
        self.addAsyncCleanup(hass.async_stop, force=True)
        hass.config.skip_pip = True
        loader.async_setup(hass)
        hass.config_entries = ConfigEntries(hass, {})
        await bootstrap.async_load_base_functionality(hass)
        hass.auth = await auth.auth_manager_from_config(hass, [], [])
        # Media sources are looked up in loaded integrations; this account needs no cloud for a photo.
        hass.config.components.add(DOMAIN)
        for component in ("homeassistant", "ai_task"):
            self.assertTrue(await async_setup_component(hass, component, {"http": {"server_host": "127.0.0.1"}}))

        seen = []

        class Vision(ai_task.AITaskEntity):
            _attr_supported_features = (ai_task.AITaskEntityFeature.GENERATE_DATA
                                        | ai_task.AITaskEntityFeature.SUPPORT_ATTACHMENTS)

            def __init__(self, name):
                self.entity_id = f"ai_task.{name}"

            async def _async_generate_data(self, task, chat_log):
                seen.extend(photo.path.read_bytes() for photo in task.attachments)
                return ai_task.GenDataTaskResult(conversation_id=chat_log.conversation_id, data=self.entity_id)

        class TextOnly(Vision):
            _attr_supported_features = ai_task.AITaskEntityFeature.GENERATE_DATA

        await hass.data[DATA_COMPONENT].async_add_entities([TextOnly("a_text"), Vision("b_vision"), Vision("c_vision")])
        preferences = hass.data[DATA_PREFERENCES]
        photo = BytesIO()
        Image.new("RGB", (64, 64)).save(photo, format="PNG")
        encoded = base64.b64encode(photo.getvalue()).decode()

        # The preferred entity answers. Without one, or when it is gone, the first that sees pictures does.
        for preferred, answers in (("ai_task.c_vision", "ai_task.c_vision"), (None, "ai_task.b_vision"),
                                   ("ai_task.removed", "ai_task.b_vision")):
            preferences.gen_data_entity_id = preferred
            self.assertEqual(await analyze_chat_photo(hass, Context(), encoded), answers)
            self.assertTrue(seen.pop().startswith(b"\xff\xd8"))
        # A preferred entity that cannot see is named, not silently replaced.
        preferences.gen_data_entity_id = "ai_task.a_text"
        with self.assertRaises(HomeAssistantError) as raised:
            await analyze_chat_photo(hass, Context(), encoded)
        self.assertEqual(raised.exception.translation_key, "ai_task_no_vision")
        preferences.gen_data_entity_id = None
        await hass.auth.async_create_user("Owner")  # The first user always is an administrator.
        reader = await hass.auth.async_create_user("Reader", group_ids=[GROUP_ID_READ_ONLY])
        with self.assertRaises(Unauthorized):
            await analyze_chat_photo(hass, Context(user_id=reader.id), encoded)
        self.assertEqual(seen, [])


if __name__ == "__main__":
    main()
