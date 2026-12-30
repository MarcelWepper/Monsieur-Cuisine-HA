#!/usr/bin/env python3
"""Click through the recipe panel in a real, temporary Home Assistant (H019).

Home Assistant, its frontend, the config flow, the websocket command, the entities and the client
are the real ones. Replaced are only the vendor's cloud (``lidl_cloud_fixture.py``, which refuses
any request outside the known contract), the live gRPC stream and the AI model behind the bot.
"""
import asyncio
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from real_ha_playwright import BASE_FLOW, DOMAIN, HOST, PASSWORD, ROOT, USERNAME, require, stop_worker, unused_port

AGENT = "conversation.qa_cook"
HOME_LIST = "todo.qa_home_list"
OWN = "Fixture Linsen & Reis"
CATALOGUE = "Fixture Kürbissuppe"
CREATED = "Fixture Eintopf & Brot"
EDITED = "Fixture Eintopf & Baguette"
# The panel must have used every one of these; a silently skipped write would otherwise pass.
EXPECTED = (
    "POST /sso/token", "POST /api/v2/users/login", "POST /api/v1/token/refresh",
    "POST /api/v3/auth/user/recipes/", r"PUT /api/v3/auth/user/recipes/(\d+)", r"PATCH /api/v3/auth/user/recipes/(\d+)",
    r"GET /api/v1/recipes/search/page/(\d+)/size/30", r"GET /api/v2/recipes/(\d+)",
    "POST /api/v1/media/image/upload-url", r"PUT /media/(\d+)\.jpg",
    "POST /api/v1/users/shoppingList/recipes", r"DELETE /api/v1/users/shoppingList/recipes/(\d+)",
    r"PATCH /api/v1/users/shoppingList/recipes/(\d+)/ingredients/(\d+)", "DELETE /api/v1/users/shoppingList",
    "POST /api/v1/users/weeklyPlanner", "PATCH /api/v1/users/weeklyPlanner",
    "POST /api/v1/bookmarks/customList", "DELETE /api/v1/bookmarks/customList",
    "PUT /api/encrypt/v1/bookmarks/customList", "PUT /api/encrypt/v3/bookmarks/recipe", "POST /api/v2/bookmarks/",
)


