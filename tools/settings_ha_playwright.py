#!/usr/bin/env python3
"""Fill in every form of the integration in a real Home Assistant and check what was saved (H032).

Accounts, the connected app and all settings are set by clicks and typing only. After saving, each
form is opened again and must show what was entered; where a setting has an effect, that is checked
as well. The runner goes round twice: German on a phone and English on a computer.

Home Assistant and its frontend are the real ones, the plugs come from its ``kitchen_sink``
integration. The Lidl cloud and the IHateCooking household are simulated. Home Assistant's API only
creates the second user and reads results.
"""
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
import time

import panel_ha_playwright
from lidl_cloud_fixture import CODE, CloudThread, LidlCloud
from panel_ha_playwright import AGENT, HOME_LIST, wait_started, write_config
from real_ha_playwright import BASE_FLOW, DOMAIN, HOST, RELAY_USER, ROOT, TOKEN, require, stop_worker, unused_port
from screens_ha_playwright import LOOKS, Screens, new_page
from sync_ha_playwright import Household, Kitchen

OTHER_TOKEN = "other-household.other-connector.other-secret"
PASTE = "lidl-com.monsieur-cuisine.Companion://login/prod?code="
PLUG, PLUG_WITHOUT_METER = "Outlet 1", "Hub switch"
WATTS = "4.5"
RECIPE, SALTY = "Fixture Potatoes", "Fixture Salt dough"


