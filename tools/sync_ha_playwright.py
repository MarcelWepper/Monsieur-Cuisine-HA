#!/usr/bin/env python3
"""Sync a real, temporary Home Assistant with a simulated IHateCooking household (H028).

A person uses the recipe panel on a phone screen while the app changes the same household. Home
Assistant, its frontend, the options flow and the integration are the real ones. The backend is
simulated with the rules of IHateCooking's ``executeHaSyncDelta``; the test plays the app by
writing into its data.
"""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import panel_ha_playwright
from panel_ha_playwright import Panel, wait_started, write_config
from real_ha_playwright import BASE_FLOW, DOMAIN, HOST, ROOT, TOKEN, require, stop_worker, unused_port

KINDS = ("recipes", "lists", "planner", "shopping", "notes", "history")
SOUP, CAKE = "Fixture Soup", "Fixture Cake"


def now_ms():
    return int(time.time() * 1000)


class Household:
    """One household in the cloud. ``docs`` is what the app sees."""

    def __init__(self, token=TOKEN):
        self.token = token
        self.polls = 0
        self.jobs, self.answers = [], {}
        self.docs = {kind: {} for kind in KINDS}
        self.errors = []
        self.syncs = self.refused = 0
        self.refusals_expected = False
        self.asked = threading.Event()
        self.answer = threading.Event()
        self.answer.set()
        household = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.headers.get("Authorization") != f"Bearer {household.token}":
                    household.refused += 1
                    if not household.refusals_expected:
                        household.errors.append(f"unknown key for {self.path}")
                    self.reply(401, {"error": "unauthorized"})
                elif self.path == "/haChatRelay":
                    self.reply(200, household.relay(body))
                elif self.path == "/haSyncDelta":
                    household.asked.set()
                    household.answer.wait(30)
                    self.reply(200, household.sync(body))
                else:
                    household.errors.append(f"unexpected request {self.path}")
                    self.reply(404, {"error": "not_found"})

            def reply(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except BrokenPipeError:
                    pass  # Home Assistant gave the request up, for example when the relay was switched off

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer((HOST, 0), Handler)
        self.url = f"http://{HOST}:{self.server.server_port}/haSyncDelta"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def sync(self, body):
        now = now_ms()
        for kind, rows in (body.get("push") or {}).items():
            for row in rows:
                doc_id = row.get("id") or f"{row['recipeId']}_owner"
                if "/" in doc_id or not doc_id:
                    self.errors.append(f"bad document id {doc_id!r}")
                known = self.docs[kind].get(doc_id)
                if kind == "history":
                    self.docs[kind][doc_id] = row
                elif known is None or row["updatedAtMs"] >= known["updatedAtMs"]:
                    self.docs[kind][doc_id] = {**(known or {}), **row, "updatedAtMs": max(row["updatedAtMs"], now)}
        pull = {kind: [{"id": doc_id, **copy.deepcopy(doc)} for doc_id, doc in docs.items()
                       if doc["cookedAtMs" if kind == "history" else "updatedAtMs"] > body["sinceMs"]]
                for kind, docs in self.docs.items()}
        self.syncs += 1
        return {"serverTimeMs": now, "syncMode": "local_primary", "accepted": {},
                "pull": {**pull, "hasMore": False, "cursor": None}}

    def relay(self, body):
        """The app's orders to Home Assistant. An order waits here until a poll takes it."""
        if body.get("action") == "complete":
            self.answers[body["jobId"]] = body
            return {}
        self.polls += 1
        time.sleep(0.2)
        return {"job": self.jobs.pop(0)} if self.jobs else {}

    def app_writes(self, kind, doc_id, at=None, **fields):
        self.docs[kind].setdefault(doc_id, {}).update(fields, updatedAtMs=at or now_ms())

    def find(self, kind, **fields):
        return [doc_id for doc_id, doc in self.docs[kind].items()
                if not doc.get("deleted") and all(doc.get(key) == value for key, value in fields.items())]


class Kitchen(Panel):
    """A Local Kitchen on the phone, connected to the household."""

    def __init__(self, page, household, ha_url):
        super().__init__(page, household, ha_url)
        self.household = household
        self.entry_id = None

    def api(self, method, path, body=None):
        return self.page.evaluate(
            "([method, path, body]) => document.querySelector('home-assistant').hass.callApi(method, path, body)",
            [method, path.removeprefix("/api/"), body])

    def set_up(self):
        flow = self.api("POST", f"{BASE_FLOW}/flow", {"handler": DOMAIN})
        created = self.api("POST", f"{BASE_FLOW}/flow/{flow['flow_id']}", {"region": "LOCAL"})
        require(created["type"] == "create_entry", "Local Kitchen created")
        self.entry_id = created["result"]["entry_id"]

    def connect(self):
        path = f"{BASE_FLOW}/options/flow"
        path += "/" + self.api("POST", path, {"handler": self.entry_id})["flow_id"]
        require(self.api("POST", path, {"next_step_id": "sync"})["step_id"] == "sync", "sync form")
        saved = self.api("POST", path, {"advanced": {
            "firebase_sync_url": self.household.url, "firebase_connector_token": TOKEN, "sync_firebase_now": True}})
        require(saved["type"] == "create_entry", "household connected")
        self.sync()

    def sync(self):
        self.api("POST", f"services/{DOMAIN}/sync_firebase?return_response", {})

    def open_panel(self):
        self.page.goto(f"{self.ha_url}/mc-recipes", wait_until="domcontentloaded")
        self.el("newRecipe").wait_for()
        self.idle()

    def titles(self, *expected):
        self.open_panel()
        cards = self.el("items").locator("button[aria-pressed]")
        for title in expected:
            self.card(title).wait_for()
        require(cards.count() == len(expected), f"{len(expected)} recipes on the screen, not {cards.count()}")

    def create(self, title, ingredient):
        editor = self.el("editor")
        self.open_panel()
        self.el("newRecipe").click()
        editor.locator('[data-key="title"]').fill(title)
        editor.locator("#editNext").click()
        editor.locator('[data-key="preparation_min"]').fill("5")
        editor.locator('[data-key="ready_in_min"]').fill("30")
        editor.locator("#editNext").click()
        editor.locator('[data-key="amount"]').fill("500")
        editor.locator('[data-key="unit"]').select_option("g")
        editor.locator('[data-key="name"]').fill(ingredient)
        editor.locator("#editNext").click()
        editor.locator('[data-key="description"]').fill("Cook everything.")
        editor.locator("#editNext").click()
        editor.locator("#editPublish").click()
        self.card(title).wait_for()
        self.idle()

    def rename(self, title, new):
        editor = self.el("editor")
        self.card(title).click()
        self.el("photoBox").locator("button.edit").click()
        editor.locator('[data-key="title"]').fill(new)
        editor.locator("#editSave").click()
        editor.wait_for(state="hidden")
        self.idle()

    def line(self, text):
        self.tab("shopping")
        return self.el("groups").locator("li").filter(has_text=text)

    # The checks

    def a_recipe_reaches_the_app(self):
        self.create(SOUP, "Potatoes")
        self.sync()
        require(len(self.household.find("recipes", title=SOUP)) == 1, "recipe in the household")

    def the_newer_change_wins(self):
        doc_id = self.household.find("recipes", title=SOUP)[0]
        self.rename(SOUP, "Changed here first")
        self.household.app_writes("recipes", doc_id, title="Changed in the app later")
        self.sync()
        self.titles("Changed in the app later")
        self.household.app_writes("recipes", doc_id, title="Changed in the app first")
        self.rename("Changed in the app later", SOUP)
        self.sync()
        self.titles(SOUP)
        require(self.household.find("recipes", title=SOUP) == [doc_id], "the later change from here is in the app")

    def a_late_tick_arrives(self):
        # The panel offers this for own recipes only with another to-do list; the action always works.
        self.api("POST", f"services/{DOMAIN}/add_to_shopping_list?return_response", {
            "recipe_ids": [int(self.household.docs["recipes"][self.household.find("recipes", title=SOUP)[0]]["remoteRefs"]["haRecipeId"])]})
        self.open_panel()
        self.line("Potatoes").wait_for()
        self.idle()
        self.sync()
        item = self.household.find("shopping", name="Potatoes")[0]
        ticked_at = now_ms()
        self.page.wait_for_timeout(50)
        self.sync()
        self.household.app_writes("shopping", item, at=ticked_at, checked=True)
        self.sync()
        self.open_panel()
        self.tab("shopping")
        self.el("groups").locator("summary").filter(has_text="Done").wait_for()
        require(self.line("Potatoes").locator("input").is_checked(), "ticked in the panel")

    def a_change_during_a_sync_arrives(self):
        item = self.household.find("shopping", name="Potatoes")[0]
        self.sync()
        self.household.asked.clear()
        self.household.answer.clear()
        try:
            self.page.evaluate("""domain => { window.qaSync = document.querySelector('home-assistant').hass
                .callApi('POST', `services/${domain}/sync_firebase?return_response`, {}); }""", DOMAIN)
            self.until(self.household.asked.is_set, "a sync is running")
            done = self.el("groups").locator("details").filter(has_text="Potatoes")
            if done.count() and done.first.get_attribute("open") is None:
                done.first.locator("summary").click()
            self.line("Potatoes").locator("input").uncheck(force=True)
            self.page.wait_for_timeout(500)
        finally:
            self.household.answer.set()
        self.page.evaluate("() => window.qaSync")
        self.idle()
        self.sync()
        require(self.household.docs["shopping"][item]["checked"] is False, "unticked in the app")

    def a_deleted_entry_stays_deleted(self):
        self.household.app_writes("shopping", self.household.find("shopping", name="Potatoes")[0], deleted=True)
        self.sync()
        self.sync()
        self.open_panel()
        self.tab("shopping")
        self.idle()
        require(self.line("Potatoes").count() == 0, "deleted line is gone")
        require(not self.household.find("shopping", name="Potatoes"), "and stays deleted in the app")

    def a_new_installation_overwrites_nothing(self):
        # A recipe that an older version sent under its local number.
        self.household.app_writes("recipes", "1000", title="Grandma's recipe", remoteRefs={"haRecipeId": 1000},
                                  ingredients=[], steps=[])
        self.page.goto(f"{self.ha_url}/config/integrations/dashboard", wait_until="domcontentloaded")
        self.connected()
        self.api("DELETE", f"{BASE_FLOW}/entry/{self.entry_id}")
        self.set_up()
        self.create(CAKE, "Flour")
        self.connect()
        self.create("Fixture Bread", "Rye flour")
        self.sync()
        everything = (SOUP, CAKE, "Fixture Bread", "Grandma's recipe")
        self.titles(*everything)
        for title in everything:
            require(len(self.household.find("recipes", title=title)) == 1, f"{title} exists once in the app")


def exercise(config):
    from playwright.sync_api import sync_playwright

    ha_port = unused_port()
    ha_url = f"http://{HOST}:{ha_port}"
    write_config(config, ha_port)
    household = Household()
    errors = []
    with (config / "worker.log").open("w+") as log, sync_playwright() as playwright:
        process = subprocess.Popen(
            [sys.executable, "-X", "faulthandler", panel_ha_playwright.__file__, "--serve", str(config), "https://127.0.0.1:9"],
            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        browser = playwright.chromium.launch(args=["--disable-background-networking"])
        page = None
        try:
            wait_started(process, config, ha_url)
            context = browser.new_context(
                locale="en-US", timezone_id="UTC", service_workers="block", viewport={"width": 390, "height": 844})
            context.set_default_timeout(15000)
            context.route("**/*", lambda route: (
                route.continue_() if route.request.url.startswith(ha_url + "/") else route.abort()))
            page = context.new_page()
            kitchen = Kitchen(page, household, ha_url)
            kitchen.log_in()
            kitchen.set_up()
            kitchen.connect()
            print("PASS a Local Kitchen is connected to the household", flush=True)
            page.on("pageerror", lambda error: errors.append(f"page error: {error}"))
            for label, step in (
                ("a recipe from the panel reaches the app", kitchen.a_recipe_reaches_the_app),
                ("the newer change wins on both sides", kitchen.the_newer_change_wins),
                ("a tick that the app sends late arrives", kitchen.a_late_tick_arrives),
                ("a change made during a sync arrives", kitchen.a_change_during_a_sync_arrives),
                ("an entry deleted in the app stays deleted", kitchen.a_deleted_entry_stays_deleted),
                ("a new installation overwrites no recipe", kitchen.a_new_installation_overwrites_nothing),
            ):
                step()
                kitchen.no_overflow(label)
                require(not household.errors, f"requests outside the contract: {household.errors}")
                require(not errors, f"browser errors: {errors}")
                if target := os.environ.get("SCREENSHOT_DIR"):
                    page.screenshot(path=str(Path(target) / f"sync-{step.__name__}.png"))
                print(f"PASS {label}", flush=True)
        except BaseException:
            print(f"Contract: {household.errors}\nBrowser errors: {errors}", file=sys.stderr)
            if page and (target := os.environ.get("SCREENSHOT_DIR")):
                page.screenshot(path=str(Path(target) / "sync-failure.png"))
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
            household.server.shutdown()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mc-sync-playwright-") as directory:
        exercise(Path(directory))