async def serve(config_dir, cloud_url):
    from unittest.mock import patch

    from homeassistant.auth.const import GROUP_ID_ADMIN
    from homeassistant.bootstrap import async_setup_hass
    from homeassistant.components import websocket_api
    from homeassistant.components.conversation import ConversationEntity, ConversationResult
    from homeassistant.components.conversation.const import DATA_COMPONENT as CONVERSATION
    from homeassistant.components.todo import TodoItem, TodoListEntity, TodoListEntityFeature
    from homeassistant.components.todo.const import DATA_COMPONENT as TODO
    from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
    from homeassistant.core import callback
    from homeassistant.helpers import intent, llm
    from homeassistant.runner import RuntimeConfig
    from custom_components.monsieur_cuisine_cloud import connect, coordinator
    from custom_components.monsieur_cuisine_cloud.mcbridge import auth, client

    shutdown = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, shutdown.set)

    class Cook(ConversationEntity):
        """Stands in for the AI model: it reads the planner through the integration's own tools."""

        _attr_name = "QA Cook"
        _attr_has_entity_name = True
        entity_id = AGENT
        supported_languages = "*"

        async def _async_handle_message(self, user_input, chat_log):
            entry = self.hass.config_entries.async_entries(DOMAIN)[0]
            api = await llm.async_get_api(self.hass, f"{DOMAIN}-{entry.entry_id}", llm.LLMContext(
                platform="qa", context=user_input.context, language=user_input.language,
                assistant="conversation", device_id=None))
            result = await api.async_call_tool(llm.ToolInput(tool_name="get_weekly_planner", tool_args={}))
            reply = intent.IntentResponse(language=user_input.language)
            reply.async_set_speech("Planner tool: " + json.dumps(getattr(result, "data", result), ensure_ascii=False))
            return ConversationResult(response=reply, conversation_id=chat_log.conversation_id)

    class HomeList(TodoListEntity):
        """A Home Assistant list that takes copies, as Local To-do does."""

        _attr_name = "QA Home List"
        _attr_supported_features = (
            TodoListEntityFeature.CREATE_TODO_ITEM | TodoListEntityFeature.UPDATE_TODO_ITEM
            | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM)
        entity_id = HOME_LIST

        def __init__(self):
            self._attr_todo_items = []

        async def async_create_todo_item(self, item):
            item.uid = str(len(self._attr_todo_items) + 1)
            self._attr_todo_items = [*self._attr_todo_items, item]
            self.async_write_ha_state()

        async def async_update_todo_item(self, item):
            self._attr_todo_items = [item if known.uid == item.uid else known for known in self._attr_todo_items]
            self.async_write_ha_state()

    with (patch.object(client, "API_BASE", cloud_url), patch.object(auth, "API_BASE", cloud_url),
          patch.object(client, "MIN_INTERVAL_S", 0),
          # The page /mc-connect always goes to the app's own cloud; a test household stands in for it.
          patch.object(connect, "DEFAULT_SYNC_URL", os.environ.get("QA_SYNC_URL", "http://127.0.0.1:9/haSyncDelta")),
          patch.object(coordinator.McLiveCoordinator, "async_start")):
        hass = await async_setup_hass(RuntimeConfig(config_dir=str(config_dir), skip_pip=True))
        require(hass is not None, "HA bootstrap")
        owner = await hass.auth.async_create_user("QA Owner", group_ids=[GROUP_ID_ADMIN])
        provider = hass.auth.get_auth_providers("homeassistant")[0]
        await provider.async_add_auth(USERNAME, PASSWORD)
        await hass.auth.async_link_user(owner, provider.async_create_credentials({"username": USERNAME}))
        await hass.data[CONVERSATION].async_add_entities([Cook()])
        await hass.data[TODO].async_add_entities([HomeList()])

        # The frontend asks for the recorder, which needs a database this instance does not have.
        @callback
        def recorder_info(hass, connection, msg):
            connection.send_result(msg["id"], {"recording": False, "migration_in_progress": False,
                                               "migration_is_live": False, "backlog": 0, "max_backlog": 0,
                                               "thread_running": False})

        websocket_api.async_register_command(
            hass, "recorder/info", recorder_info,
            websocket_api.BASE_COMMAND_MESSAGE_SCHEMA.extend({"type": "recorder/info"}))

        @callback
        def started(event):
            (config_dir / "started").touch()

        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, started)
        await hass.async_start()
        await shutdown.wait()
        await hass.async_stop()
        return hass.exit_code


def wait_started(process, config, ha_url):
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        require(process.poll() is None, "HA worker exited during startup")
        if (config / "started").exists():
            with urlopen(ha_url, timeout=5) as response:
                require(response.status == 200, "HA frontend response")
            return
        time.sleep(0.25)
    raise AssertionError("Home Assistant did not become ready")


