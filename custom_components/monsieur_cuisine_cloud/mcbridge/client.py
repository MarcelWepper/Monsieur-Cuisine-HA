"""Asynchroner Client für die (inoffizielle) Tecpal-Cloud des Monsieur Cuisine.

Inoffiziell, keine Verbindung zu Lidl oder Tecpal. Nur für das eigene Konto,
schonende Abstände zwischen den Aufrufen.

Stand der Verifikation (11.10.2026):
  ✔ Pfade und Formate aller Methoden (Website-Proxy bzw. App-Mitschnitt)
  ✔ Token-Erneuerung POST /sso/token (grant_type=refresh_token)
  ✘ Erstanmeldung mit E-Mail/Passwort – noch nicht mitgeschnitten
  ✘ Welcher Token im Authorization-Header steht (Access-Token oder App-JWT)
"""
from __future__ import annotations

import asyncio
from datetime import date
import json as jsonlib
import logging
import time
import uuid
from typing import Any, Awaitable, Callable

import aiohttp

from .crypto import decrypt_login_response, encrypt_login_payload
from .payload import STATUS_PRIVATE
from .smart import connect_request, open_recipe_request, pairing_request

_LOGGER = logging.getLogger(__name__)

API_BASE = "https://mc-api.tecpal.com"
CLIENT_ID = "monsieurcuisineappcompanionclient"
USER_AGENT = "Monsieur-Cuisine-HA (unofficial)"
# The Android companion app 1.4.3 (build 10040315) adds these to every request in its
# OkHttp interceptor; without them its routes answer code 90002 "Invalid request header".
COMPANION_APP_HEADERS = {"Device-Type": "android", "AppMinorVersion": "10040315"}
WEB_APP_HEADERS = {"Device-Type": "web"}
DEFAULT_LIST_ID = 0
MAX_CUSTOM_LISTS = 50
MAX_LIST_NAME_LENGTH = 50
MIN_INTERVAL_S = 1.0
_DEVICE_COMMAND_PATH = "iot/v1/sendCommand"


class McApiError(Exception):
    def __init__(self, status: int, code: Any = None, message: str = "", data: Any = None):
        super().__init__(f"HTTP {status} code={code}: {message} {data or ''}".strip())
        self.status, self.code, self.message, self.data = status, code, message, data


def rejection_note(body: Any, *credentials: Any) -> str:
    """The vendor's short reason for a refused Smart request, without credentials."""
    note = body.get("message") if isinstance(body, dict) else None
    if not isinstance(note, str) or not note.strip():
        return "Smart request rejected"
    if any(isinstance(item, str) and item and item in note for item in credentials):
        return "Smart request rejected"
    return " ".join(note.split())[:120]


class McAuthError(McApiError):
    """Anmeldung ungültig oder abgelaufen."""


class TokenAuth:
    """Hält Access- und Refresh-Token und erneuert sie bei Bedarf.

    Achtung: Der Refresh-Token wird bei jeder Erneuerung ausgetauscht; der alte
    ist danach ungültig. on_refresh muss den neuen dauerhaft speichern.
    """

    def __init__(self, session: aiohttp.ClientSession, refresh_token: str,
                 on_refresh: Callable[[str], Awaitable[None] | None] | None = None,
                 access_token: str | None = None, expires_at: float = 0):
        self._session = session
        self.refresh_token = refresh_token
        self.access_token = access_token
        self.expires_at = expires_at
        self._on_refresh = on_refresh
        self._lock = asyncio.Lock()

    async def token(self) -> str:
        async with self._lock:
            if not self.access_token or time.time() > self.expires_at - 300:
                await self._refresh()
            assert self.access_token is not None  # _refresh sets it or raises
            return self.access_token

    async def _refresh(self) -> None:
        data = {"refresh_token": self.refresh_token, "client_id": CLIENT_ID, "grant_type": "refresh_token"}
        async with self._session.post(f"{API_BASE}/sso/token", data=data,
                                      headers={"user-agent": USER_AGENT}) as resp:
            body = await resp.json(content_type=None)
            if resp.status != 200 or "access_token" not in body:
                raise McAuthError(resp.status, body.get("error"), "Token-Erneuerung fehlgeschlagen")
        self.access_token = body["access_token"]
        self.expires_at = time.time() + int(body.get("expires_in", 3600))
        self.refresh_token = body.get("refresh_token", self.refresh_token)
        if self._on_refresh:
            res = self._on_refresh(self.refresh_token)
            if asyncio.iscoroutine(res):
                await res


