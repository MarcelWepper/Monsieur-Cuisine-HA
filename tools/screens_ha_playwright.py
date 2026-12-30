#!/usr/bin/env python3
"""Open every screen of the integration in a real Home Assistant and take a picture of it (H029).

Without settings it starts a temporary Home Assistant and shows every screen, first of a Local
Kitchen, then of a Lidl account with a simulated cloud. It goes round twice: German on a phone and
English on a computer.

With HA_TEST_URL it uses a test instance that is already running and shows the Local Kitchen's
screens there. The recipe it creates for that is deleted again. Only a loopback address is
accepted, so that a home is never touched by mistake.
"""
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

import panel_ha_playwright
from panel_ha_playwright import Panel, wait_started, write_config
from real_ha_playwright import BASE_FLOW, DOMAIN, HOST, PASSWORD, ROOT, TOKEN, USERNAME, require, stop_worker, unused_port
from sync_ha_playwright import Household

DEVICE = "fixture-smart"
LOOKS = (
    ("de-phone", "de-DE", {"width": 390, "height": 844}),
    ("en-computer", "en-US", {"width": 1280, "height": 900}),
)
LOCAL_SCREENS = (
    "integration", "options-menu", "options-sync", "options-shopping", "options-assistant", "options-relay",
    "add-region", "add-method", "add-login-manual", "recipes", "pantry", "import", "editor-basics", "editor-times",
    "editor-ingredients", "editor-steps", "editor-publish", "recipe", "recipe-edit", "favourites", "shopping", "planner",
    "bot", "bot-skills", "connect", "pairing-unavailable",
)
LIDL_SCREENS = (
    "options-sync-never", "options-sync-connected", "options-sync-paused", "options-menu-lidl", "options-pair", "options-wake",
    "options-sync-lidl", "pairing", "reconfigure", "reauth", "repairs", "login-page-phone", "login-page-expired",
    "recipes-lidl", "shopping-lidl", "cooking",
)
# What sticks out of the screen to the right. A part that scrolls sideways on purpose may do so.
STICKS_OUT = """tag => {
    const all = root => [...root.querySelectorAll("*")].flatMap(el => [el, ...(el.shadowRoot ? all(el.shadowRoot) : [])]);
    const scrolls = el => {
        for (let up = el.parentNode || el.host; up; up = up.parentNode || up.host)
            if (up instanceof Element && getComputedStyle(up).overflowX !== "visible") return true;
        return false;
    };
    const host = all(document).find(el => el.localName === tag);
    if (!host) return ["no " + tag + " on the page"];
    return all(host.shadowRoot).filter(el => {
        const box = el.getBoundingClientRect();
        return box.width > 0 && box.height > 0 && box.right > window.innerWidth + 1 && !scrolls(el);
    }).map(el => el.localName + "#" + el.id + "." + el.className);
}"""