class Panel:
    """The steps a person takes on a phone, each checked on the screen and in the cloud's data."""

    def __init__(self, page, cloud, ha_url):
        self.page, self.cloud, self.ha_url = page, cloud, ha_url

    def el(self, name):
        return self.page.locator(f"mc-recipe-panel #{name}")

    def tab(self, name):
        self.page.locator(f'mc-recipe-panel [data-page="{name}"]').click()

    def until(self, predicate, label, timeout=15):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            self.page.wait_for_timeout(100)
        raise AssertionError(label)

    def idle(self):
        """The panel locks its controls while a command runs."""
        self.page.wait_for_function(
            "el => !el.disabled", arg=self.el("controls").element_handle())

    def card(self, title):
        return self.el("items").locator("button[aria-pressed]").filter(has_text=title).first

    def twice(self, button):
        """Destructive buttons ask for a second tap."""
        button.click()
        button.get_by_text("Tap again to confirm").wait_for()
        button.click()

    def no_overflow(self, label):
        width = self.page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        require(width <= 1, f"{label} is wider than the phone screen by {width}px")

    def recipe(self, title):
        from html import escape
        return next((r for r in self.cloud.own.values() if r["title"] == escape(title) and r["status"] != "trash"), None)

    def log_in(self):
        page = self.page
        page.goto(f"{self.ha_url}/config/integrations/dashboard", wait_until="domcontentloaded")
        page.locator('input[autocomplete="username"], input[name="username"]').fill(USERNAME)
        page.locator('input[autocomplete="current-password"], input[name="password"]').fill(PASSWORD)
        page.get_by_role("button", name="Log in", exact=True).click()
        self.connected()
        if page.evaluate("""async () => {
                const hass = document.querySelector("home-assistant").hass;
                if (!(await hass.callWS({type: "http/config"})).pending) return false;
                await hass.callWS({type: "http/config/promote"});
                return true;
            }"""):
            page.reload(wait_until="domcontentloaded")
            self.connected()

    def sign_in(self):
        self.log_in()
        self.add_account()

    def add_account(self):
        from lidl_cloud_fixture import CODE
        page = self.page

        def flow(path, body):
            return page.evaluate(
                "([path, body]) => document.querySelector('home-assistant').hass.callApi('POST', path, body)",
                [path.removeprefix("/api/"), body])

        step = flow(f"{BASE_FLOW}/flow", {"handler": DOMAIN})
        path = f"{BASE_FLOW}/flow/{step['flow_id']}"
        require(flow(path, {"region": "DE"})["type"] == "menu", "sign-in menu")
        require(flow(path, {"next_step_id": "login_manual"})["step_id"] == "login_manual", "paste step")
        pasted = flow(path, {"redirect": f"lidl-com.monsieur-cuisine.Companion://login/prod?code={CODE}"})
        require(pasted.get("step_id") == "wake", f"signed in: {pasted.get('reason') or pasted.get('errors')}")
        entry = flow(path, {"wake_smart": False})
        require(entry["type"] == "create_entry" and entry["title"] == "Fixture Kitchen", "account entry")

    def connected(self):
        self.page.wait_for_function(
            "() => { const hass = document.querySelector('home-assistant')?.hass;"
            " return Boolean(hass?.user && hass?.connected); }")

    def open(self):
        self.page.goto(f"{self.ha_url}/mc-recipes", wait_until="domcontentloaded")
        self.card(OWN).wait_for()
        require(self.el("newRecipe").is_visible(), "the account may write")
        self.no_overflow("recipe list")

    def create_and_edit(self):
        editor = self.el("editor")
        self.el("newRecipe").click()
        editor.locator('[data-key="title"]').fill(CREATED)
        editor.locator("#editNext").click()
        editor.locator('[data-key="preparation_min"]').fill("5")
        editor.locator('[data-key="ready_in_min"]').fill("30")
        editor.locator("#editNext").click()
        editor.locator('[data-key="amount"]').fill("500")
        editor.locator('[data-key="unit"]').select_option("g")
        editor.locator('[data-key="name"]').fill("Kartoffeln")
        editor.locator("#editNext").click()
        editor.locator('[data-key="description"]').fill("Alles kochen.")
        editor.locator('[data-mode="customized"]').click()
        self.no_overflow("recipe editor")
        editor.locator("#editNext").click()
        editor.locator("#editPublish").click()
        self.card(CREATED).wait_for()
        self.idle()
        stored = self.recipe(CREATED)
        require(stored and stored["status"] == "private-publish", "published as a private recipe")
        size = stored["servingSizes"][0]
        rows = [(i["amount"], i["unit"], i["name"]) for g in size["ingredientGroups"] for i in g["ingredients"]]
        require(rows == [("500", "g", "Kartoffeln")], "stored ingredients")
        require(size["steps"][0]["mode"]["deviceSettings"][0]["time"] == 60, "stored machine setting")
        require(stored["thumbnail"]["landscapeMedia"]["url"].startswith("https://"), "stored picture")
        self.page.wait_for_function(
            "el => el.complete && el.naturalWidth === 780", arg=self.card(CREATED).locator("img").element_handle())

        self.card(CREATED).click()
        self.el("photoBox").locator("button.edit").click()
        title = editor.locator('[data-key="title"]')
        require(title.input_value() == CREATED, "the editor shows the ampersand, not its escaped form")
        title.fill(EDITED)
        editor.locator("#editSave").click()
        editor.wait_for(state="hidden")
        self.idle()
        require(self.recipe(EDITED) and not self.recipe(CREATED), "renamed in place")
        self.search(EDITED)

    def search(self, text):
        self.el("query").fill(text)
        self.el("find").locator("button").click()
        self.card(text).wait_for()
        self.idle()

    def lists(self):
        translation = self.recipe(EDITED)["translationId"]
        self.tab("lists")
        self.el("newList").click()
        self.el("listName").fill("Fixture Liste")
        self.el("listForm").locator("button.pick").click()
        self.el("listTiles").get_by_text("Fixture Liste").wait_for()
        self.idle()
        self.el("renameList").click()
        self.el("listName").fill("Fixture Abend")
        self.el("listForm").locator("button.pick").click()
        self.el("listTiles").get_by_text("Fixture Abend").wait_for()
        self.idle()
        list_id = next(key for key, row in self.cloud.lists.items() if row["name"] == "Fixture Abend")

        self.tab("title")
        self.search(EDITED)
        self.card(EDITED).click()
        for target in (0, list_id):
            chip = self.el("saveChips").locator(f'[data-list="{target}"]')
            chip.click()
            self.el("saveChips").locator(f'[data-list="{target}"][aria-checked="true"]').wait_for()
            self.idle()
        require(self.cloud.bookmarks[translation] == {0, list_id}, "in the favourites and in the list")

        # Out of the favourites only: the cloud empties every list, the integration restores the others.
        self.tab("lists")
        self.el("listTiles").locator('[data-list="0"]').click()
        entry = self.el("listItems").locator("article").filter(has_text=EDITED)
        entry.wait_for()
        self.no_overflow("lists")
        self.idle()
        self.twice(entry.locator("button.remove"))
        entry.wait_for(state="detached")
        self.idle()
        require(self.cloud.bookmarks[translation] == {list_id}, "the other list survives")

        self.el("listTiles").locator(f'[data-list="{list_id}"]').click()
        entry.wait_for()
        self.idle()
        self.twice(self.el("deleteList"))
        self.el("listTiles").locator(f'[data-list="{list_id}"]').wait_for(state="detached")
        self.idle()
        require(set(self.cloud.lists) == {0}, "list deleted")

    def shopping(self):
        self.tab("title")
        self.add_catalogue_recipe()
        self.tab("shopping")
        groups = self.el("groups")
        line = groups.locator("li").filter(has_text="800 g Kürbis")
        line.wait_for()
        self.no_overflow("shopping list")
        line.locator("input").check()
        self.until(lambda: self.cloud.shopping_recipes[0]["recipe"]["ingredients"][0]["isTicked"], "ticked in the cloud")
        groups.locator("summary").filter(has_text="Done").wait_for()
        self.idle()

        self.el("copy").click()
        self.el("message").get_by_text("1 added").wait_for()
        self.idle()
        items = self.page.evaluate("""async entity_id => (await document.querySelector("home-assistant").hass.callWS({
            type: "todo/item/list", entity_id})).items""", HOME_LIST)
        require(len(items) == 1 and "Sahne" in items[0]["summary"], f"only the open line is copied: {items}")

        self.el("group").select_option("recipes")
        self.twice(groups.locator("button.remove"))
        self.until(lambda: not self.cloud.shopping_recipes, "recipe taken off the list")
        self.idle()
        self.tab("title")
        self.add_catalogue_recipe()
        self.tab("shopping")
        groups.get_by_text(CATALOGUE).wait_for()
        self.twice(self.el("clearList"))
        self.until(lambda: not self.cloud.shopping_recipes, "list cleared")
        self.idle()

    def add_catalogue_recipe(self):
        self.search(CATALOGUE)
        self.card(CATALOGUE).click()
        self.el("recipeIngredients").locator("summary").click()
        self.el("recipeIngredientList").get_by_text("800 g Kürbis").wait_for()
        self.el("addShopping").click()
        self.until(lambda: len(self.cloud.shopping_recipes) == 1, "recipe on the shopping list")
        self.idle()

    def planner(self):
        today = datetime.now(UTC).date()
        first, second = (str(today + timedelta(days=days)) for days in (2, 4))
        recipe = self.recipe(OWN)
        self.tab("planner")
        self.el("planRecipe").locator(f'option[value="{recipe["id"]}"]').wait_for(state="attached")
        self.el("planRecipe").select_option(str(recipe["id"]))
        self.el("planDate").fill(first)
        self.el("planAdd").click()
        days = self.el("days")
        days.get_by_text(OWN).wait_for()
        self.idle()
        self.no_overflow("planner")
        entry = {"recipeId": recipe["id"], "plannedTime": f"{first} 00:00:00"}
        require(list(self.cloud.planner.values()) == [entry], "planned in the cloud")
        days.locator(".plan-move-date").fill(second)
        days.locator(".plan-move").click()
        self.until(lambda: [row["plannedTime"] for row in self.cloud.planner.values()] == [f"{second} 00:00:00"], "moved")
        self.idle()
        return days

    def unplan(self):
        self.tab("planner")
        self.twice(self.el("days").locator(".plan-remove"))
        self.until(lambda: not self.cloud.planner, "removed from the planner")
        self.idle()

    def bot(self):
        self.tab("chat")
        self.el("chatText").fill("What is planned?")
        self.el("chatSend").click()
        answer = self.el("chatLog").locator(".bubble.assistant:not(.thinking)")
        answer.wait_for()
        text = answer.inner_text()
        require(text.startswith("Planner tool:") and OWN in text, f"the bot read the planner through its tool: {text}")
        self.no_overflow("bot")
        overlap = self.page.evaluate("""() => {
            const root = document.querySelector("home-assistant").shadowRoot;
            const find = node => node.querySelector?.("mc-recipe-panel") || [...node.querySelectorAll("*")]
              .map(el => el.shadowRoot && find(el.shadowRoot)).find(Boolean);
            const panel = find(root).shadowRoot;
            return panel.getElementById("chatLog").getBoundingClientRect().bottom
              - panel.getElementById("chatForm").getBoundingClientRect().top;
        }""")
        require(overlap <= 1, f"the chat log covers the input by {overlap}px")
        self.page.reload(wait_until="domcontentloaded")
        answer.wait_for()
        delete = self.el("chatDelete")
        delete.click()
        delete.click()
        answer.wait_for(state="detached")

        self.el("skillBox").locator("summary").click()
        self.el("skillNew").click()
        self.el("skillSlug").fill("fixture-skill")
        self.el("skillContent").fill("---\nname: Fixture Skill\ndescription: Fixture\n---\nBe brief.")
        self.el("skillSave").click()
        row = self.el("skillList").get_by_text("Fixture Skill (fixture-skill)")
        row.wait_for()
        self.idle()
        self.twice(self.el("skillList").locator(".skill-row").filter(has_text="(fixture-skill)").locator(".skill-del"))
        row.wait_for(state="detached")
        self.idle()

    def expired_session(self):
        self.cloud.expire_session()
        self.tab("title")
        self.search(OWN)
        require(self.cloud.jwt is not None, "session renewed")

    def delete(self):
        rid = self.recipe(EDITED)["id"]
        self.search(EDITED)
        self.card(EDITED).click()
        self.twice(self.el("photoBox").locator("button.delete"))
        self.until(lambda: self.cloud.own[rid]["status"] == "trash", "recipe in the trash")
        self.idle()
        require(self.card(EDITED).count() == 0, "deleted recipe left the list")
        require(self.recipe(OWN), "the other recipe stays")