class JwtAuth:
    """Hält den Tecpal-JWT (aus dem Lidl-Login) und frischt ihn bei Bedarf auf.

    Der JWT gilt nur ~1 h. Er wird über POST /api/v1/token/refresh erneuert
    (klappt laut Mitschnitt auch nach Ablauf). on_refresh speichert den neuen
    JWT dauerhaft im Config-Entry.
    """

    def __init__(self, session: aiohttp.ClientSession, jwt: str, companion_app_id: str,
                 on_refresh: Callable[[str], Awaitable[None] | None] | None = None,
                 user_id: Any = None):
        self._session = session
        self.jwt = jwt
        self.access_token = jwt  # McClient setzt das bei 401 auf None → erzwingt Refresh
        self.companion_app_id = companion_app_id
        self.user_id = user_id
        self._on_refresh = on_refresh
        self._lock = asyncio.Lock()

    async def token(self) -> str:
        async with self._lock:
            if not self.access_token:
                await self._refresh()
            assert self.access_token is not None  # _refresh sets it or raises
            return self.access_token

    async def _refresh(self) -> None:
        from .auth import McAuthError as RefreshError, refresh_jwt
        try:
            new = await refresh_jwt(self._session, self.jwt)
        except RefreshError as err:
            # A refused session (400/401/403) asks for reauthentication; an outage stays a temporary error.
            status = getattr(err, "status", None)
            if status in (None, 400, 401, 403):
                raise McAuthError(status or 401, None, "JWT refresh refused") from err
            raise McApiError(status, None, "JWT refresh failed") from err
        self.jwt = new
        self.access_token = new
        if self._on_refresh:
            res = self._on_refresh(new)
            if asyncio.iscoroutine(res):
                await res


