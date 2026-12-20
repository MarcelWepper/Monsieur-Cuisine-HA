"""Einrichtung über die Oberfläche – Lidl-Login direkt in Home Assistant.

Ein Weg, und zwar der **Browser-Helfer**: Die kleine Erweiterung fängt nach dem
Lidl-Login die Weiterleitung auf die App-Adresse ab und ruft damit die
Empfangs-Adresse von HA auf. Der Einrichtungsdialog läuft von allein durch –
ohne Klick, ohne Kopieren.

Warum nur dieser Weg? Lidl übergibt den Einmal-Code ausschließlich an eine fest
in der Hersteller-App einkompilierte Adresse (``lidl-com…://login/prod``), und
die kann ein Browser nicht an Home Assistant weitergeben: In Chrome wird die
Navigation auf dieses Schema **stillschweigend verworfen** – die Adresse
erscheint nirgends, auch nicht in der Adressleiste. Abfangen kann sie daher nur
etwas, das neben der Seite mitlesen darf. Frühere Versuche über ein Lesezeichen
(``response_mode=form_post``) und über manuelles Einfügen waren in Chrome nicht
zuverlässig und sind wieder entfallen.

Ablauf: ein kurzer Hinweis-Schritt („läuft der Helfer?"), danach der External
Step mit der Lidl-Anmeldung, zuletzt ``finish`` für den Eintrag.

Technisch: Authorization Code mit PKCE. Der ``state`` trägt die Flow-ID, die
HA-Empfangsadresse und ein kurzlebiges Token, damit die Erweiterung weiß, wohin
sie den Code schicken soll, und damit HA ihn dem richtigen Dialog zuordnet.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import hmac
import secrets
import urllib.parse
from typing import Any

import probatio as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .const import (
    CALLBACK_PATH,
    START_PATH,
    CLOUD_LANGUAGES,
    CONF_MODE,
    CONF_REGION,
    CONF_SYNC_MODE,
    CONF_WAKE_SWITCH,
    LEGACY_REGION,
    LOGIN_LANGUAGES,
    MODE_LIDL,
    MODE_LOCAL,
    REGION_LABELS,
    SYNC_MODE_LOCAL_PRIMARY,
    DATA_FLOW_FINISHING,
    CONF_COMPANION_APP_ID,
    CONF_JWT,
    CONF_LIDL_REFRESH_TOKEN,
    CONF_USER_ID,
    DATA_FLOW_STARTS,
    DATA_FLOW_TOKENS,
    DOMAIN,
)
from .http import ensure_views
from .wake import wake_options, wake_problem, wake_schema
from .paste import CONF_PASTE, code_from_paste, decode_state
from .mcbridge.auth import (
    McAuthError,
    PkcePair,
    authorize_url,
    login_with_code,
    new_pkce,
)

_LOGGER = logging.getLogger(__name__)

# Link zum Browser-Helfer – als Platzhalter in die Texte gereicht. hassfest
# verbietet URLs direkt in den Übersetzungen (strings.json/translations), darum
# steht der Link hier im Code und nicht im Text.
HELPER_LINK = "https://github.com/MarcelWepper/Monsieur-Cuisine-HA/tree/main/browser-helper"


def _b64url(obj: dict[str, Any]) -> str:
    raw = json.dumps(obj, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class McConfigFlow(ConfigFlow, domain=DOMAIN):
    # Muss mit migration.CURRENT_VERSION übereinstimmen. Regel: nie anheben,
    # ohne in migration.migrate_data einen Umzug (und einen Test) zu ergänzen –
    # sonst erzwingt ein Update eine neue Anmeldung.
    VERSION = 2

    @staticmethod
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        from .smart_setup import SmartOptionsFlow
        return SmartOptionsFlow(config_entry)

    def __init__(self) -> None:
        self._region = "CY"
        self._pkce: PkcePair | None = None
        self._code: str | None = None
        # Ergebnis der Code-Einlösung; der Task sorgt dafür, dass sie genau
        # einmal läuft, auch wenn der Schritt mehrfach aufgerufen wird.
        self._login_task: asyncio.Task[Any] | None = None
        self._login: dict[str, Any] | None = None
        self._login_error: str | None = None
        # Gesetzt, wenn gerade eine **erneute** Anmeldung läuft (Reauth): dann
        # wird am Ende dieser Eintrag aufgefrischt statt ein neuer angelegt.
        self._reauth_entry: ConfigEntry | None = None
        # Link to the Lidl sign-in for the paste route, built once per dialog.
        self._manual_url: str | None = None
        # Title and data of a new entry, held while the last step is shown.
        self._new_entry: tuple[str, dict[str, Any]] | None = None

    def _helper_instructions(self) -> dict[str, str]:
        try:
            base = get_url(self.hass, allow_external=True, allow_internal=True)
        except NoURLAvailableError:
            base = "?"
        return {"helper_link": HELPER_LINK, "ha_origin": base}

    # --- Hinweis vor dem Login ------------------------------------------------
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Kurzer Hinweis, bevor sich die Lidl-Anmeldung öffnet.

        Ohne diesen Schritt sprang HA beim Hinzufügen sofort in den External
        Step und öffnete die Lidl-Seite, bevor der Nutzer überhaupt lesen
        konnte, dass dafür der Browser-Helfer laufen muss. Die Region des Kontos bestimmt die Sprache für Anmeldung und Cloud.
        """
        # Empfangs-Adresse schon jetzt registrieren – beim allerersten
        # Hinzufügen gibt es noch keinen Config-Entry, also läuft async_setup
        # noch nicht, und der Callback liefe auf 404.
        ensure_views(self.hass)

        if user_input is None:
            # Pre-select the region from Home Assistant's country setting.
            self._region = "CY" if self.hass.config.country == "CY" else LEGACY_REGION
        return await self._choose_region("user", user_input)

    async def _choose_region(self, step_id: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id=step_id,
                data_schema=vol.Schema({
                    vol.Required(CONF_REGION, default=self._region): vol.In(REGION_LABELS),
                }),
                description_placeholders=self._helper_instructions(),
            )
        self._region = user_input.get(CONF_REGION, self._region)
        if self._region == "LOCAL":
            if self._reauth_entry is not None:
                # Disconnect Lidl on an existing entry: switch to Local Kitchen while
                # keeping the same entry_id and all recipes/notes/ratings in KitchenStore.
                cleaned = {
                    k: v for k, v in self._reauth_entry.data.items()
                    if k not in (CONF_JWT, CONF_LIDL_REFRESH_TOKEN, CONF_USER_ID, CONF_COMPANION_APP_ID)
                }
                cleaned[CONF_MODE] = MODE_LOCAL
                cleaned[CONF_REGION] = "LOCAL"
                self.hass.config_entries.async_update_entry(self._reauth_entry, data=cleaned)
                await self.hass.config_entries.async_reload(self._reauth_entry.entry_id)
                return self.async_abort(reason="reconfigure_successful")
            await self.async_set_unique_id("local_kitchen")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title="Monsieur Cooking",
                data={CONF_MODE: MODE_LOCAL, CONF_REGION: "LOCAL"},
            )
        return await self.async_step_method()

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the account region after signing in to the same account."""
        reconfigured = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        assert reconfigured is not None
        self._reauth_entry = reconfigured
        self._region = reconfigured.data.get(CONF_REGION, LEGACY_REGION)
        ensure_views(self.hass)
        return await self._choose_region("reconfigure", user_input)

    # --- Erneute Anmeldung (Reauth) ------------------------------------------
    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Startet, wenn die gespeicherte Sitzung nicht mehr gilt.

        HA ruft das auf, sobald beim Abruf ``ConfigEntryAuthFailed`` fällt (der
        Koordinator wirft es bei ``McAuthError``) – etwa wenn Lidl/Tecpal den
        Refresh-Token zurückgezogen hat. Wir merken uns den betroffenen Eintrag
        und zeigen einen kurzen Hinweis; danach läuft dieselbe Anmeldung wie bei
        der Ersteinrichtung, nur wird am Ende der **bestehende** Eintrag
        aufgefrischt (siehe ``_complete``).
        """
        reauth_entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        assert reauth_entry is not None
        self._reauth_entry = reauth_entry
        self._region = reauth_entry.data.get(CONF_REGION, LEGACY_REGION)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Hinweis vor der erneuten Anmeldung – wie der Schritt ``user``.

        Auch hier muss die Empfangs-Adresse schon registriert sein, bevor sich
        die Lidl-Seite öffnet.
        """
        ensure_views(self.hass)
        if user_input is None:
            return self.async_show_form(
                step_id="reauth_confirm", data_schema=vol.Schema({}),
                description_placeholders=self._helper_instructions(),
            )
        return await self.async_step_method()

    # --- How to sign in: paste the address, or the browser helper ------------
    async def async_step_method(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose between pasting the sign-in address by hand and the browser helper."""
        return self.async_show_menu(step_id="method", menu_options=["login", "login_manual"],
                                    description_placeholders=self._helper_instructions())

    async def async_step_login_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Sign in without the helper: the user copies Lidl's final address from the developer tools."""
        if self._pkce is None:
            self._pkce = new_pkce()
        if self._manual_url is None:
            state = self._new_state()
            if state is None:
                return self.async_abort(reason="no_url")
            lidl_url = authorize_url(
                self._pkce, state=state, country=self._region, language=LOGIN_LANGUAGES[self._region]
            )
            token = self.hass.data[DOMAIN][DATA_FLOW_TOKENS][self.flow_id][0]
            self.hass.data[DOMAIN].setdefault(DATA_FLOW_STARTS, {})[self.flow_id] = lidl_url
            base = get_url(self.hass, allow_external=True, allow_internal=True)
            query = urllib.parse.urlencode({"flow": self.flow_id, "s": token, "m": "1"})
            self._manual_url = f"{base}{START_PATH}?{query}"

        errors: dict[str, str] = {}
        if user_input is not None:
            code, state = code_from_paste(user_input.get(CONF_PASTE, ""))
            if not code:
                errors[CONF_PASTE] = "paste_invalid"
            elif state is not None and not self._state_is_ours(state):
                errors[CONF_PASTE] = "paste_other_attempt"
            else:
                await self._redeem_once(code)
                return await self.async_step_finish()

        return self.async_show_form(
            step_id="login_manual",
            data_schema=vol.Schema({vol.Required(CONF_PASTE): str}),
            errors=errors,
            description_placeholders={"url": self._manual_url},
        )

    def _state_is_ours(self, state: str) -> bool:
        """Does a pasted ``state`` belong to this dialog (and not an older attempt)?"""
        try:
            data = decode_state(state)
        except (ValueError, UnicodeError):
            return False
        pending = self.hass.data.get(DOMAIN, {}).get(DATA_FLOW_TOKENS, {}).get(self.flow_id)
        expected = pending[0] if isinstance(pending, tuple) else pending
        return (isinstance(data, dict) and data.get("fid") == self.flow_id and isinstance(expected, str)
                and hmac.compare_digest(expected.encode(), str(data.get("s", "")).encode()))

    # --- Anmeldung über den Browser-Helfer (external step) --------------------
    async def async_step_login(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Lidl-Login im Browser.

        Wird zweimal durchlaufen: nach dem Hinweis baut er den External Step
        auf, und später ruft die Empfangs-Adresse ihn mit dem ``code`` wieder
        auf – HA leitet den Aufruf anhand der ``step_id`` hierher.
        """
        if self._pkce is None:
            self._pkce = new_pkce()

        # Rückmeldung vom Helfer (über die Empfangs-Adresse) → Code gesetzt
        if user_input is not None and user_input.get("code"):
            # Hier – nicht in "finish" – wird eingelöst: diesen Zweig ruft nur
            # die Empfangs-Adresse auf, und zwar genau einmal pro Anmeldung.
            self._code = user_input["code"]
            await self._redeem_once(self._code)
            return self.async_external_step_done(next_step_id="finish")

        state = self._new_state()
        if state is None:
            return self.async_abort(reason="no_url")
        lidl_url = authorize_url(
            self._pkce, state=state, country=self._region, language=LOGIN_LANGUAGES[self._region]
        )
        # "Open website" goes to a page on this Home Assistant first. It stops
        # phones and tablets, where the Lidl app would swallow the sign-in code,
        # and forwards desktop Chromium browsers to Lidl.
        token = self.hass.data[DOMAIN][DATA_FLOW_TOKENS][self.flow_id][0]
        self.hass.data[DOMAIN].setdefault(DATA_FLOW_STARTS, {})[self.flow_id] = lidl_url
        # The frontend only opens absolute http(s) links here; a relative path is dropped.
        base = get_url(self.hass, allow_external=True, allow_internal=True)
        start_url = f"{base}{START_PATH}?{urllib.parse.urlencode({'flow': self.flow_id, 's': token})}"
        # Newer frontends open the window by themselves; the link in the text
        # is the fallback when the browser blocks that pop-up.
        return self.async_external_step(
            step_id="login", url=start_url, description_placeholders={"url": start_url},
        )

    # --- state mit Flow-ID, HA-Empfangsadresse und Token ---------------------
    def _new_state(self) -> str | None:
        """Erzeugt den ``state``; None, wenn HA seine eigene Adresse nicht kennt."""
        token = secrets.token_urlsafe(16)
        self.hass.data.setdefault(DOMAIN, {}).setdefault(DATA_FLOW_TOKENS, {})[
            self.flow_id
        ] = (token, LOGIN_LANGUAGES[self._region])
        try:
            base = get_url(self.hass, allow_external=True, allow_internal=True)
        except NoURLAvailableError:
            return None
        return _b64url({"fid": self.flow_id, "cb": base + CALLBACK_PATH, "s": token})

    # --- Code-Einlösung: genau EINMAL pro Vorgang ----------------------------
    async def _redeem_once(self, code: str) -> None:
        """Den Einmal-Code einlösen – und zwar garantiert nur ein einziges Mal.

        Lidl gibt den Code nur einmal her; ein zweiter Tausch endet zwangsläufig
        mit ``invalid_grant``. Genau das ist passiert, weil den Abschluss-Schritt
        **zwei** Treiber aufrufen können: der noch offene Einrichtungsdialog
        (den HA über ``EVENT_DATA_ENTRY_FLOW_PROGRESSED`` weckt) und die
        Empfangs-Adresse. Deshalb hängt die Einlösung an einem gemeinsamen Task:
        wer auch immer zweiter ist, wartet auf dasselbe Ergebnis statt den Code
        erneut zu verbrennen.
        """
        if self._login_task is None:
            session = async_get_clientsession(self.hass)
            identity = {}
            if self._reauth_entry is not None and (app_id := self._reauth_entry.data.get(CONF_COMPANION_APP_ID)):
                identity["companion_app_id"] = app_id
            assert self._pkce is not None  # set when the dialog opened
            self._login_task = self.hass.async_create_task(
                login_with_code(session, code, self._pkce.verifier, language=CLOUD_LANGUAGES[self._region],
                                **identity)
            )
        try:
            self._login = await self._login_task
        except McAuthError as err:
            self._login_error = "invalid_auth"
            _LOGGER.warning("MC-Einloesung: fehlgeschlagen (McAuthError): %s", err)
        except Exception as err:  # noqa: BLE001
            self._login_error = "cannot_connect"
            _LOGGER.warning("MC-Einloesung: Verbindung fehlgeschlagen: %s", err)
        else:
            _LOGGER.debug("MC-Einloesung: erfolgreich")

    # --- Abschluss ------------------------------------------------------------
    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Nur noch den Eintrag anlegen – ohne Netzverkehr.

        Die Einlösung ist absichtlich schon im External Step passiert (siehe
        ``_redeem_once``). Dieser Schritt hier kann von zwei Seiten aufgerufen
        werden; er muss deshalb billig und wiederholbar sein.
        """
        # Diesen Schritt beanspruchen – **synchron**, vor dem ersten await.
        # Daran erkennt die Empfangs-Adresse, dass der Dialog den Abschluss
        # schon übernommen hat, und hält sich heraus. Ohne diese Markierung
        # sahen beide Treiber den Flow noch als "offen" (HA entfernt ihn erst,
        # nachdem der Eintrag angelegt UND eingerichtet ist) und liefen
        # gleichzeitig los – Ergebnis: ein Eintrag plus ein
        # already_configured-Dialog.
        self.hass.data.setdefault(DOMAIN, {}).setdefault(
            DATA_FLOW_FINISHING, set()
        ).add(self.flow_id)

        self.hass.data.get(DOMAIN, {}).get(DATA_FLOW_TOKENS, {}).pop(self.flow_id, None)
        if self._login_error is not None:
            return self.async_abort(reason=self._login_error)
        if self._login is None:
            _LOGGER.warning("MC-Finish: kein Anmeldeergebnis vorhanden")
            return self.async_abort(reason="invalid_auth")
        return await self._complete(self._login)

    # --- Eintrag anlegen oder (bei Reauth) auffrischen -----------------------
    async def _complete(self, result: dict[str, Any]) -> ConfigFlowResult:
        user = result.get("user", {})
        uid = str(user.get("id"))
        data = {
            CONF_REGION: self._region,
            CONF_JWT: result["jwt"],
            CONF_USER_ID: user.get("id"),
            CONF_COMPANION_APP_ID: result["companion_app_id"],
            CONF_LIDL_REFRESH_TOKEN: result.get("lidl_refresh_token"),
        }

        # Erneute Anmeldung: den bestehenden Eintrag auffrischen statt einen
        # zweiten anzulegen. Meldet sich jemand mit einem **anderen** Konto an,
        # brechen wir ab – sonst würden fremde Tokens in den Eintrag geschrieben.
        if self._reauth_entry is not None:
            upgrading_local = (
                self._reauth_entry.data.get(CONF_MODE) == MODE_LOCAL
                or self._reauth_entry.unique_id == "local_kitchen"
            )
            if not upgrading_local and self._reauth_entry.unique_id not in (None, uid):
                return self.async_abort(reason="reauth_account_mismatch")
            if upgrading_local:
                for other in self.hass.config_entries.async_entries(DOMAIN):
                    if other.entry_id != self._reauth_entry.entry_id and other.unique_id == uid:
                        return self.async_abort(reason="already_configured")
                options = dict(self._reauth_entry.options)
                options.setdefault(CONF_SYNC_MODE, SYNC_MODE_LOCAL_PRIMARY)
                self.hass.config_entries.async_update_entry(
                    self._reauth_entry,
                    unique_id=uid,
                    data={**self._reauth_entry.data, **data, CONF_MODE: MODE_LIDL},
                    options=options,
                )
            else:
                self.hass.config_entries.async_update_entry(
                    self._reauth_entry,
                    data={**self._reauth_entry.data, **data, CONF_MODE: MODE_LIDL},
                )
            await self.hass.config_entries.async_reload(self._reauth_entry.entry_id)
            reason = "reconfigure_successful" if self.context["source"] == "reconfigure" else "reauth_successful"
            return self.async_abort(reason=reason)

        await self.async_set_unique_id(uid)
        self._abort_if_unique_id_configured()
        self._new_entry = (user.get("displayName") or "Monsieur Cuisine", data)
        return await self.async_step_wake()

    # --- Last step: wake a sleeping Smart through its plug -------------------
    async def async_step_wake(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Optional setting; it can be changed later under Configure."""
        errors: dict[str, str] = {}
        if user_input is not None:
            problem = wake_problem(self.hass, user_input)
            if problem is None:
                assert self._new_entry is not None  # set by _complete before this step is shown
                title, data = self._new_entry
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=title, data=data, options=wake_options(user_input))
            errors[CONF_WAKE_SWITCH] = problem
        return self.async_show_form(step_id="wake", data_schema=wake_schema(user_input or {}), errors=errors)

    # --- Aufräumen -----------------------------------------------------------
    def async_remove(self) -> None:
        """Spuren des Vorgangs entfernen, wenn HA den Flow verwirft.

        Greift auch, wenn der Nutzer den Dialog abbricht – sonst blieben Token
        und Beanspruchung in ``hass.data`` liegen.
        """
        daten = self.hass.data.get(DOMAIN, {})
        daten.get(DATA_FLOW_TOKENS, {}).pop(self.flow_id, None)
        daten.get(DATA_FLOW_STARTS, {}).pop(self.flow_id, None)
        daten.get(DATA_FLOW_FINISHING, set()).discard(self.flow_id)