def exercise(config):
    from playwright.sync_api import sync_playwright

    from lidl_cloud_fixture import CloudThread, LidlCloud

    ha_port = unused_port()
    ha_url = f"http://{HOST}:{ha_port}"
    write_config(config, ha_port)
    cloud = LidlCloud()
    errors = []
    with CloudThread(cloud, config) as server, (config / "worker.log").open("w+") as log, sync_playwright() as playwright:
        process = subprocess.Popen(
            [sys.executable, "-X", "faulthandler", str(Path(__file__).resolve()), "--serve", str(config), cloud.base],
            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            env={**os.environ, "REQUESTS_CA_BUNDLE": str(server.bundle)})
        browser = playwright.chromium.launch(args=["--disable-background-networking"])
        page = None
        try:
            wait_started(process, config, ha_url)
            context = browser.new_context(
                locale="en-US", timezone_id="UTC", service_workers="block", ignore_https_errors=True,
                viewport={"width": 390, "height": 844})
            context.set_default_timeout(15000)
            context.route("**/*", lambda route: (
                route.continue_() if route.request.url.startswith((ha_url + "/", cloud.base + "/media/")) else route.abort()))
            # Home Assistant rejects with plain objects; name them instead of "Object".
            context.add_init_script("""window.addEventListener("unhandledrejection", event =>
                console.error("unhandled rejection: " + (event.reason?.stack || JSON.stringify(event.reason))));""")
            page = context.new_page()
            panel = Panel(page, cloud, ha_url)
            panel.sign_in()
            print("PASS account signed in through the config flow", flush=True)
            # Home Assistant's own dashboard may still ask for a brand icon that it does not have (404).
            page.on("pageerror", lambda error: errors.append(f"page error: {error}"))
            page.on("console", lambda message: errors.append(f"console: {message.text}")
                    if message.type == "error" and "/api/brands/" not in message.location["url"] else None)
            for label, step in (
                ("own recipes load in the sidebar panel on a phone screen", panel.open),
                ("a recipe is created with picture, published and edited", panel.create_and_edit),
                ("lists are created, renamed, filled and deleted; favourites keep the other lists", panel.lists),
                ("shopping list takes a recipe, ticks, copies, removes and clears", panel.shopping),
                ("the planner adds and moves a recipe", panel.planner),
                ("the bot answers through the integration's tools; chats and skills are kept and deleted", panel.bot),
                ("the planner removes a recipe", panel.unplan),
                ("an expired session is renewed without a new sign-in", panel.expired_session),
                ("a recipe is deleted after the second tap", panel.delete),
            ):
                step()
                require(not cloud.violations, f"requests outside the cloud's contract: {cloud.violations}")
                require(not errors, f"browser errors: {errors}")
                print(f"PASS {label}", flush=True)
            missing = [route for route in EXPECTED if not cloud.routes.get(route)]
            require(not missing, f"cloud routes never used: {missing}")
            print(f"PASS every request matched the cloud's contract ({sum(cloud.routes.values())} requests, "
                  f"{len(cloud.routes)} routes)", flush=True)
        except BaseException:
            print(f"Cloud violations: {cloud.violations}\nBrowser errors: {errors}", file=sys.stderr)
            if page and (target := os.environ.get("SCREENSHOT_DIR")):
                page.screenshot(path=str(Path(target) / "panel-ha-failure.png"))
            log.flush()
            # Synthetic data only: the log of this instance may be shown.
            print("\n".join((config / "worker.log").read_text().splitlines()[-40:]), file=sys.stderr)
            process.kill()
            raise
        else:
            page.goto("about:blank")
            stop_worker(process, log)
            print("PASS HA worker exited cleanly after SIGTERM", flush=True)
        finally:
            browser.close()