class McClient:
    def __init__(self, session: aiohttp.ClientSession, auth: "TokenAuth | JwtAuth", language: str = "de-DE"):
        self._session = session
        self._auth = auth
        self.language = language
        self._last_call = 0.0
        # Favourite recipes cache: (monotonic time, rows), and the last failure (time, error).
        self._favorites: tuple[float, list[dict[str, Any]]] | None = None
        self._favorites_failed: tuple[float, Exception] | None = None
        # Server RSA key for the encrypted companion routes; fetched once per client.
        self._public_key: str | None = None

    async def _request(self, method: str, path: str, *, params: dict[str, Any] | None = None,
                       json: Any = None, retry_auth: bool = True,
                       command_token: str | None = None, extra_headers: dict[str, str] | None = None) -> Any:
        wait = MIN_INTERVAL_S - (time.monotonic() - self._last_call)
        if wait > 0:
            await asyncio.sleep(wait)
        self._last_call = time.monotonic()
        headers = {
            "authorization": f"Bearer {await self._auth.token()}",
            "accept-language": self.language,
            "x-request-id": str(uuid.uuid4()),
            "content-type": "application/json",
            "user-agent": USER_AGENT,
            **(extra_headers or {}),
        }
        device_command = path == _DEVICE_COMMAND_PATH
        if command_token is not None:
            if not device_command:
                raise ValueError("A device token is only valid for a Smart request")
            headers["X-Command-Token"] = command_token
        request_options: dict[str, Any] = (
            {"allow_redirects": False, "timeout": aiohttp.ClientTimeout(total=12)} if device_command else {})
        async with self._session.request(method, f"{API_BASE}/{path.lstrip('/')}", params=params,
                                         json=json, headers=headers, **request_options) as resp:
            if device_command:
                # A lost response can follow a delivered prompt. Never resend here,
                # follow redirects or propagate bodies containing pairing credentials.
                if resp.status >= 500 or resp.status == 408:
                    raise ValueError("Smart request delivery is unknown")
                try:
                    body = await resp.json(content_type=None)
                except (ValueError, UnicodeError):
                    body = None
                code = body.get("code") if isinstance(body, dict) else None
                sent = json if isinstance(json, dict) else {}
                note = rejection_note(body, command_token, sent.get("DeviceId"), sent.get("CompanionAppId"))
                if not 200 <= resp.status < 300:
                    raise McApiError(resp.status, code if type(code) is int else None, note)
                if type(code) is not int:
                    raise ValueError("Unrecognized Smart response")
                if code != 0:
                    raise McApiError(resp.status, code, note)
                return body.get("data")
            body = await resp.json(content_type=None)
        if resp.status == 401 and retry_auth:
            self._auth.access_token = None
            return await self._request(method, path, params=params, json=json, retry_auth=False,
                                       extra_headers=extra_headers)
        if resp.status >= 400 or (isinstance(body, dict) and body.get("code") not in (0, None)):
            err = McAuthError if resp.status in (401, 403) else McApiError
            raise err(resp.status, body.get("code") if isinstance(body, dict) else None,
                      body.get("message", "") if isinstance(body, dict) else str(body),
                      body.get("data") if isinstance(body, dict) else None)
        return body.get("data") if isinstance(body, dict) and "data" in body else body

    # --- Gerät --------------------------------------------------------------
    async def get_devices(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "api/v1/users/devices")
        devices: list[dict[str, Any]] = data.get("devices", [])
        return devices

    async def pair_smart(self, code: dict[str, str]) -> str:
        """Submit a fresh, physically scanned challenge for this account's Smart."""
        device_id = code["deviceID"]
        if not any(d.get("id") == device_id and d.get("modelName") == "MC3.0"
                   for d in await self.get_devices()):
            raise ValueError("The scanned Smart does not belong to this account")
        reply = await self._request("POST", _DEVICE_COMMAND_PATH,
                                    json=pairing_request(code, self._companion_id()))
        if not isinstance(reply, dict) or reply.get("DeviceId") != device_id:
            raise ValueError("Pairing response did not identify the scanned Smart")
        token = reply.get("IotCommandToken")
        if not isinstance(token, str) or not token or not token.isascii() or not token.isprintable():
            raise ValueError("Pairing response did not contain a usable device credential")
        return token

    async def connect_smart(self, device_id: str, token: str) -> None:
        """Request the paired Smart's active companion connection once."""
        await self._request("POST", _DEVICE_COMMAND_PATH, command_token=token,
                            json=connect_request(device_id, self._companion_id()))

    async def open_recipe(self, device_id: str, token: str, recipe_id: int, title: str) -> None:
        """Request one recipe confirmation on the Smart."""
        await self._request("POST", _DEVICE_COMMAND_PATH, command_token=token,
                            json=open_recipe_request(device_id, self._companion_id(),
                                                     recipe_id, title, self.language))

    # --- Eigene Rezepte -----------------------------------------------------
    async def list_own_recipes(self, page: int = 1, size: int = 50, query: str = "") -> dict[str, Any]:
        params = {"size": size, "page": page, "sortBy[0][field]": "lastUpdated",
                  "sortBy[0][direction]": "DESC", "q": query}
        own: dict[str, Any] = await self._request("GET", "api/v3/auth/user/recipes", params=params)
        return own

    def _companion_id(self) -> str:
        """The app identity of the signed-in account (only the app sign-in has one)."""
        if not isinstance(self._auth, JwtAuth):
            raise ValueError("This request needs the app sign-in")
        return self._auth.companion_app_id

    def localized(self, language: str) -> McClient:
        """A separate reader using the same account without changing its active locale."""
        return McClient(self._session, self._auth, language=language)

    async def search_catalog(self, query: str, page: int) -> dict[str, Any]:
        found: dict[str, Any] = await self._request("GET", f"api/v1/recipes/search/page/{page}/size/30", params={"q": query})
        return found

    async def favorite_recipes(self) -> list[dict[str, Any]]:
        """Recipes in the favourites list (list 0), cached for two minutes.

        The website's and the old app's plain routes refused this client (HTTP 422/500/400,
        30 November 2026). The companion app's encrypted list route works (10 December 2026).
        After a failure the next attempt waits ten minutes, so a search is not slowed by it.
        """
        cached = self._favorites
        if cached and time.monotonic() - cached[0] < 120:
            rows: list[dict[str, Any]] = cached[1]
            return rows
        failed = self._favorites_failed
        if failed and time.monotonic() - failed[0] < 600:
            raise failed[1]
        try:
            data = await self.list_recipes_in_list(DEFAULT_LIST_ID, page=1, page_size=600)
            rows = [r.get("recipe", r) for r in data["bookmarks"]]
        except (McApiError, ValueError) as err:
            reason = f"HTTP {err.status}, code {err.code}, {err.message}" if isinstance(err, McApiError) else str(err)
            _LOGGER.warning("Favourites are unavailable: %s", reason)
            self._favorites_failed = (time.monotonic(), err)
            raise
        self._favorites = (time.monotonic(), rows)
        return rows

    async def get_recipe(self, recipe_id: int, web: bool = False) -> dict[str, Any]:
        """Ein Rezept aus dem Katalog samt Schritten.

        Muss **api/v2** sein: ``api/v1/recipes/{id}`` liefert ``servingSizes``
        nur mit ``amount`` und ``id``, also ohne Schritte. Die Sprache steuert
        der ``accept-language``-Kopf, den ``_request`` setzt.

        With ``web`` the request says it comes from the website; only then does the
        cloud fill in the names of the ingredients.
        """
        extra: dict[str, Any] = {"extra_headers": {"device-type": "web"}} if web else {}
        recipe: dict[str, Any] = (await self._request("GET", f"api/v2/recipes/{recipe_id}", **extra))["recipe"]
        return recipe

    async def get_own_recipe(self, recipe_id: int) -> dict[str, Any]:
        recipe: dict[str, Any] = (await self._request("GET", f"api/v3/auth/user/recipes/{recipe_id}"))["recipe"]
        return recipe

    async def get_recipe_for_display(self, recipe_id: int) -> dict[str, Any]:
        """Resolve a catalogue recipe or a privately published recipe owned by this account."""
        try:
            return await self.get_recipe(recipe_id)
        except McApiError as err:
            # The catalogue returns this exact response for a privately published recipe.
            if (err.status, err.code) != (409, 40002):
                raise

        recipe = await self.get_own_recipe(recipe_id)
        if recipe.get("status") != STATUS_PRIVATE:
            raise ValueError("The personal recipe must be saved privately to open on the Smart")
        return recipe

    async def upload_cover(self, image: bytes, role: str) -> int:
        ticket = await self._request("POST", "api/v1/media/image/upload-url",
                                     json={"fileName": f"{uuid.uuid4().hex}_{role}.jpg", "mimeType": "image/jpeg"})
        url = ticket["url"]
        if not isinstance(url, str) or not url.startswith("https://") or not ticket.get("mediaId"):
            raise ValueError("Invalid image upload ticket")
        headers = {**(ticket.get("extraHeaders") or {}), "Content-Type": "image/jpeg"}
        async with self._session.put(url, data=image, headers=headers, allow_redirects=False,
                                     timeout=aiohttp.ClientTimeout(total=25)) as response:
            if not 200 <= response.status < 300:
                raise ValueError("Cover upload failed")
        return int(ticket["mediaId"])

    async def create_recipe(self, payload: dict[str, Any]) -> dict[str, Any]:
        created: dict[str, Any] = (await self._request("POST", "api/v3/auth/user/recipes/", json=payload))["recipe"]
        return created

    async def update_recipe(self, recipe_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        updated: dict[str, Any] = (await self._request("PUT", f"api/v3/auth/user/recipes/{recipe_id}", json=payload))["recipe"]
        return updated

    async def trash_recipe(self, recipe_id: int) -> None:
        """Move an own recipe to the trash, as the website's delete button does."""
        await self._request("PATCH", f"api/v3/auth/user/recipes/{int(recipe_id)}", json={"status": "trash"})

    # --- Konto --------------------------------------------------------------
    # Writing the shopping list uses the companion app's plain routes (Android app 1.4.3,
    # ShoppingListApi: postTickItem, postTickCustomItem, deleteCustomItem,
    # deleteFromShoppingList, deleteAllShoppingList). Tick bodies are {"isTicked": bool}.
    async def tick_shopping_row(self, recipe_item_id: int, row_id: int, ticked: bool) -> None:
        await self._request("PATCH", f"api/v1/users/shoppingList/recipes/{int(recipe_item_id)}/ingredients/{int(row_id)}",
                            json={"isTicked": bool(ticked)})

    async def add_custom_item(self, name: str, amount: str = "") -> None:
        """Put a free item (not from a recipe) on the shopping list."""
        await self._request("POST", "api/v1/users/shoppingList/customItems",
                            json={"name": name, "amount": amount})

    async def tick_custom_item(self, item_id: int, ticked: bool) -> None:
        await self._request("PATCH", f"api/v1/users/shoppingList/customItems/{int(item_id)}", json={"isTicked": bool(ticked)})

    async def delete_custom_item(self, item_id: int) -> None:
        await self._request("DELETE", f"api/v1/users/shoppingList/customItems/{int(item_id)}")

    async def remove_shopping_recipe(self, recipe_item_id: int) -> None:
        await self._request("DELETE", f"api/v1/users/shoppingList/recipes/{int(recipe_item_id)}")

    async def add_shopping_recipe(self, recipe_id: int, serving_size_id: str) -> None:
        """Put one recipe on the shopping list.

        ``v1`` takes one recipe per request, with the serving size id as text. (The
        website posts an array to ``v2``, which this host does not route.)
        """
        await self._request("POST", "api/v1/users/shoppingList/recipes",
                            json={"recipeId": recipe_id, "servingSizeId": serving_size_id})

    async def clear_shopping_list(self) -> None:
        await self._request("DELETE", "api/v1/users/shoppingList")

    async def get_shopping_list(self) -> dict[str, Any]:
        data = await self._request("GET", "api/v1/users/shoppingList")
        keys = ("shoppingListRecipes", "shoppingListCustomItems")
        if (not isinstance(data, dict) or not any(key in data for key in keys)
                or any(not isinstance(data.get(key, []), list) for key in keys)):
            raise McApiError(200, message="Unexpected shopping list response")
        return data

    async def get_weekly_planner(self, start_ts: int, end_ts: int) -> dict[str, Any]:
        data = await self._request("GET", f"api/v1/users/weeklyPlanner/detail/{start_ts}/{end_ts}")
        if not isinstance(data, dict) or not isinstance(data.get("weeklyPlanner"), list):
            raise McApiError(200, message="Unexpected weekly planner response")
        return data

    async def plan_recipe(self, recipe_id: int, day: date) -> None:
        """Put a recipe on a day of the weekly planner (the website's own call)."""
        await self._request("POST", "api/v1/users/weeklyPlanner",
                            json={"recipeId": recipe_id, "plannedTime": f"{day.isoformat()} 00:00:00"})

    async def change_planned(self, entries: list[dict[str, Any]]) -> None:
        """Move (``plannedTime`` and ``status`` True) or remove (``status`` False) planner entries by entry id."""
        await self._request("PATCH", "api/v1/users/weeklyPlanner", json=entries)

    # --- Custom recipe lists & favourites ----------------------------------
    async def _request_encrypted(self, method: str, path: str, *, params: dict[str, Any] | None = None,
                                 body: Any = None) -> Any:
        """Call one of the companion app's ``api/encrypt/...`` routes.

        Same scheme as the app (CompanionAppEncrypt*Converter, APK 2026-12): a fresh AES key,
        wrapped with the server's RSA key in ``x-app-aes``; a body is sent as
        ``{"payload", "iv"}`` (AES-CBC of its JSON) and an answer with code 0 carries its
        JSON the same way.
        """
        from .auth import KEY_ID, server_public_key
        if self._public_key is None:
            self._public_key = await server_public_key(self._session)
        plaintext = jsonlib.dumps(body, separators=(",", ":")).encode() if body is not None else b""
        payload_b64, iv_b64, x_app_aes, key = encrypt_login_payload(plaintext, self._public_key)
        headers = {"x-app-aes": x_app_aes, "x-key-id": KEY_ID, "x-encrypt-method": "AES"}
        wrapper = {"payload": payload_b64, "iv": iv_b64} if body is not None else None
        data = await self._request(method, path, params=params, json=wrapper, extra_headers=headers)
        if isinstance(data, dict) and isinstance(data.get("payload"), str) and isinstance(data.get("iv"), str):
            clear = jsonlib.loads(decrypt_login_response(data["payload"], data["iv"], key))
            if isinstance(clear, dict) and clear.get("code") not in (0, None):
                raise McApiError(200, clear.get("code"), str(clear.get("message", "")), clear.get("data"))
            return clear.get("data", clear) if isinstance(clear, dict) else clear
        return data

    async def _request_bookmarks(self, method: str, path: str, *,
                                 params: dict[str, Any] | None = None, json: Any = None) -> Any:
        try:
            return await self._request(method, path, params=params, json=json,
                                       extra_headers=WEB_APP_HEADERS)
        except McApiError as err:
            _LOGGER.warning(
                "Bookmark %s %s (web) failed: HTTP %s code=%s message=%r data=%r",
                method, path, err.status, err.code, err.message, err.data,
            )
            if err.status == 400 and err.code == 90002:
                try:
                    return await self._request(method, path, params=params, json=json,
                                               extra_headers=COMPANION_APP_HEADERS)
                except McApiError as err2:
                    _LOGGER.warning(
                        "Bookmark %s %s (android) failed: HTTP %s code=%s message=%r data=%r",
                        method, path, err2.status, err2.code, err2.message, err2.data,
                    )
                    raise
            raise

    @staticmethod
    def _extract_custom_lists(data: Any) -> list[dict[str, Any]]:
        if isinstance(data, dict):
            lists = data.get("customFavoritesLists")
            if isinstance(lists, list):
                return lists
        return []

    async def _require_custom_list(self, list_id: int) -> dict[str, Any]:
        lists = await self.list_custom_lists()
        by_id = {item.get("id"): item for item in lists}
        if list_id not in by_id:
            raise ValueError(f"No recipe list with id {list_id}")
        return by_id[list_id]

    async def list_custom_lists(self) -> list[dict[str, Any]]:
        data = await self._request_bookmarks("GET", "api/v1/bookmarks/customList")
        return self._extract_custom_lists(data)

    async def create_custom_list(self, name: str) -> dict[str, Any]:
        clean = (name or "").strip()
        if not clean or len(clean) > MAX_LIST_NAME_LENGTH:
            raise ValueError(f"List name must be 1-{MAX_LIST_NAME_LENGTH} characters")
        existing = await self.list_custom_lists()
        custom = [item for item in existing if item.get("id") != DEFAULT_LIST_ID]
        if len(custom) >= MAX_CUSTOM_LISTS:
            raise ValueError(f"Maximum of {MAX_CUSTOM_LISTS} custom lists reached")
        seq_no = max((item.get("seqNo") or 0 for item in existing), default=0) + 1
        data = await self._request_bookmarks("POST", "api/v1/bookmarks/customList",
                                             json=[{"name": clean, "seqNo": seq_no}])
        refreshed = self._extract_custom_lists(data)
        before_ids = {item.get("id") for item in existing}
        added = [item for item in refreshed if item.get("id") not in before_ids]
        created = max(added, key=lambda item: item.get("id") or 0) if added else None
        return {"created_list": created, "lists": refreshed}

    async def rename_custom_list(self, list_id: int, name: str) -> list[dict[str, Any]]:
        if list_id == DEFAULT_LIST_ID:
            raise ValueError("The default favourites list cannot be renamed")
        clean = (name or "").strip()
        if not clean or len(clean) > MAX_LIST_NAME_LENGTH:
            raise ValueError(f"List name must be 1-{MAX_LIST_NAME_LENGTH} characters")
        await self._require_custom_list(list_id)
        # App: updateCustomBookmarkGroupName, PUT api/encrypt/v1/bookmarks/customList, a list of
        # BookmarkCustomListModel$UpdateCustomBookmarkName {listId, name}.
        await self._request_encrypted("PUT", "api/encrypt/v1/bookmarks/customList",
                                      body=[{"listId": int(list_id), "name": clean}])
        return await self.list_custom_lists()

    async def delete_custom_list(self, list_id: int) -> list[dict[str, Any]]:
        if list_id == DEFAULT_LIST_ID:
            raise ValueError("The default favourites list cannot be deleted")
        await self._require_custom_list(list_id)
        data = await self._request_bookmarks("DELETE", "api/v1/bookmarks/customList",
                                             json=[{"listId": int(list_id)}])
        return self._extract_custom_lists(data)

    async def list_recipes_in_list(self, list_id: int = DEFAULT_LIST_ID, page: int = 1,
                                   page_size: int = 12, sort_field: str = "date",
                                   sort_direction: str = "DESC") -> dict[str, Any]:
        params = {"sortBy[0][field]": sort_field, "sortBy[0][direction]": sort_direction}
        if list_id != DEFAULT_LIST_ID:
            await self._require_custom_list(list_id)
            # App: getCustomBookmarkRecipeDetails.
            return await self._bookmark_page({"filters[listId]": int(list_id), **params}, page, page_size)
        # Without a list filter the route answers with every saved recipe of every list
        # (getAllCustomBookmarkRecipeDetails). Keep the favourites and page them here.
        rows: list[Any] = []
        for number in range(1, 21):
            data = await self._bookmark_page(params, number, 30)
            batch = data.get("bookmarks", data.get("recipes"))
            if not isinstance(batch, list):
                raise ValueError("Unknown bookmarks format")
            rows.extend(batch)
            if not batch or number >= (data.get("totalPage") or 1):
                break
        favourites = [row for row in rows if isinstance(row, dict) and (
            not row.get("listInfo")
            or any(info.get("listId") == DEFAULT_LIST_ID for info in row["listInfo"] if isinstance(info, dict)))]
        size = int(page_size)
        return {"bookmarks": favourites[(int(page) - 1) * size:int(page) * size], "total": len(favourites),
                "totalPage": max(1, -(-len(favourites) // size)), "currentPage": int(page)}

    async def _bookmark_page(self, params: dict[str, Any], page: int, page_size: int) -> dict[str, Any]:
        path = f"api/encrypt/v3/bookmarks/recipe/details/page/{int(page)}/size/{int(page_size)}"
        data = await self._request_encrypted("GET", path, params=params)
        return data if isinstance(data, dict) else {"items": data}

    async def bookmark_memberships(self) -> dict[int, list[int]]:
        """Which lists each saved recipe is in: {translationId: [listId, ...]}.

        App: getCustomBookmarks, GET api/encrypt/v3/bookmarks/recipe. A recipe saved without a
        custom list is in the favourites (list 0).
        """
        data = await self._request_encrypted("GET", "api/encrypt/v3/bookmarks/recipe")
        rows = data.get("bookmarks", data.get("recipes")) if isinstance(data, dict) else data
        result: dict[int, list[int]] = {}
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or row.get("translationId") is None:
                continue
            ids = [info.get("listId") for info in row.get("listInfo") or []
                   if isinstance(info, dict) and info.get("listId") is not None]
            result[int(row["translationId"])] = [int(i) for i in ids if i is not None] or [DEFAULT_LIST_ID]
        return result

    async def add_recipes_to_list(self, translation_ids: list[int],
                                  list_id: int = DEFAULT_LIST_ID) -> dict[str, Any]:
        ids = [int(item) for item in translation_ids]
        if not ids:
            raise ValueError("At least one translationId is required")
        self._favorites = None
        if list_id != DEFAULT_LIST_ID:
            await self._require_custom_list(list_id)
            # App: updateCustomBookmark, PUT api/encrypt/v3/bookmarks/recipe,
            # {"bookmarkItem": [CustomBookmarkUpdateItem {translationId, listId, isActive}]}.
            data = await self._request_encrypted("PUT", "api/encrypt/v3/bookmarks/recipe", body={
                "bookmarkItem": [{"translationId": tid, "listId": int(list_id), "isActive": True}
                                 for tid in ids]})
        else:
            # App: addDefaultBookmark, POST api/v2/bookmarks/ (encrypted), BookmarkModel$Request.
            data = None
            for tid in ids:
                data = await self._request_encrypted("POST", "api/v2/bookmarks/",
                                                     body={"translationId": tid})
        self._favorites = None
        return data if isinstance(data, dict) else {}

    async def remove_recipes_from_list(self, translation_ids: list[int],
                                       list_id: int = DEFAULT_LIST_ID) -> dict[str, Any]:
        ids = [int(item) for item in translation_ids]
        if not ids:
            raise ValueError("At least one translationId is required")
        self._favorites = None
        if list_id == DEFAULT_LIST_ID:
            # App: deleteCustomBookmark, PUT api/encrypt/v3/bookmarks/recipe with
            # CustomBookmarkDeleteItem {translationId, listId, isActive, forceDelete}: out of all lists.
            body = {"bookmarkItem": [{"translationId": tid, "listId": 0, "isActive": False,
                                      "forceDelete": True} for tid in ids]}
        else:
            await self._require_custom_list(list_id)
            body = {"bookmarkItem": [{"translationId": tid, "listId": int(list_id), "isActive": False}
                                     for tid in ids]}
        keep: dict[int, list[int]] = {}
        if list_id == DEFAULT_LIST_ID:
            # forceDelete takes the recipe out of every list, not only the favourites
            # (seen live on 2026-12-10). Note its own lists first and put it back afterwards.
            memberships = await self.bookmark_memberships()
            keep = {tid: [i for i in memberships.get(tid, []) if i != DEFAULT_LIST_ID] for tid in ids}
        data = await self._request_encrypted("PUT", "api/encrypt/v3/bookmarks/recipe", body=body)
        restore = [{"translationId": tid, "listId": int(other), "isActive": True}
                   for tid, others in keep.items() for other in others]
        if restore:
            await self._request_encrypted("PUT", "api/encrypt/v3/bookmarks/recipe",
                                          body={"bookmarkItem": restore})
        self._favorites = None
        return data if isinstance(data, dict) else {}