class Screens(Panel):
    """Opens the screens one by one. ``show`` checks and photographs each of them."""

    def __init__(self, page, cloud, ha_url, look, language, user=(USERNAME, PASSWORD)):
        super().__init__(page, cloud, ha_url)
        self.look, self.language, self.user = look, language, user
        self.shown = []
        self.errors = []
        self.entry_id = self.shopping_list = None
        self.listed_before = set()
        self.title = "QA " + datetime.now(UTC).strftime("%m%d-%H%M%S") + " " + look
        self.words = json.loads(
            (ROOT / "custom_components" / DOMAIN / "translations" / f"{language[:2]}.json").read_text(encoding="utf-8"))
        page.on("pageerror", lambda error: self.errors.append(f"page error: {error}"))
        page.on("console", lambda message: self.errors.append(f"console: {message.text}")
                if message.type == "error" and "Failed to load resource" not in message.text else None)

    def show(self, name, *expected, panel=None):
        for locator in expected:
            locator.first.wait_for()
        if panel == "mc-recipe-panel":
            self.idle()
        self.page.wait_for_timeout(400)  # dialogs and menus slide in
        self.no_overflow(name)
        if panel:
            wide = self.page.evaluate(STICKS_OUT, panel)
            require(not wide, f"{name}: wider than the screen: {wide[:5]}")
        text = self.page.locator("body").inner_text()
        require(f"component.{DOMAIN}" not in text, f"{name}: a text has no translation")
        require(not self.errors, f"{name}: browser errors: {self.errors}")
        if target := os.environ.get("SCREENSHOT_DIR"):
            self.page.screenshot(path=str(Path(target) / f"{self.look}-{len(self.shown):02}-{name}.png"))
        self.shown.append(name)

    def api(self, method, path, body=None):
        return self.page.evaluate(
            "([method, path, body]) => document.querySelector('home-assistant').hass.callApi(method, path, body)",
            [method, path.removeprefix("/api/"), body])

    def go(self, path):
        self.page.goto(f"{self.ha_url}{path}", wait_until="domcontentloaded")
        self.connected()

    def log_in(self):
        page = self.page
        page.goto(f"{self.ha_url}/config/integrations/dashboard", wait_until="domcontentloaded")
        page.locator('input[autocomplete="username"], input[name="username"]').fill(self.user[0])
        field = page.locator('input[autocomplete="current-password"], input[name="password"]')
        field.fill(self.user[1])
        field.press("Enter")
        self.connected()
        if self.page.evaluate("""async () => {
                const hass = document.querySelector("home-assistant").hass;
                if (!(await hass.callWS({type: "http/config"})).pending) return false;
                await hass.callWS({type: "http/config/promote"});
                return true;
            }"""):
            self.go("/config/integrations/dashboard")
        self.errors.clear()  # the page before the sign-in is Home Assistant's own

    # Dialogs of Home Assistant

    def dialog(self, text):
        return self.page.locator("dialog-data-entry-flow").get_by_text(text, exact=True)

    def close(self):
        self.page.keyboard.press("Escape")
        self.page.locator("dialog-data-entry-flow").locator("ha-dialog, ha-adaptive-dialog, ha-md-dialog").first.wait_for(
            state="hidden")

    def configure(self):
        self.go(f"/config/integrations/integration/{DOMAIN}")
        words = {"de": "Konfigurieren", "en": "Configure"}
        self.page.get_by_role("button", name=words[self.language[:2]], exact=True).first.click()
        menu = self.words["options"]["step"]["init"]["menu_options"]
        self.dialog(menu["shopping"]).wait_for()
        return menu

    def option(self, step, name, title=None):
        menu = self.configure()
        self.dialog(menu[step]).click()
        self.show(name, self.dialog(self.words["options"]["step"][title or step]["title"]))
        self.close()

    # The Local Kitchen

    def the_integration(self):
        self.go(f"/config/integrations/integration/{DOMAIN}")
        self.show("integration", self.page.locator("ha-config-entry-row").get_by_text("Monsieur Cooking"))
        menu = self.configure()
        self.show("options-menu", *(self.dialog(menu[key]) for key in ("sync", "shopping", "assistant", "relay")))
        self.close()
        for step in ("sync", "shopping", "assistant", "relay"):
            title = step
            if step == "sync":
                flow = self.api("POST", f"{BASE_FLOW}/options/flow", {"handler": self.entry_id})
                path = f"{BASE_FLOW}/options/flow/{flow['flow_id']}"
                title = self.api("POST", path, {"next_step_id": "sync"})["step_id"]
                self.api("DELETE", path)
            self.option(step, f"options-{step}", title)

    def adding(self):
        steps = self.words["config"]["step"]
        self.go(f"/config/integrations/dashboard/add?domain={DOMAIN}")
        self.page.locator("dialog-box").get_by_role("button", name="OK", exact=True).click()
        self.show("add-region", self.dialog(steps["user"]["title"]))
        self.next()
        self.show("add-method", self.dialog(steps["method"]["title"]))
        self.dialog(steps["method"]["menu_options"]["login_manual"]).click()
        self.show("add-login-manual", self.dialog(steps["login_manual"]["title"]))
        self.close()

    def next(self):
        words = {"de": "OK|Weiter|Absenden|Senden", "en": "Submit|Next|OK"}[self.language[:2]]
        self.page.locator("dialog-data-entry-flow").get_by_role("button", name=re.compile(f"^({words})$")).click()

    def open(self):
        self.go("/mc-recipes")
        self.el("newRecipe").wait_for()
        self.idle()

    def unfold(self, box):
        """A tap in the middle of the line. Playwright's own click takes the panel around it for an obstacle."""
        line = box.locator("summary").first
        line.evaluate("el => el.scrollIntoView({block: 'center'})")
        before = box.get_attribute("open")
        place = line.bounding_box()
        self.page.mouse.click(place["x"] + place["width"] / 2, place["y"] + place["height"] / 2)
        self.until(lambda: box.get_attribute("open") != before, "the box opens or closes")

    def recipes(self):
        editor, panel = self.el("editor"), "mc-recipe-panel"
        self.open()
        self.show("recipes", self.el("newRecipe"), self.el("query"), panel=panel)
        self.unfold(self.el("pantryBox"))
        self.show("pantry", self.el("pantryInput"), panel=panel)
        self.unfold(self.el("pantryBox"))
        self.unfold(self.el("ownRecipe"))
        self.show("import", self.el("url"), panel=panel)

        self.el("newRecipe").click()
        editor.locator('[data-key="title"]').fill(self.title)
        difficulty = editor.locator('[data-key="complexity_id"] option').last.inner_text()
        editor.locator('[data-key="complexity_id"]').select_option(label=difficulty)
        self.show("editor-basics", editor.locator('[data-key="title"]'), panel=panel)
        editor.locator("#editNext").click()
        editor.locator('[data-key="preparation_min"]').fill("5")
        editor.locator('[data-key="ready_in_min"]').fill("30")
        self.show("editor-times", editor.locator('[data-key="ready_in_min"]'), panel=panel)
        editor.locator("#editNext").click()
        editor.locator('[data-key="amount"]').fill("500")
        editor.locator('[data-key="unit"]').select_option("g")
        editor.locator('[data-key="name"]').fill("Kartoffeln")
        self.show("editor-ingredients", editor.locator('[data-key="name"]'), panel=panel)
        editor.locator("#editNext").click()
        editor.locator('[data-key="description"]').fill("Alles kochen.")
        editor.locator('[data-mode="customized"]').click()
        self.show("editor-steps", editor.locator('[data-key="description"]'), panel=panel)
        editor.locator("#editNext").click()
        self.show("editor-publish", editor.locator("#editPublish"), panel=panel)
        editor.locator("#editPublish").click()
        self.card(self.title).wait_for()
        self.idle()

        self.card(self.title).click()
        for box in ("recipeIngredients", "noteBox", "remixBox"):
            if self.el(box).is_visible() and self.el(box).get_attribute("open") is None:
                self.unfold(self.el(box))
        self.el("recipeIngredients").scroll_into_view_if_needed()
        self.show("recipe", self.el("recipeIngredientList").get_by_text("500 g Kartoffeln"), self.el("noteText"), panel=panel)
        self.el("photoBox").locator("button.edit").click()
        level = editor.locator('[data-key="complexity_id"] option:checked')
        require(level.inner_text() == difficulty, f"the difficulty is still {difficulty}, not {level.inner_text()}")
        self.show("recipe-edit", editor.locator("#editSave"), panel=panel)

    def other_tabs(self):
        panel = "mc-recipe-panel"
        self.open()
        self.tab("planner")
        option = self.el("planRecipe").locator("option").filter(has_text=self.title)
        option.wait_for(state="attached")
        recipe = int(option.get_attribute("value"))
        self.api("POST", f"services/{DOMAIN}/add_to_shopping_list?return_response", {"recipe_ids": [recipe]})
        self.open()
        self.tab("lists")
        self.show("favourites", self.el("listTiles").locator("[data-list]"), panel=panel)
        self.tab("shopping")
        self.show("shopping", self.el("groups").locator("li").filter(has_text="Kartoffeln"), panel=panel)
        self.tab("planner")
        self.el("planRecipe").locator(f'option[value="{recipe}"]').wait_for(state="attached")
        self.el("planRecipe").select_option(str(recipe))
        self.el("planDate").fill(str(datetime.now(UTC).date() + timedelta(days=2)))
        self.el("planAdd").click()
        self.show("planner", self.el("days").get_by_text(self.title), panel=panel)
        self.tab("chat")
        self.show("bot", self.el("chatText"), panel=panel)
        self.unfold(self.el("skillBox"))
        self.show("bot-skills", self.el("skillNew"), panel=panel)

    def pages(self):
        self.go("/mc-connect")
        self.show("connect", self.page.locator("mc-connect-panel button"), panel="mc-connect-panel")
        self.go("/mc-smart-pairing")
        self.show("pairing-unavailable", self.page.locator("mc-smart-pairing [role=status]").filter(has_text=" "),
                  panel="mc-smart-pairing")

    def on_the_list(self):
        return {item["uid"] for item in self.page.evaluate("""async entity_id =>
            (await document.querySelector("home-assistant").hass.callWS({type: "todo/item/list", entity_id})).items""",
            self.shopping_list)}

    def clean_up(self):
        """Takes everything with this run's title away again."""
        for uid in self.on_the_list() - self.listed_before:
            self.api("POST", "services/todo/remove_item", {"entity_id": self.shopping_list, "item": uid})
        require(self.on_the_list() <= self.listed_before, "nothing of this run is left on the shopping list")
        self.open()
        self.tab("planner")
        self.idle()
        while (entry := self.el("days").locator("article").filter(has_text=self.title)).count():
            self.twice_quickly(entry.first.locator(".plan-remove"))
        self.tab("title")
        if self.card(self.title).count():
            self.card(self.title).click()
            button = self.el("photoBox").locator("button.delete")
            button.click()
            button.click()
            self.card(self.title).wait_for(state="detached")
            self.idle()
        self.tab("planner")
        self.idle()
        require(self.el("days").get_by_text(self.title).count() == 0, "nothing of this run is left in the planner")

    def local_kitchen(self):
        self.the_integration()
        self.adding()
        self.shopping_list = self.page.evaluate("""type => document.querySelector("home-assistant").hass
            .callWS({type, action: "accounts"}).then(accounts => accounts[0].list)""", f"{DOMAIN}/recipes")
        self.listed_before = self.on_the_list()
        try:
            self.recipes()
            self.other_tabs()
        finally:
            errors, self.errors = self.errors, []
            self.clean_up()
            self.errors = errors + self.errors
        self.pages()
        self.complete(LOCAL_SCREENS)

    def complete(self, screens):
        missing = [name for name in screens if name not in self.shown]
        require(not missing, f"screens never shown: {missing}")
        require(not self.errors, f"browser errors: {self.errors}")

    # What only an account of the vendor or a connected app has

    def connected_app(self, household):
        flow = self.api("POST", f"{BASE_FLOW}/options/flow", {"handler": self.entry_id})
        path = f"{BASE_FLOW}/options/flow/{flow['flow_id']}"
        self.api("POST", path, {"next_step_id": "sync"})
        saved = self.api("POST", path, {"advanced": {
            "firebase_sync_url": household.url, "firebase_connector_token": TOKEN}})
        require(saved["type"] == "create_entry", "household connected")
        self.option("sync", "options-sync-never", "sync_never")
        self.api("POST", f"services/{DOMAIN}/sync_firebase?return_response", {})
        self.option("sync", "options-sync-connected", "sync_connected")

    def paused_sync(self, household):
        """A Lidl account whose sync was set to "don't sync" before the app was connected."""
        flow = self.api("POST", f"{BASE_FLOW}/options/flow", {"handler": self.entry_id})
        path = f"{BASE_FLOW}/options/flow/{flow['flow_id']}"
        self.api("POST", path, {"next_step_id": "sync"})
        saved = self.api("POST", path, {"advanced": {
            "sync_mode": "local_only", "firebase_sync_url": household.url, "firebase_connector_token": TOKEN}})
        require(saved["type"] == "create_entry", "household connected without syncing")
        self.option("sync", "options-sync-paused", "sync_paused")

    def lidl_account(self):
        menu = self.configure()
        self.show("options-menu-lidl", self.dialog(menu["pair"]), self.dialog(menu["wake"]))
        self.close()
        for step, name in (("pair", "options-pair"), ("wake", "options-wake"), ("sync", "options-sync-lidl")):
            self.option(step, name)
        self.go("/mc-smart-pairing")
        root = self.page.locator("mc-smart-pairing")
        self.page.wait_for_function("el => !el.disabled", arg=root.locator("input.file").element_handle())
        root.locator("details summary").click()
        self.show("pairing", root.locator("#qr-text"), panel="mc-smart-pairing")
        self.go("/config/repairs")
        self.show("repairs", self.page.get_by_text(self.words["issues"]["smart_not_paired"]["title"]))

    def lidl_panel(self):
        panel = "mc-recipe-panel"
        self.open()
        self.card(panel_ha_playwright.OWN).wait_for()
        self.show("recipes-lidl", self.card(panel_ha_playwright.OWN), panel=panel)
        self.add_catalogue_recipe()
        self.tab("shopping")
        self.show("shopping-lidl", self.el("groups").locator("li").filter(has_text="800 g Kürbis"), panel=panel)
        self.twice_quickly(self.el("clearList"))
        self.until(lambda: not self.cloud.shopping_recipes, "list cleared")

    def twice_quickly(self, button):
        self.idle()
        button.click()
        button.click()
        self.idle()

    def cooking(self):
        """The page exists only while a Smart reports a step; the state is set through Home Assistant's API."""
        entity = self.page.evaluate("""() => Object.keys(document.querySelector("home-assistant").hass.states)
            .find(id => id.startsWith("sensor.") && id.endsWith("kitchen_status"))""")
        require(entity, "kitchen status sensor")
        steps = [{"text": "Zwiebeln und Knoblauch in den Mixbecher geben und zerkleinern."},
                 {"text": "Kürbis und Brühe zugeben und mit eingesetztem Messbecher garen."},
                 {"text": "Sahne zugeben und fein pürieren."}]
        self.api("POST", f"states/{entity}", {"state": "running", "attributes": {
            "recipe": "Fixture Kürbissuppe mit Ingwer und Kokosmilch", "step": 2, "steps": 3, "all_steps": steps,
            "instruction": steps[1]["text"], "remaining_seconds": 754,
            "ingredients": [{"amount": "800", "unit": "g", "name": "Kürbis"}, {"amount": "200", "unit": "ml", "name": "Sahne"}]}})
        self.page.wait_for_function("""() => "mc-cooking" in document.querySelector("home-assistant").hass.panels""")
        self.go("/mc-cooking")
        view = self.page.locator("mc-cooking-panel mc-kitchen-view")
        view.locator("details#ingredients summary").click()
        self.show("cooking", view.get_by_text("12:34"), view.get_by_text("800 g Kürbis"), panel="mc-cooking-panel")

    def signing_in_again(self):
        steps = self.words["config"]["step"]
        words = {"de": "Neu konfigurieren", "en": "Reconfigure"}[self.language[:2]]
        self.cloud.withdraw_session()
        self.api("POST", f"{BASE_FLOW}/entry/{self.entry_id}/reload")
        self.go(f"/config/integrations/integration/{DOMAIN}")
        self.page.get_by_role("button", name=words, exact=True).first.click()
        self.show("reauth", self.dialog(steps["reauth_confirm"]["title"]))
        self.close()
        self.go(f"/config/integrations/integration/{DOMAIN}")
        self.page.locator("ha-config-entry-row").first.locator("ha-dropdown, ha-md-button-menu, ha-button-menu").first.click()
        menu = self.page.locator("ha-config-entry-row ha-dropdown-item").get_by_text(words, exact=True)
        menu.locator("visible=true").first.click()
        self.show("reconfigure", self.dialog(steps["reconfigure"]["title"]))
        self.close()

    def login_pages(self, browser):
        """What the sign-in link shows on a phone, and what an old link shows."""
        flow = self.api("POST", f"{BASE_FLOW}/flow", {"handler": DOMAIN})
        path = f"{BASE_FLOW}/flow/{flow['flow_id']}"
        self.api("POST", path, {"region": "DE"})
        url = self.api("POST", path, {"next_step_id": "login_manual"})["description_placeholders"]["url"]
        context = browser.new_context(
            locale=self.language, viewport={"width": 390, "height": 844},
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1")
        mine, self.page = self.page, context.new_page()
        try:
            address = urlparse(url)
            self.page.goto(f"{self.ha_url}{address.path}?{address.query}")
            self.show("login-page-phone", self.page.locator("#why-mobile"))
            self.page.goto(f"{self.ha_url}{address.path}?flow=unknown&s=unknown")
            self.show("login-page-expired", self.page.locator("h1, h2"))
        finally:
            self.page = mine
            context.close()
        self.api("DELETE", path)


def new_page(browser, ha_url, look, language, size, user=(USERNAME, PASSWORD), cloud=None, kind=Screens):
    context = browser.new_context(locale=language, timezone_id="Europe/Berlin", service_workers="block",
                                  ignore_https_errors=True, viewport=size)
    context.set_default_timeout(15000)
    allowed = (ha_url + "/",) + ((cloud.base + "/media/",) if cloud else ())
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(allowed) else route.abort())
    screens = kind(context.new_page(), cloud, ha_url, look, language, user)
    screens.log_in()
    return screens