class Settings(Screens, Kitchen):
    """Uses the dialogs as a person does."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.household = self.other = None
        self.config = self.words["config"]
        self.options = self.words["options"]
        german = self.language.startswith("de")
        self.finish = re.compile("^(Fertigstellen|Überspringen und fertigstellen)$" if german else "^(Finish|Skip and finish)$")
        self.clear = "Löschen" if german else "Clear"
        self.reconfigure = "Neu konfigurieren" if german else "Reconfigure"

    # Parts of a form

    @property
    def form(self):
        return self.page.locator("dialog-data-entry-flow")

    def named(self, role, label):
        """A control by the beginning of its label. Home Assistant adds a value or a star behind it."""
        return self.form.get_by_role(role, name=re.compile("^" + re.escape(label))).first

    def tick(self, label, on=True):
        box = self.named("checkbox", label)
        if box.is_checked() != on:
            box.click(force=True)  # a real click; its own drawing lies over the input
        require(box.is_checked() == on, f"{label} is {'on' if on else 'off'}")

    def choose(self, label):
        self.named("radio", label).click()

    def pick(self, label, option):
        """An entity from the list that opens."""
        self.named("button", label).click()
        self.named("option", option).click()
        self.named("button", f"{label} {option}").wait_for()

    def empty(self, label):
        """The cross in an entity field."""
        field = self.form.locator("ha-selector-entity").filter(has=self.page.get_by_role("button", name=re.compile("^" + re.escape(label))))
        field.get_by_role("button", name=self.clear, exact=True).click()

    def error(self, message):
        alert = self.form.locator("ha-alert").filter(has_text=message)
        try:
            alert.first.wait_for()
        except Exception as err:
            raise AssertionError(f"the form does not show: {message}") from err
        self.no_overflow(message)

    def expect(self, checked=(), unchecked=(), values=None):
        for label in checked:
            require(self.chosen(label), f"saved as on: {label}")
        for label in unchecked:
            require(not self.chosen(label), f"saved as off: {label}")
        for label, value in (values or {}).items():
            role = "spinbutton" if self.form.get_by_role("spinbutton", name=re.compile("^" + re.escape(label))).count() else "textbox"
            shown = self.named(role, label).input_value()
            require(shown == value, f"{label} shows {shown!r}, not {value!r}")

    def chosen(self, label):
        both = self.form.get_by_role("checkbox").or_(self.form.get_by_role("radio"))
        return both.and_(self.form.get_by_role("checkbox", name=re.compile("^" + re.escape(label)))
                         .or_(self.form.get_by_role("radio", name=re.compile("^" + re.escape(label))))).first.is_checked()

    def selector_text(self, key, value):
        return self.words["selector"][key]["options"][value]

    # Whole dialogs

    def open_step(self, step, title=None):
        menu = self.configure()
        self.dialog(menu[step]).click()
        self.dialog(self.options["step"][title or step]["title"]).first.wait_for()
        self.page.wait_for_timeout(300)
        return self.options["step"][title or step]["data"]

    def save(self):
        """Sends the form and closes the message that it was saved."""
        self.next()
        self.done()

    def done(self):
        self.form.get_by_role("button", name=self.finish).click()
        self.form.get_by_role("button", name=self.finish).wait_for(state="detached")

    def aborted(self, reason):
        self.form.get_by_text(self.config["abort"][reason], exact=True).wait_for()
        self.form.locator("ha-dialog-footer, .buttons").get_by_role("button").last.click()

    def entries(self):
        return self.api("GET", f"{BASE_FLOW}/entry?domain={DOMAIN}")

    def one_account(self, title):
        self.until(lambda: [(e["title"], e["state"]) for e in self.entries()] == [(title, "loaded")], f"one account: {title}")
        self.entry_id = self.entries()[0]["entry_id"]

    def add(self, region):
        self.go(f"/config/integrations/dashboard/add?domain={DOMAIN}")
        self.page.locator("dialog-box").get_by_role("button", name="OK", exact=True).click()
        self.dialog(self.config["step"]["user"]["title"]).first.wait_for()
        self.choose(region)
        self.next()

    def account_menu(self, label):
        self.go(f"/config/integrations/integration/{DOMAIN}")
        row = self.page.locator("ha-config-entry-row").first
        row.locator("ha-dropdown, ha-md-button-menu, ha-button-menu").first.click()
        row.locator("ha-dropdown-item").get_by_text(label, exact=True).locator("visible=true").first.click()

    def remove_account(self):
        label = {"de": "Löschen", "en": "Delete"}[self.language[:2]]
        self.account_menu(label)
        self.page.locator("dialog-box").get_by_role("button", name=label, exact=True).click()
        self.until(lambda: not self.entries(), "the account is gone")

    def picture(self, name):
        if target := os.environ.get("SCREENSHOT_DIR"):
            self.page.screenshot(path=str(Path(target) / f"settings-{self.look}-{name}.png"))

    # The Local Kitchen

    def local_kitchen_is_added(self):
        self.add("Local Kitchen")
        self.done()
        self.one_account("Monsieur Cooking")
        self.add("Local Kitchen")
        self.aborted("already_configured")
        self.one_account("Monsieur Cooking")
        self.create(RECIPE, "Potatoes")
        self.create(SALTY, "Salz")

    def app_is_connected_on_its_page(self):
        text = {"de": ("Verbunden.", "Die Cloud lehnt das Token ab.", "Das ist kein Verbindungs-Token."),
                "en": ("Connected.", "The cloud rejected the token.", "That is not a connector token.")}[self.language[:2]]
        status = self.page.locator("mc-connect-panel [role=status]")
        button = self.page.locator("mc-connect-panel button")
        self.go("/mc-connect")
        self.page.locator("mc-connect-panel input").fill("nonsense")
        button.click()
        status.filter(has_text=text[2]).wait_for()
        self.household.refusals_expected = True
        self.page.locator("mc-connect-panel input").fill(OTHER_TOKEN)
        button.click()
        status.filter(has_text=text[1]).wait_for()
        self.household.refusals_expected = False
        require(self.household.refused, "the wrong key was tried")
        self.open_step("sync")
        self.close()
        # As the app opens it: the key is in the address and disappears from it at once.
        self.go(f"/mc-connect/{TOKEN}")
        button.click()
        status.filter(has_text=text[0]).wait_for()
        require(TOKEN not in self.page.url, "the key is not left in the address bar")
        self.until(lambda: self.household.find("recipes", title=RECIPE), "the recipe is in the app")

    def connected_app_syncs_and_disconnects(self):
        words = self.open_step("sync", "sync_connected")
        self.form.get_by_text(re.compile(re.escape(time.strftime("%d.%m.%Y", time.gmtime())))).first.wait_for()
        before = self.household.syncs
        self.tick(words["sync_firebase_now"])
        self.picture("sync-connected")
        self.save()
        require(self.household.syncs > before, "synced at once")

        self.household.token, self.household.refusals_expected = "a.b.c", True
        self.open_step("sync", "sync_connected")
        self.tick(words["sync_firebase_now"])
        self.next()
        self.error(self.options["error"]["firebase_rejected"])
        self.close()
        self.household.token, self.household.refusals_expected = TOKEN, False

        self.open_step("sync", "sync_connected")
        self.tick(words["disconnect_firebase"])
        self.save()
        self.open_step("sync")
        self.close()
        before = self.household.syncs
        self.api("POST", "services/homeassistant/reload_config_entry", {"entry_id": self.entry_id})
        self.one_account("Monsieur Cooking")
        require(self.household.syncs == before, "nothing is sent after disconnecting")

    def advanced(self):
        name = self.options["step"]["sync"]["sections"]["advanced"]["name"]
        self.form.get_by_role("button", name=name, exact=True).click()
        self.page.wait_for_timeout(500)  # it unfolds and pushes the rest down
        return self.options["step"]["sync"]["sections"]["advanced"]["data"]

    def app_is_connected_by_hand(self):
        errors = self.options["error"]
        self.open_step("sync")
        words = self.advanced()
        address, key = words["firebase_sync_url"], words["firebase_connector_token"]
        self.named("textbox", address).wait_for()
        for url, token, problem in (
            ("http://example.org/haSyncDelta", OTHER_TOKEN, "firebase_url_invalid"),
            (self.other.url, "nonsense", "firebase_token_invalid"),
            (self.other.url, "", "firebase_pair_incomplete"),
            (f"http://{HOST}:9/haSyncDelta", OTHER_TOKEN, "firebase_unreachable"),
            (self.other.url, TOKEN, "firebase_rejected"),
        ):
            self.other.refusals_expected = problem == "firebase_rejected"
            self.named("textbox", address).fill(url)
            self.named("textbox", key).fill(token)
            self.tick(words["sync_firebase_now"])
            self.next()
            self.error(errors[problem])
            self.expect(checked=[words["sync_firebase_now"]], values={address: url, key: token})
            self.picture(problem)
        self.other.refusals_expected = False
        self.close()
        self.open_step("sync")  # none of this was saved
        self.advanced()
        self.expect(values={address: "", key: ""})
        self.named("textbox", address).fill(self.other.url)
        self.named("textbox", key).fill(OTHER_TOKEN)
        self.tick(words["sync_firebase_now"])
        self.save()
        for title in (RECIPE, SALTY):
            require(self.other.find("recipes", title=title), f"{title} is in the other household too")
        self.open_step("sync", "sync_connected")
        self.close()

    def shopping_is_saved(self):
        words = self.open_step("shopping")
        listed, style, staples = words["shopping_list"], words["list_style"], words["skip_staples"]
        lines, products = (self.selector_text("list_style", key) for key in ("lines", "products"))
        self.pick(listed, "QA Home List")
        self.choose(lines)
        self.tick(staples)
        self.save()
        self.open_step("shopping")
        self.named("button", f"{listed} QA Home List").wait_for()
        self.expect(checked=[lines, staples], unchecked=[products])
        self.picture("shopping")
        self.close()
        self.open_panel()
        for title in (RECIPE, SALTY):
            self.card(title).click()
            self.idle()
            if self.el("recipeIngredients").get_attribute("open") is None:
                self.unfold(self.el("recipeIngredients"))
            self.el("addShopping").click()
            self.idle()
        items = [item["summary"] for item in self.page.evaluate("""async entity_id =>
            (await document.querySelector("home-assistant").hass.callWS({type: "todo/item/list", entity_id})).items""", HOME_LIST)]
        require(any("Potatoes" in item for item in items), f"the chosen list is used: {items}")
        require(not any("Salz" in item for item in items), f"staples are left out: {items}")

        self.open_step("shopping")
        self.empty(listed)
        self.choose(products)
        self.tick(staples, False)
        self.save()
        self.open_step("shopping")
        require(not self.form.get_by_role("button", name=re.compile("QA Home List")).count(), f"{listed} is empty again")
        self.expect(checked=[products], unchecked=[lines, staples])
        self.close()
        require(style in self.options["step"]["shopping"]["data"].values(), "label of the list style")

    def assistant_is_saved(self):
        words = self.open_step("assistant")
        levels = {level: self.selector_text("ai_access", level) for level in ("read", "shopping", "full")}
        self.pick(words["chat_agent"], "QA Cook")
        self.choose(levels["read"])
        self.named("textbox", words["ai_instructions"]).fill("Fry for 7 minutes.\nNo coriander & no \"cumin\".")
        self.tick(words["ai_tools"], False)
        self.save()
        self.open_step("assistant")
        self.named("button", f"{words['chat_agent']} QA Cook").wait_for()
        self.expect(checked=[levels["read"]], unchecked=[words["ai_tools"], levels["shopping"], levels["full"]],
                    values={words["ai_instructions"]: "Fry for 7 minutes.\nNo coriander & no \"cumin\"."})
        self.picture("assistant")
        self.tick(words["ai_tools"])
        self.choose(levels["shopping"])
        self.named("textbox", words["ai_instructions"]).fill("")
        self.save()
        self.open_step("assistant")
        self.expect(checked=[words["ai_tools"], levels["shopping"]], unchecked=[levels["read"]], values={words["ai_instructions"]: ""})
        self.close()
        self.open_panel()
        self.tab("chat")
        self.until(lambda: self.el("chatAgent").input_value() == AGENT, "the bot starts with the chosen agent")

    def relay_is_saved(self):
        errors, household = self.options["error"], self.other
        words = self.open_step("relay")
        self.tick(words["relay_enabled"])
        self.next()
        self.error(errors["relay_agent_invalid"])
        self.error(errors["relay_user_invalid"])
        self.pick(words["relay_agent"], "QA Cook")
        self.named("button", words["relay_user"]).click()
        people = self.form.get_by_role("menuitem")
        require(people.all_inner_texts() == [RELAY_USER], "only people without administrator rights are offered")
        people.first.click()
        self.picture("relay")
        self.save()
        self.until(lambda: household.polls, "the app is asked for orders")
        household.jobs.append({"id": f"job-{self.look}", "uid": "app-user", "chatId": f"chat-{self.look}",
                               "message": "What is planned?", "language": self.language})
        self.until(lambda: f"job-{self.look}" in household.answers, "the app gets an answer")
        require("Planner tool" in household.answers[f"job-{self.look}"].get("text", ""), "the chosen agent answered")
        self.open_step("relay")
        self.expect(checked=[words["relay_enabled"]])
        self.named("button", f"{words['relay_agent']} QA Cook").wait_for()
        self.form.get_by_text(RELAY_USER, exact=True).locator("visible=true").first.wait_for()
        self.tick(words["relay_enabled"], False)
        self.save()
        self.quiet(household)

        # Disconnecting the app switches the relay off as well.
        self.open_step("relay")
        self.tick(words["relay_enabled"])
        self.save()
        polls = household.polls
        self.until(lambda: household.polls > polls, "the relay runs again")
        connected = self.open_step("sync", "sync_connected")
        self.tick(connected["disconnect_firebase"])
        self.save()
        self.quiet(household)
        self.open_step("relay")
        self.expect(unchecked=[words["relay_enabled"]])
        self.close()

    def quiet(self, household):
        self.page.wait_for_timeout(1000)  # a request that is under way may still end
        polls = household.polls
        self.page.wait_for_timeout(1500)
        require(household.polls == polls, "the app is no longer asked for orders")

    # A Lidl account

    def sign_in_form(self):
        method = self.config["step"]["method"]
        self.dialog(method["title"]).first.wait_for()
        self.dialog(method["menu_options"]["login_manual"]).click()
        self.dialog(self.config["step"]["login_manual"]["title"]).first.wait_for()
        return self.named("textbox", self.config["step"]["login_manual"]["data"]["redirect"])

    def lidl_account_is_added(self):
        errors, words = self.config["error"], self.config["step"]["wake"]["data"]
        self.cloud.allow_new_sign_in()
        self.add("Deutsch")
        address = self.sign_in_form()
        address.fill("nonsense!")
        self.next()
        self.error(errors["paste_invalid"])
        address.fill(f"{PASTE}{CODE}&state=eyJmaWQiOiJvdGhlciIsInMiOiJvdGhlciJ9")
        self.next()
        self.error(errors["paste_other_attempt"])
        address.fill(PASTE + CODE)
        self.next()
        self.dialog(self.config["step"]["wake"]["title"]).first.wait_for()
        self.wake_errors(words, errors)
        self.save()
        self.one_account("Fixture Kitchen")
        self.open_step("wake")
        self.named("button", f"{words['wake_switch']} {PLUG}").wait_for()
        self.expect(checked=[words["wake_smart"]], values={words["asleep_watts"]: WATTS})
        self.picture("wake")
        self.close()

        first = self.cloud.jwt, self.cloud.companion_id
        self.cloud.allow_new_sign_in()
        self.add("Deutsch")
        self.sign_in_form().fill(PASTE + CODE)
        self.next()
        self.aborted("already_configured")
        self.cloud.jwt, self.cloud.companion_id = first  # the simulated cloud knows one session at a time
        self.one_account("Fixture Kitchen")

    def wake_errors(self, words, errors):
        self.tick(words["wake_smart"])
        self.next()
        self.error(errors["wake_no_switch"])
        self.pick(words["wake_switch"], PLUG_WITHOUT_METER)
        self.next()
        self.error(errors["wake_no_power"])
        self.pick(words["wake_switch"], PLUG)
        self.named("spinbutton", words["asleep_watts"]).fill(WATTS)

    def waking_is_saved(self):
        words = self.open_step("wake")
        self.tick(words["wake_smart"], False)
        self.empty(words["wake_switch"])
        self.named("spinbutton", words["asleep_watts"]).fill("3")
        self.save()
        self.open_step("wake")
        self.expect(unchecked=[words["wake_smart"]], values={words["asleep_watts"]: "3"})
        require(not self.form.get_by_role("button", name=re.compile(PLUG)).count(), "the plug is empty again")
        self.wake_errors(words, self.options["error"])
        self.save()
        self.open_step("wake")
        self.named("button", f"{words['wake_switch']} {PLUG}").wait_for()
        self.expect(checked=[words["wake_smart"]], values={words["asleep_watts"]: WATTS})
        self.close()

    def lidl_sync_is_saved(self):
        words = self.options["step"]["sync"]
        fields = words["sections"]["advanced"]["data"]
        modes = {mode: self.selector_text("sync_mode", mode) for mode in ("local_primary", "lidl_primary", "local_only")}
        own = "GET /api/v3/auth/user/recipes"
        for mode in ("local_primary", "local_only"):
            self.open_step("sync")
            self.advanced()
            self.choose(modes[mode])
            before = self.cloud.routes.get(own, 0)
            self.tick(words["data"]["sync_now"])
            self.save()
            require(self.cloud.routes.get(own, 0) > before, "the account's recipes are read at once")
            self.open_step("sync")
            self.advanced()
            self.expect(checked=[modes[mode]], unchecked=[modes[other] for other in modes if other != mode])
            self.picture(f"sync-{mode}")
            self.close()

        # Connected while the sync is switched off: paused until it is started again.
        household = self.household
        self.open_step("sync")
        self.advanced()
        self.named("textbox", fields["firebase_sync_url"]).fill(household.url)
        self.named("textbox", fields["firebase_connector_token"]).fill(TOKEN)
        self.save()
        paused = self.open_step("sync", "sync_paused")
        before = household.syncs
        self.tick(paused["resume_firebase"])
        self.save()
        self.dialog_of("sync", "sync_never")
        self.tick(self.options["step"]["sync_never"]["data"]["sync_firebase_now"])
        self.save()
        require(household.syncs > before, "the sync runs again")
        self.open_step("sync", "sync_connected")
        self.close()

    def dialog_of(self, step, title):
        self.open_step(step, title)
        self.form.get_by_text(self.options["step"][title]["description"], exact=True).wait_for()

    def smart_is_paired(self):
        errors, issue = self.options["error"], self.words["issues"]["smart_not_paired"]["title"]
        self.go("/config/repairs")
        self.page.get_by_text(issue).first.wait_for()
        words = self.open_step("pair")
        code = self.named("textbox", words["smart_pairing_qr"])
        code.fill("nonsense")
        self.next()
        self.error(errors["invalid_qr"])
        code.fill(self.cloud.pairing_code().replace(self.cloud.pairing_record, "expired"))
        self.next()
        self.error(errors["pair_rejected"])
        code.fill(self.cloud.pairing_code().replace("fixture-smart", "somebody-elses-smart"))
        self.next()
        self.error(errors["pair_unconfirmed"])
        code.fill(self.cloud.pairing_code())
        self.save()
        require(self.cloud.paired == ["fixture-smart"], "paired with the cloud")
        self.go("/config/repairs")
        self.connected()
        self.page.wait_for_timeout(500)
        require(not self.page.get_by_text(issue).count(), "the repair notice is gone")

        # The page that a phone opens from this dialog.
        self.go("/mc-smart-pairing")
        root = self.page.locator("mc-smart-pairing")
        self.page.wait_for_function("el => !el.disabled", arg=root.locator("input.file").element_handle())
        root.locator("details summary").click()
        root.locator("#qr-text").fill(self.cloud.pairing_code())
        root.locator("form [type=submit]").click()
        done = {"de": "Dein Smart ist mit Home Assistant gekoppelt.", "en": "Your Smart is paired with Home Assistant."}
        root.locator("[role=status]").filter(has_text=done[self.language[:2]]).wait_for()
        require(self.cloud.paired == ["fixture-smart"] * 2, "paired again on the page")
        self.cloud.paired.clear()

    def signed_in_again(self):
        companion = self.cloud.companion_id
        for user_id, reason in ((78, "reauth_account_mismatch"), (77, "reauth_successful")):
            self.cloud.withdraw_session()
            self.api("POST", f"{BASE_FLOW}/entry/{self.entry_id}/reload")
            self.go(f"/config/integrations/integration/{DOMAIN}")
            self.page.get_by_role("button", name=self.reconfigure, exact=True).first.click()
            self.dialog(self.config["step"]["reauth_confirm"]["title"]).first.wait_for()
            self.next()
            self.cloud.allow_new_sign_in()
            self.cloud.user_id = user_id
            self.sign_in_form().fill(PASTE + CODE)
            self.next()
            self.aborted(reason)
        self.one_account("Fixture Kitchen")
        require(self.cloud.companion_id == companion, "the Smart stays paired: same companion id")
        words = self.open_step("wake")
        self.expect(checked=[words["wake_smart"]], values={words["asleep_watts"]: WATTS})
        self.close()

    def language_is_changed(self):
        title = self.config["step"]["reconfigure"]["title"]
        for region, language in (("English", "en-US"), ("Deutsch", "de-DE")):
            self.account_menu(self.reconfigure)
            self.dialog(title).first.wait_for()
            require(not self.chosen(region), "the other language is still chosen")
            self.choose(region)
            self.next()
            self.cloud.allow_new_sign_in()
            field = self.sign_in_form()
            field.fill(PASTE + CODE)
            self.cloud.language = language
            self.next()
            self.aborted("reconfigure_successful")
            self.one_account("Fixture Kitchen")
        # Without Lidl: the account becomes a Local Kitchen and keeps its recipes.
        self.account_menu(self.reconfigure)
        self.dialog(title).first.wait_for()
        require(self.chosen("Deutsch"), "the language was saved")
        self.choose("Local Kitchen")
        self.next()
        self.aborted("reconfigure_successful")
        self.until(lambda: self.entries()[0]["state"] == "loaded", "loaded without Lidl")
        require("pair" not in self.menu_keys(), "a Local Kitchen has no Smart to pair")
        self.open_panel()
        self.card(panel_ha_playwright.OWN).wait_for()

    def menu_keys(self):
        menu = self.configure()
        keys = [key for key, text in menu.items() if self.dialog(text).count()]
        self.close()
        return keys


def round_trip(browser, ha_url, cloud, household, look):
    settings = new_page(browser, ha_url, *look, cloud=cloud, kind=Settings)
    settings.household, settings.other = household, Household(OTHER_TOKEN)
    people = settings.page.evaluate("""() => document.querySelector("home-assistant").hass.callWS({type: "config/auth/list"})""")
    if RELAY_USER not in [person["name"] for person in people]:
        settings.page.evaluate("""name => document.querySelector("home-assistant").hass
            .callWS({type: "config/auth/create", name, group_ids: ["system-users"]})""", RELAY_USER)
    for label, step in (
        ("a Local Kitchen is added once", settings.local_kitchen_is_added),
        ("the app is connected on its page, a wrong key is refused", settings.app_is_connected_on_its_page),
        ("the connected app syncs on request and is disconnected", settings.connected_app_syncs_and_disconnects),
        ("the app is connected by hand; each mistake is named", settings.app_is_connected_by_hand),
        ("the shopping settings are saved, used and cleared", settings.shopping_is_saved),
        ("the assistant settings are saved and used", settings.assistant_is_saved),
        ("the relay is saved, answers and stops", settings.relay_is_saved),
        ("the Local Kitchen is deleted", settings.remove_account),
        ("a Lidl account is added once, with its plug", settings.lidl_account_is_added),
        ("waking is switched off, on and changed", settings.waking_is_saved),
        ("the Lidl sync is saved, paused and started", settings.lidl_sync_is_saved),
        ("the Smart is paired in the dialog and on the page", settings.smart_is_paired),
        ("signing in again keeps the settings", settings.signed_in_again),
        ("the language is changed, then Lidl is left", settings.language_is_changed),
        ("the account is deleted", settings.remove_account),
    ):
        step()
        require(not cloud.violations, f"requests outside the cloud's contract: {cloud.violations}")
        for app in (settings.household, settings.other):
            require(not app.errors, f"requests outside the app's contract: {app.errors}")
        require(not settings.errors, f"browser errors: {settings.errors}")
        print(f"PASS {look[0]}: {label}", flush=True)
    settings.other.server.shutdown()


def main():
    from playwright.sync_api import sync_playwright

    ha_port = unused_port()
    ha_url = f"http://{HOST}:{ha_port}"
    cloud, household = LidlCloud(), Household()
    with tempfile.TemporaryDirectory(prefix="mc-settings-playwright-") as directory:
        config = Path(directory)
        write_config(config, ha_port)
        with (config / "configuration.yaml").open("a", encoding="utf-8") as file:
            file.write("kitchen_sink:\n")
        with CloudThread(cloud, config) as server, (config / "worker.log").open("w+") as log, sync_playwright() as playwright:
            process = subprocess.Popen(
                [sys.executable, "-X", "faulthandler", panel_ha_playwright.__file__, "--serve", str(config), cloud.base],
                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                env={**os.environ, "REQUESTS_CA_BUNDLE": str(server.bundle), "QA_SYNC_URL": household.url})
            browser = playwright.chromium.launch(args=["--disable-background-networking"])
            try:
                wait_started(process, config, ha_url)
                for look in LOOKS:
                    round_trip(browser, ha_url, cloud, household, look)
                for context in browser.contexts:
                    context.close()
            except BaseException:
                if (target := os.environ.get("SCREENSHOT_DIR")) and browser.contexts:
                    browser.contexts[-1].pages[-1].screenshot(path=str(Path(target) / "settings-failure.png"))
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


if __name__ == "__main__":
    main()