def write_config(config, ha_port):
    (config / "configuration.yaml").write_text(
        "homeassistant:\n  name: QA Kitchen\n  latitude: 0\n  longitude: 0\n"
        "  elevation: 0\n  unit_system: metric\n  time_zone: UTC\n  language: en\n"
        f"http:\n  server_host: {HOST}\n  server_port: {ha_port}\n"
        "frontend:\nconfig:\nconversation:\ntodo:\napi:\n", encoding="utf-8")
    (config / ".storage").mkdir()
    (config / ".storage/onboarding").write_text(json.dumps({
        "version": 4, "minor_version": 1, "key": "onboarding",
        "data": {"done": ["user", "core_config", "analytics", "integration"]}}), encoding="utf-8")
    shutil.copytree(ROOT / "custom_components" / DOMAIN, config / "custom_components" / DOMAIN,
                    ignore=shutil.ignore_patterns("__pycache__"))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--serve":
        from homeassistant.runner import create_event_loop

        config = Path(sys.argv[2])
        sys.path.insert(0, str(config))
        exit_code = asyncio.run(serve(config, sys.argv[3]), loop_factory=create_event_loop)
        sys.stdout.flush()
        sys.stderr.flush()
        # As in real_ha_playwright.py: skip Python's module finalization after a finished cleanup.
        os._exit(exit_code)
    with tempfile.TemporaryDirectory(prefix="mc-panel-playwright-") as directory:
        exercise(Path(directory))


if __name__ == "__main__":
    main()