def on_test_system(url):
    """The Local Kitchen's screens in a test instance that is already running."""
    from playwright.sync_api import sync_playwright

    parts = urlparse(url)
    require(parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost"), "HA_TEST_URL must be a loopback address")
    user = os.environ["HA_TEST_USERNAME"], os.environ["HA_TEST_PASSWORD"]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for look, language, size in LOOKS:
                screens = new_page(browser, url.rstrip("/"), look, language, size, user)
                def entries():
                    return screens.api("GET", f"{BASE_FLOW}/entry?domain={DOMAIN}")
                # Right after a restart the page already answers while the integration still loads.
                screens.until(lambda: [entry["state"] for entry in entries()] == ["loaded"],
                              "one loaded account in the test instance", timeout=120)
                screens.entry_id = entries()[0]["entry_id"]
                flow = screens.api("POST", f"{BASE_FLOW}/options/flow", {"handler": screens.entry_id})
                screens.api("DELETE", f"{BASE_FLOW}/options/flow/{flow['flow_id']}")
                require("pair" not in flow["menu_options"], "the test instance has a Local Kitchen, not a Lidl account")
                screens.local_kitchen()
                print(f"PASS {look}: {len(screens.shown)} screens of the test system", flush=True)
        finally:
            browser.close()


def round_trip(browser, ha_url, cloud, household, look):
    screens = new_page(browser, ha_url, *look, cloud=cloud)
    created = screens.api("POST", f"{BASE_FLOW}/flow", {"handler": DOMAIN})
    created = screens.api("POST", f"{BASE_FLOW}/flow/{created['flow_id']}", {"region": "LOCAL"})
    screens.entry_id = created["result"]["entry_id"]
    screens.local_kitchen()
    print(f"PASS {look[0]}: {len(screens.shown)} screens of a Local Kitchen", flush=True)
    screens.connected_app(household)
    screens.go("/config/integrations/dashboard")
    screens.api("DELETE", f"{BASE_FLOW}/entry/{screens.entry_id}")
    cloud.allow_new_sign_in()
    screens.add_account()
    screens.entry_id = screens.api("GET", f"{BASE_FLOW}/entry?domain={DOMAIN}")[0]["entry_id"]
    before = len(screens.shown)
    screens.lidl_account()
    screens.lidl_panel()
    screens.cooking()
    screens.login_pages(browser)
    screens.paused_sync(household)
    screens.signing_in_again()
    screens.go("/config/integrations/dashboard")
    screens.api("DELETE", f"{BASE_FLOW}/entry/{screens.entry_id}")
    screens.complete(LIDL_SCREENS)
    print(f"PASS {look[0]}: {len(screens.shown) - before + 1} screens of a Lidl account and a connected app", flush=True)


def temporary_instance(config):
    from playwright.sync_api import sync_playwright

    from lidl_cloud_fixture import CloudThread, LidlCloud

    ha_port = unused_port()
    ha_url = f"http://{HOST}:{ha_port}"
    write_config(config, ha_port)
    cloud, household = LidlCloud(), Household()
    with CloudThread(cloud, config) as server, (config / "worker.log").open("w+") as log, sync_playwright() as playwright:
        process = subprocess.Popen(
            [sys.executable, "-X", "faulthandler", panel_ha_playwright.__file__, "--serve", str(config), cloud.base],
            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            env={**os.environ, "REQUESTS_CA_BUNDLE": str(server.bundle)})
        browser = playwright.chromium.launch(args=["--disable-background-networking"])
        try:
            wait_started(process, config, ha_url)
            for look in LOOKS:
                round_trip(browser, ha_url, cloud, household, look)
                require(not cloud.violations, f"requests outside the cloud's contract: {cloud.violations}")
                require(not household.errors, f"requests outside the app's contract: {household.errors}")
            for context in browser.contexts:
                context.close()
        except BaseException:
            if target := os.environ.get("SCREENSHOT_DIR"):
                for context in browser.contexts:
                    context.pages[-1].screenshot(path=str(Path(target) / "screens-failure.png"))
            log.flush()
            # Synthetic data only: the log of this instance may be shown.
            print("\n".join((config / "worker.log").read_text().splitlines()[-40:]), file=sys.stderr)
            process.kill()
            raise
        else:
            stop_worker(process, log)
            print("PASS HA worker exited cleanly after SIGTERM", flush=True)
        finally:
            browser.close()
            household.server.shutdown()


def main():
    if url := os.environ.get("HA_TEST_URL"):
        on_test_system(url)
        return
    with tempfile.TemporaryDirectory(prefix="mc-screens-playwright-") as directory:
        temporary_instance(Path(directory))


if __name__ == "__main__":
    main()
