#!/usr/bin/env python3
"""A strict stand-in for the Lidl/Tecpal cloud, for end-to-end tests without an account.

It keeps recipes, lists, shopping list and planner in memory, and it knows only the routes that
were verified live or read from the companion app (AGENTS.md, docs/WEB-API-BOOKMARKS.md). An
unknown route, method, header, query parameter or body field is answered with an error *and*
written to ``violations``, so a test can require that there were none. It cannot notice when the
vendor changes the real service.
"""
from __future__ import annotations

import asyncio
import base64
from datetime import UTC, datetime, timedelta
from html import escape
import ipaddress
import json
import os
from pathlib import Path
import re
import ssl
import threading
from typing import Any
import uuid

from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes, padding, serialization
from cryptography.hazmat.primitives.asymmetric import padding as rsa_padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.x509.oid import NameOID

HOST = "127.0.0.1"
CODE = "fixture-sign-in-code-0001"
CLIENT_ID = "monsieurcuisineappcompanionclient"
REDIRECT_URI = "lidl-com.monsieur-cuisine.Companion://login/prod"
KEY_ID = "351756051523999"
DAY = r"\d{4}-\d{2}-\d{2} 00:00:00"
MAX_WINDOW_S = 31 * 86400
UPLOAD_HEADER = "x-fixture-upload"

PAIRING_KEY, PAIRING_IV = bytes(range(32)), bytes(range(16))
RECIPE_FIELDS = {"status", "source", "languageLocale", "deviceTypeIds", "title", "description", "complexityId",
                 "allowSocialSharing", "categoryIds", "nutrients", "servingSizes"}
SERVING_FIELDS = {"id", "isDefault", "amount", "unit", "instruction", "preparationTime", "readyInTime",
                  "ingredientGroups", "steps"}
INGREDIENT_FIELDS = {"id", "name", "amount", "unit", "systemIngredientId", "order", "ingredientGroupId", "iconUrl"}
IMAGE_FIELDS = {"landscapeMediaId", "portraitMediaId", "portraitIsAiGenerated", "landscapeIsAiGenerated"}
MODE_FIELDS = {"scale": {"order", "weight"}, "roasting": {"order", "temperature", "time"},
               "customized": {"order", "temperature", "speed", "time", "clockwise"}}


class Refusal(Exception):
    """An answer with an error code, as the service gives it."""

    def __init__(self, status: int, code: int, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class Broken(Refusal):
    """A request the service was never seen to accept: always a violation."""

    def __init__(self, message: str, status: int = 400, code: int = 10000) -> None:
        super().__init__(status, code, message)


def check(condition: Any, message: str) -> None:
    if not condition:
        raise Broken(message)


def fields(value: Any, required: set[str], optional: set[str] = frozenset()) -> dict[str, Any]:
    check(isinstance(value, dict), "object expected")
    missing, unknown = required - set(value), set(value) - required - optional
    check(not missing and not unknown, f"missing {sorted(missing)}, unknown {sorted(unknown)}")
    return value


def whole(value: Any, name: str) -> int:
    check(type(value) is int, f"{name} must be a whole number")
    return value


def self_signed(directory: Path) -> tuple[Path, ssl.SSLContext]:
    """A certificate for the loopback address; Home Assistant trusts it through REQUESTS_CA_BUNDLE."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Lidl cloud fixture")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(HOST))]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.KeyUsage(
            digital_signature=True, key_cert_sign=True, crl_sign=True, content_commitment=False,
            key_encipherment=True, data_encipherment=False, key_agreement=False, encipher_only=False,
            decipher_only=False), critical=True)
        .sign(key, hashes.SHA256()))
    bundle, private = directory / "fixture-ca.pem", directory / "fixture-key.pem"
    bundle.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    private.chmod(0o600)
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(bundle, private)
    return bundle, context


class LidlCloud:
    """One account: a Smart, one own recipe, one official recipe and an empty household."""

    def __init__(self, language: str = "de-DE") -> None:
        self.language = language
        self.base = ""
        self.violations: list[str] = []
        self.routes: dict[str, int] = {}
        self._rsa = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._next = 1000
        self._tokens: dict[str, str] | None = None
        self.user_id = 77
        self.pairing_record = uuid.uuid4().hex
        self.paired: list[str] = []
        self.jwt: str | None = None
        self._old_jwts: set[str] = set()
        self.companion_id: str | None = None
        self.images: dict[int, bytes | None] = {}
        self.withdrawn = False
        self.devices = [{"id": "fixture-smart", "modelName": "MC3.0", "iotConnectionStatus": "DISCONNECT"}]
        self.own: dict[int, dict[str, Any]] = {}
        self.lists: dict[int, dict[str, Any]] = {0: {"name": "default", "seqNo": 0}}
        self.bookmarks: dict[int, set[int]] = {}
        self.shopping_recipes: list[dict[str, Any]] = []
        self.shopping_items: list[dict[str, Any]] = []
        self.planner: dict[int, dict[str, Any]] = {}
        self.catalogue = {500: {
            "id": 500, "translationId": 9500, "name": "Fixture Kürbissuppe", "source": "official", "status": "publish",
            "url": "https://www.monsieur-cuisine.com/de/recipe/fixture", "duration": 35, "defaultServingSizeId": 51,
            "servingSizes": [{
                "id": 51, "amount": 4, "servingUnit": "Portionen", "preparationTime": 10, "readyInTime": 35,
                "ingredientGroups": [{"id": 1, "name": "Zutaten"}],
                "ingredients": [
                    {"id": 1, "amount": "800", "unit": "g", "name": "Kürbis", "systemIngredientId": 11,
                     "ingredientCategory": {"name": "Gemüse", "order": 1}},
                    {"id": 2, "amount": "200", "unit": "ml", "name": "Sahne", "systemIngredientId": 12,
                     "ingredientCategory": {"name": "Milchprodukte", "order": 2}}],
                "steps": [{"id": 1, "step": 1, "order": 0, "name": "Kürbis zugeben", "description": "Kürbis zugeben."}],
            }]}}
        self._store_own(42, 9042, self._seed_recipe())
        table = [
            ("POST", r"/sso/token", self._sign_in, None),
            ("GET", r"/api/v1/authkey/server/request-public-key", self._public_key, None),
            ("POST", r"/api/v2/users/login", self._login, None),
            ("POST", r"/api/v1/token/refresh", self._refresh, None),
            ("GET", r"/api/v1/users/devices", self._devices, "plain"),
            ("POST", r"/iot/v1/sendCommand", self._command, "plain"),
            ("GET", r"/api/v3/auth/user/recipes", self._own_page, "plain"),
            ("POST", r"/api/v3/auth/user/recipes/", self._own_create, "plain"),
            ("GET", r"/api/v3/auth/user/recipes/(\d+)", self._own_read, "plain"),
            ("PUT", r"/api/v3/auth/user/recipes/(\d+)", self._own_write, "plain"),
            ("PATCH", r"/api/v3/auth/user/recipes/(\d+)", self._own_trash, "plain"),
            ("GET", r"/api/v1/recipes/search/page/(\d+)/size/30", self._catalogue_search, "plain"),
            ("GET", r"/api/v2/recipes/(\d+)", self._catalogue_read, "plain"),
            ("POST", r"/api/v1/media/image/upload-url", self._upload_ticket, "plain"),
            ("PUT", r"/media/(\d+)\.jpg", self._upload, None),
            ("GET", r"/media/(\d+)\.jpg", self._image, None),
            ("GET", r"/api/v1/users/shoppingList", self._shopping, "plain"),
            ("DELETE", r"/api/v1/users/shoppingList", self._shopping_clear, "plain"),
            ("POST", r"/api/v1/users/shoppingList/recipes", self._shopping_add, "plain"),
            ("DELETE", r"/api/v1/users/shoppingList/recipes/(\d+)", self._shopping_remove, "plain"),
            ("PATCH", r"/api/v1/users/shoppingList/recipes/(\d+)/ingredients/(\d+)", self._shopping_tick, "plain"),
            ("POST", r"/api/v1/users/shoppingList/customItems", self._item_add, "plain"),
            ("PATCH", r"/api/v1/users/shoppingList/customItems/(\d+)", self._item_tick, "plain"),
            ("DELETE", r"/api/v1/users/shoppingList/customItems/(\d+)", self._item_delete, "plain"),
            ("GET", r"/api/v1/users/weeklyPlanner/detail/(\d+)/(\d+)", self._planner_page, "plain"),
            ("POST", r"/api/v1/users/weeklyPlanner", self._planner_add, "plain"),
            ("PATCH", r"/api/v1/users/weeklyPlanner", self._planner_change, "plain"),
            ("GET", r"/api/v1/bookmarks/customList", self._lists, "device"),
            ("POST", r"/api/v1/bookmarks/customList", self._list_create, "device"),
            ("DELETE", r"/api/v1/bookmarks/customList", self._list_delete, "device"),
            ("PUT", r"/api/encrypt/v1/bookmarks/customList", self._list_rename, "encrypted"),
            ("GET", r"/api/encrypt/v3/bookmarks/recipe", self._memberships, "encrypted"),
            ("PUT", r"/api/encrypt/v3/bookmarks/recipe", self._bookmark_change, "encrypted"),
            ("GET", r"/api/encrypt/v3/bookmarks/recipe/details/page/(\d+)/size/(\d+)", self._bookmark_page, "encrypted"),
            ("POST", r"/api/v2/bookmarks/", self._favourite_add, "encrypted"),
        ]
        self._table = [(method, re.compile(path), path, handler, kind) for method, path, handler, kind in table]

    # --- Transport ----------------------------------------------------------
    async def handle(self, request: web.Request) -> web.StreamResponse:
        key: bytes | None = None
        try:
            method, path = request.method, request.path
            for known, pattern, name, handler, kind in self._table:
                if known == method and (match := pattern.fullmatch(path)):
                    break
            else:
                raise Broken("no Route matched with those values", 404, 0)
            self.routes[f"{method} {name}"] = self.routes.get(f"{method} {name}", 0) + 1
            raw = await request.read()
            if kind is None:
                return await handler(request, raw, *match.groups())
            self._session_headers(request)
            if kind == "device" and request.headers.get("Device-Type") not in ("web", "android"):
                raise Broken("Invalid request header", 400, 90002)
            if kind == "encrypted":
                key = self._unwrap(request)
                body = self._decrypt(json.loads(raw), key) if raw else None
            else:
                body = json.loads(raw) if raw else None
            query = dict(request.query)
            check(len(query) == len(request.query), "repeated query parameter")
            data = handler(request, query, body, *(int(group) for group in match.groups()))
            check(not query, f"unknown query parameters {sorted(query)}")
            if kind in ("plain", "device") and method == "GET":
                check(body is None, "a GET request carries no body")
        except Refusal as err:
            if isinstance(err, Broken):
                self.violations.append(f"{request.method} {request.path}: {err.message}")
            return web.json_response({"code": err.code, "message": err.message}, status=err.status)
        except Exception as err:  # noqa: BLE001  # anything else is a request in an unknown form
            self.violations.append(f"{request.method} {request.path}: {type(err).__name__}: {err}")
            return web.json_response({"code": 10000, "message": "Missing or invalid parameter"}, status=400)
        answer = {"code": 0, "data": data}
        return web.json_response({"code": 0, "data": self._encrypt(answer, key)} if key else answer)

    def _session_headers(self, request: web.Request) -> None:
        if self.jwt is None or request.headers.get("Authorization") != f"Bearer {self.jwt}":
            bearer = (request.headers.get("Authorization") or "").removeprefix("Bearer ")
            if bearer in self._old_jwts:
                raise Refusal(401, 401, "Token expired")
            raise Broken("unknown session", 401, 401)
        check(request.headers.get("Accept-Language") == self.language, "accept-language of the account's region")
        uuid.UUID(request.headers["X-Request-Id"])
        check(request.content_type == "application/json", "content-type")

    def _unwrap(self, request: web.Request) -> bytes:
        check(request.headers.get("x-key-id") == KEY_ID, "x-key-id")
        check(request.headers.get("x-encrypt-method") == "AES", "x-encrypt-method")
        key = self._rsa.decrypt(base64.b64decode(request.headers["x-app-aes"]), rsa_padding.PKCS1v15())
        check(len(key) == 32, "AES-256 key")
        return key

    @staticmethod
    def _decrypt(wrapper: Any, key: bytes) -> Any:
        fields(wrapper, {"payload", "iv"})
        decryptor = Cipher(algorithms.AES(key), modes.CBC(base64.b64decode(wrapper["iv"]))).decryptor()
        padded = decryptor.update(base64.b64decode(wrapper["payload"])) + decryptor.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        return json.loads(unpadder.update(padded) + unpadder.finalize())

    @staticmethod
    def _encrypt(answer: Any, key: bytes) -> dict[str, str]:
        padder, iv = padding.PKCS7(128).padder(), os.urandom(16)
        encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        padded = padder.update(json.dumps(answer).encode()) + padder.finalize()
        return {"payload": base64.b64encode(encryptor.update(padded) + encryptor.finalize()).decode(),
                "iv": base64.b64encode(iv).decode()}

    def _id(self) -> int:
        self._next += 1
        return self._next

    # --- Sign-in ------------------------------------------------------------
    async def _sign_in(self, request: web.Request, raw: bytes) -> web.Response:
        form = dict(await request.post())
        fields(form, {"grant_type", "code", "code_verifier", "redirect_uri", "client_id"})
        check(form["grant_type"] == "authorization_code" and form["redirect_uri"] == REDIRECT_URI
              and form["client_id"] == CLIENT_ID, "sign-in constants")
        check(re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", str(form["code_verifier"])), "PKCE verifier")
        if form["code"] != CODE or self._tokens is not None:
            # The code works once; a second exchange is a bug the config flow guards against.
            raise Broken("invalid_grant")
        self._tokens = {"access_token": uuid.uuid4().hex, "id_token": uuid.uuid4().hex,
                        "refresh_token": uuid.uuid4().hex}
        return web.json_response({**self._tokens, "expires_in": 3600})

    async def _public_key(self, request: web.Request, raw: bytes) -> web.Response:
        der = self._rsa.public_key().public_bytes(serialization.Encoding.DER,
                                                  serialization.PublicFormat.SubjectPublicKeyInfo)
        return web.json_response({"code": 0, "data": {"serverPublicKey": base64.b64encode(der).decode()}})

    async def _login(self, request: web.Request, raw: bytes) -> web.Response:
        key = self._unwrap(request)
        body = fields(self._decrypt(json.loads(raw), key), {"accessToken", "idToken", "clientId", "companionAppId"})
        check(self._tokens and body["accessToken"] == self._tokens["access_token"]
              and body["idToken"] == self._tokens["id_token"] and body["clientId"] == CLIENT_ID, "login tokens")
        uuid.UUID(body["companionAppId"])
        self.companion_id = body["companionAppId"]
        self.jwt = f"fixture-jwt-{uuid.uuid4().hex}"
        clear = {"code": 0, "data": {"accessToken": self.jwt, "user": {"id": self.user_id, "displayName": "Fixture Kitchen"}}}
        return web.json_response({"code": 0, "data": self._encrypt(clear, key)})

    async def _refresh(self, request: web.Request, raw: bytes) -> web.Response:
        body = fields(json.loads(raw), {"jwt"})
        check(request.headers.get("Authorization") == f"Bearer {body['jwt']}", "refresh authorization")
        check(body["jwt"] == self.jwt or body["jwt"] in self._old_jwts, "refresh of an unknown session")
        if self.withdrawn:
            raise Refusal(401, 401, "Session withdrawn")
        self.expire_session()
        self.jwt = f"fixture-jwt-{uuid.uuid4().hex}"
        return web.json_response({"code": 0, "data": {"jwt": self.jwt}})

    def withdraw_session(self) -> None:
        """The service no longer accepts the session, so the person has to sign in again."""
        self.expire_session()
        self.withdrawn = True

    def allow_new_sign_in(self) -> None:
        self._tokens, self.withdrawn = None, False

    def expire_session(self) -> None:
        """The JWT is valid for about an hour; let it run out now."""
        if self.jwt:
            self._old_jwts.add(self.jwt)
        self.jwt = None

    # --- Recipes ------------------------------------------------------------
    def _devices(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        return {"devices": self.devices}

    def pairing_code(self) -> str:
        """The text of the QR code that the Smart shows now."""
        return json.dumps({"deviceID": self.devices[0]["id"], "aesKey": base64.b64encode(PAIRING_KEY).decode(),
                           "iv": base64.b64encode(PAIRING_IV).decode(), "cipherText": self.pairing_record})

    def _command(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        fields(body, {"Command", "DeviceId", "CompanionAppId", "CompanionAppName", "AesCompanionAppId", "AesDeviceId",
                      "PairingRecord"})
        check(body["Command"] == "PAIR", "only pairing is simulated")
        check(body["CompanionAppId"] == self.companion_id, "companion id of the sign-in")

        def clear(value: str) -> str:
            decryptor = Cipher(algorithms.AES(PAIRING_KEY), modes.CBC(PAIRING_IV)).decryptor()
            padded = decryptor.update(base64.b64decode(value)) + decryptor.finalize()
            unpadder = padding.PKCS7(128).unpadder()
            return (unpadder.update(padded) + unpadder.finalize()).decode()

        check(clear(body["AesCompanionAppId"]) == self.companion_id and clear(body["AesDeviceId"]) == body["DeviceId"],
              "encrypted identities")
        if body["PairingRecord"] != self.pairing_record:
            raise Refusal(400, 80002, "Pairing record expired")
        self.paired.append(body["DeviceId"])
        return {"DeviceId": body["DeviceId"], "IotCommandToken": f"fixture-command-{uuid.uuid4().hex}"}

    @staticmethod
    def _seed_recipe() -> dict[str, Any]:
        return {
            "status": "private-publish", "source": "member", "languageLocale": "de-DE", "deviceTypeIds": [1],
            "title": "Fixture Linsen & Reis", "description": "", "complexityId": 142, "allowSocialSharing": False,
            "categoryIds": [], "nutrients": [], "servingSizes": [{
                "id": None, "isDefault": True, "amount": 2, "unit": "Portionen", "instruction": "",
                "preparationTime": 5, "readyInTime": 25,
                "ingredientGroups": [{"id": None, "name": "Zutaten", "isDefault": True, "ingredients": [
                    {"id": None, "name": "Linsen", "amount": "150", "unit": "g", "systemIngredientId": None, "order": 0,
                     "ingredientGroupId": None, "iconUrl": None}]}],
                "steps": [{"id": None, "title": "Kochen", "description": "Alles kochen.", "ingredients": []}]}]}

    def _store_own(self, rid: int, translation: int, payload: dict[str, Any]) -> None:
        """The stored form differs from the written one: own ids, escaped text, resolved images."""
        size = payload["servingSizes"][0]
        groups = []
        for group in size["ingredientGroups"]:
            gid = group["id"] or self._id()
            groups.append({**group, "id": gid, "name": escape(group["name"]), "ingredients": [
                {**row, "id": self._id(), "ingredientGroupId": gid, "name": escape(row["name"])}
                for row in group["ingredients"]]})
        stored = {key: value for key, value in payload.items()
                  if key not in ("complexityId", "categoryIds", "detailsImage", "thumbnail")}
        stored |= {
            "id": rid, "translationId": translation, "title": escape(payload["title"]),
            "description": escape(payload["description"]), "complexity": {"id": payload["complexityId"]},
            "categories": [{"id": value} for value in payload["categoryIds"]], "duration": size["readyInTime"],
            "lastUpdated": datetime.now(UTC).isoformat(),
            "servingSizes": [{**size, "id": size["id"] or self._id(), "ingredientGroups": groups,
                              "steps": [{**step, "id": self._id(), "title": escape(step["title"]),
                                         "description": escape(step["description"])} for step in size["steps"]]}],
        }
        for field in ("detailsImage", "thumbnail"):
            image = payload.get(field)
            media = (image or {}).get("landscapeMediaId")
            stored[field] = {"landscapeMedia": {"id": media, "url": f"{self.base}/media/{media}.jpg"},
                             "landscapeIsAiGenerated": image["landscapeIsAiGenerated"]} if media else None
        self.own[rid] = stored

    def _own(self, rid: int) -> dict[str, Any]:
        recipe = self.own.get(rid)
        if recipe is None or recipe["status"] == "trash":
            raise Refusal(404, 40001, "Recipe not found")
        return recipe

    def _own_page(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        size, page = int(query.pop("size")), int(query.pop("page"))
        check(1 <= size <= 50 and page >= 1, "page bounds")
        check((query.pop("sortBy[0][field]"), query.pop("sortBy[0][direction]")) == ("lastUpdated", "DESC"), "sortBy")
        needle = query.pop("q").casefold()
        rows = sorted((recipe for recipe in self.own.values() if needle in recipe["title"].casefold()),
                      key=lambda recipe: recipe["lastUpdated"], reverse=True)
        # The service counts trashed recipes in its total but leaves them out of the answer.
        shown = [recipe for recipe in rows[(page - 1) * size:page * size] if recipe["status"] != "trash"]
        return {"recipes": shown, "total": len(rows)}

    def _own_read(self, request: web.Request, query: dict[str, str], body: Any, rid: int) -> Any:
        return {"recipe": self._own(rid)}

    def _check_recipe(self, body: Any) -> dict[str, Any]:
        recipe = fields(body, RECIPE_FIELDS, {"detailsImage", "thumbnail"})
        check(recipe["status"] in ("draft", "private-publish") and recipe["source"] == "member", "status and source")
        check(isinstance(recipe["title"], str) and 1 <= len(recipe["title"]) <= 80, "title")
        check(isinstance(recipe["description"], str) and recipe["allowSocialSharing"] is False, "description")
        check(recipe["deviceTypeIds"] and all(type(value) is int for value in recipe["deviceTypeIds"]), "device types")
        whole(recipe["complexityId"], "complexityId")
        check(all(type(value) is int for value in recipe["categoryIds"]), "categoryIds")
        check(isinstance(recipe["servingSizes"], list) and len(recipe["servingSizes"]) == 1, "one serving size")
        size = fields(recipe["servingSizes"][0], SERVING_FIELDS)
        for name in ("amount", "preparationTime", "readyInTime"):
            whole(size[name], name)
        for group in size["ingredientGroups"]:
            fields(group, {"id", "name", "isDefault", "ingredients"})
            for row in group["ingredients"]:
                fields(row, INGREDIENT_FIELDS)
                check(isinstance(row["amount"], str) and isinstance(row["unit"], str) and row["name"], "ingredient")
        for step in size["steps"]:
            fields(step, {"id", "title", "description", "ingredients"}, {"mode"})
            check(step["title"] and step["description"], "both lines of a step")
            if "mode" in step:
                mode = fields(step["mode"], {"type", "modeSetting", "deviceSettings"})
                check(mode["type"] in MODE_FIELDS and len(mode["deviceSettings"]) == 1, "machine setting")
                fields(mode["deviceSettings"][0], MODE_FIELDS[mode["type"]])
        for field in ("detailsImage", "thumbnail"):
            if recipe.get(field) is not None:
                image = fields(recipe[field], IMAGE_FIELDS)
                check(self.images.get(image["landscapeMediaId"]), f"{field} was not uploaded")
        if recipe["status"] == "private-publish":
            check(recipe.get("detailsImage") and recipe.get("thumbnail"), "a private recipe needs its picture")
            check(size["preparationTime"] >= 1 and size["readyInTime"] >= 1 and size["steps"], "a private recipe is complete")
        return recipe

    def _own_create(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        recipe = self._check_recipe(body)
        # A new recipe always starts as a draft.
        check(recipe["status"] == "draft", "a new recipe is a draft")
        rid = self._id()
        self._store_own(rid, self._id(), recipe)
        return {"recipe": {"id": rid, "status": "draft"}}

    def _own_write(self, request: web.Request, query: dict[str, str], body: Any, rid: int) -> Any:
        before = self._own(rid)
        recipe = self._check_recipe(body)
        check(recipe["servingSizes"][0]["id"] == before["servingSizes"][0]["id"], "keep the serving size id")
        self._store_own(rid, before["translationId"], recipe)
        return {"recipe": self.own[rid]}

    def _own_trash(self, request: web.Request, query: dict[str, str], body: Any, rid: int) -> Any:
        check(body == {"status": "trash"}, "only the trash status can be patched")
        self._own(rid)["status"] = "trash"
        return None

    def _catalogue_search(self, request: web.Request, query: dict[str, str], body: Any, page: int) -> Any:
        words = query.pop("q").casefold().split()
        check(words, "search words")
        found = [self._card(recipe) for recipe in self.catalogue.values()
                 if all(word in recipe["name"].casefold() for word in words)]
        return {"recipes": found if page == 1 else [], "totalPage": 1}

    @staticmethod
    def _card(recipe: dict[str, Any]) -> dict[str, Any]:
        card = {key: recipe.get(key) for key in ("id", "translationId", "source", "status", "url", "duration", "thumbnail")}
        return {**card, "name": recipe.get("name") or recipe.get("title")}

    def _catalogue_read(self, request: web.Request, query: dict[str, str], body: Any, rid: int) -> Any:
        if rid in self.own:
            raise Refusal(409, 40002, "Recipe is not published")
        if rid not in self.catalogue:
            raise Refusal(404, 40001, "Recipe not found")
        recipe = json.loads(json.dumps(self.catalogue[rid]))
        if request.headers.get("Device-Type") != "web":
            # Only the website is given the names of the ingredients.
            for row in recipe["servingSizes"][0]["ingredients"]:
                del row["name"]
        return {"recipe": recipe}

    def _upload_ticket(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        fields(body, {"fileName", "mimeType"})
        check(body["mimeType"] == "image/jpeg" and re.fullmatch(r"[0-9a-f]{32}_(details|thumbnail)\.jpg", body["fileName"]),
              "image file")
        media = self._id()
        self.images[media] = None
        return {"url": f"{self.base}/media/{media}.jpg", "mediaId": media, "extraHeaders": {UPLOAD_HEADER: str(media)}}

    async def _upload(self, request: web.Request, raw: bytes, media: str) -> web.Response:
        check(int(media) in self.images and request.headers.get(UPLOAD_HEADER) == media, "upload ticket")
        check("Authorization" not in request.headers, "the image store never gets the session")
        check(request.content_type == "image/jpeg" and raw.startswith(b"\xff\xd8\xff"), "JPEG upload")
        self.images[int(media)] = raw
        return web.Response(status=201)

    async def _image(self, request: web.Request, raw: bytes, media: str) -> web.Response:
        return web.Response(body=self.images[int(media)], content_type="image/jpeg")

    # --- Shopping list ------------------------------------------------------
    def _shopping(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        return {"shoppingListRecipes": self.shopping_recipes, "shoppingListCustomItems": self.shopping_items}

    def _shopping_clear(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        self.shopping_recipes, self.shopping_items = [], []

    def _shopping_add(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        fields(body, {"recipeId", "servingSizeId"})
        rid = whole(body["recipeId"], "recipeId")
        check(isinstance(body["servingSizeId"], str), "servingSizeId is text")
        recipe = self.catalogue.get(rid)
        if recipe is None or body["servingSizeId"] != str(recipe["servingSizes"][0]["id"]):
            # The answer for every own recipe.
            raise Refusal(400, 20501, "Recipe serving size not found")
        self.shopping_recipes.append({"id": self._id(), "recipe": {
            "id": rid, "name": recipe["name"], "url": recipe["url"], "duration": recipe["duration"],
            "ingredients": [{**row, "id": self._id(), "order": order, "isTicked": False}
                            for order, row in enumerate(recipe["servingSizes"][0]["ingredients"])]}})

    @staticmethod
    def _find(rows: list[dict[str, Any]], row_id: int) -> dict[str, Any]:
        for row in rows:
            if row["id"] == row_id:
                return row
        raise Broken("unknown shopping list id", 404, 20500)

    def _shopping_remove(self, request: web.Request, query: dict[str, str], body: Any, entry: int) -> Any:
        self.shopping_recipes.remove(self._find(self.shopping_recipes, entry))

    @staticmethod
    def _tick(row: dict[str, Any], body: Any) -> None:
        check(type(fields(body, {"isTicked"})["isTicked"]) is bool, "isTicked")
        row["isTicked"] = body["isTicked"]

    def _shopping_tick(self, request: web.Request, query: dict[str, str], body: Any, entry: int, row: int) -> Any:
        self._tick(self._find(self._find(self.shopping_recipes, entry)["recipe"]["ingredients"], row), body)

    def _item_add(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        fields(body, {"name", "amount"})
        check(body["name"] and all(isinstance(value, str) for value in body.values()), "free item")
        self.shopping_items.append({"id": self._id(), **body, "isTicked": False})

    def _item_tick(self, request: web.Request, query: dict[str, str], body: Any, item: int) -> Any:
        self._tick(self._find(self.shopping_items, item), body)

    def _item_delete(self, request: web.Request, query: dict[str, str], body: Any, item: int) -> Any:
        self.shopping_items.remove(self._find(self.shopping_items, item))

    # --- Weekly planner -----------------------------------------------------
    def _planner_page(self, request: web.Request, query: dict[str, str], body: Any, start: int, end: int) -> Any:
        check(0 < end - start <= MAX_WINDOW_S, "at most one month per request")
        rows = []
        for entry, planned in self.planner.items():
            when = datetime.fromisoformat(planned["plannedTime"]).replace(tzinfo=UTC).timestamp()
            if start <= when < end:
                recipe = self.catalogue.get(planned["recipeId"]) or self.own[planned["recipeId"]]
                rows.append({"id": entry, "plannedTime": planned["plannedTime"], "recipe": self._card(recipe)})
        return {"weeklyPlanner": rows}

    def _planner_add(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        fields(body, {"recipeId", "plannedTime"})
        rid = whole(body["recipeId"], "recipeId")
        check(re.fullmatch(DAY, body["plannedTime"]), "plannedTime")
        if rid not in self.catalogue:
            self._own(rid)
        self.planner[self._id()] = dict(body)

    def _planner_change(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        check(isinstance(body, list) and body, "a list of entries")
        for row in body:
            check(isinstance(row, dict) and row.get("id") in self.planner, "id of a planner entry, not of a recipe")
            if row.get("status") is False:
                fields(row, {"id", "status"})
                del self.planner[row["id"]]
            else:
                fields(row, {"id", "plannedTime", "status"})
                check(row["status"] is True and re.fullmatch(DAY, row["plannedTime"]), "moved entry")
                self.planner[row["id"]]["plannedTime"] = row["plannedTime"]

    # --- Lists and favourites -----------------------------------------------
    def _by_translation(self, translation: int) -> dict[str, Any]:
        for recipe in (*self.own.values(), *self.catalogue.values()):
            if recipe["translationId"] == translation:
                return recipe
        raise Broken("unknown translationId (a recipe id?)")

    def _lists(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        return {"customFavoritesLists": [
            {"id": key, **row, "recipeCount": sum(key in ids for ids in self.bookmarks.values()), "coverPhoto": []}
            for key, row in self.lists.items()]}

    def _list_create(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        check(isinstance(body, list) and len(body) == 1, "a list with one entry")
        fields(body[0], {"name", "seqNo"})
        check(1 <= len(body[0]["name"]) <= 50, "list name")
        whole(body[0]["seqNo"], "seqNo")
        self.lists[self._id()] = dict(body[0])
        return self._lists(request, query, None)

    def _custom(self, list_id: Any) -> int:
        check(type(list_id) is int and list_id != 0 and list_id in self.lists, "id of a custom list")
        return list_id

    def _list_rename(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        check(isinstance(body, list) and len(body) == 1, "a list with one entry")
        fields(body[0], {"listId", "name"})
        self.lists[self._custom(body[0]["listId"])]["name"] = body[0]["name"]

    def _list_delete(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        check(isinstance(body, list) and len(body) == 1, "a list with one entry")
        gone = self._custom(fields(body[0], {"listId"})["listId"])
        del self.lists[gone]
        self.bookmarks = {tid: ids - {gone} for tid, ids in self.bookmarks.items() if ids - {gone}}
        return self._lists(request, query, None)

    def _info(self, translation: int) -> list[dict[str, Any]]:
        return [{"listId": key, "name": self.lists[key]["name"]} for key in sorted(self.bookmarks[translation])]

    def _memberships(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        return {"bookmarks": [{"translationId": tid, "listInfo": self._info(tid)} for tid in self.bookmarks]}

    def _bookmark_page(self, request: web.Request, query: dict[str, str], body: Any, page: int, size: int) -> Any:
        check((query.pop("sortBy[0][field]"), query.pop("sortBy[0][direction]")) == ("date", "DESC"), "sortBy")
        wanted = query.pop("filters[listId]", None)
        if wanted is not None:
            self._custom(int(wanted))
        rows = [tid for tid, ids in self.bookmarks.items() if wanted is None or int(wanted) in ids]
        return {"bookmarks": [{"translationId": tid, "listInfo": self._info(tid),
                               "recipe": self._card(self._by_translation(tid))}
                              for tid in rows[(page - 1) * size:page * size]],
                "total": len(rows), "totalPage": max(1, -(-len(rows) // size))}

    def _favourite_add(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        translation = whole(fields(body, {"translationId"})["translationId"], "translationId")
        self._by_translation(translation)
        self.bookmarks.setdefault(translation, set()).add(0)

    def _bookmark_change(self, request: web.Request, query: dict[str, str], body: Any) -> Any:
        items = fields(body, {"bookmarkItem"})["bookmarkItem"]
        check(isinstance(items, list) and items, "bookmarkItem")
        for item in items:
            fields(item, {"translationId", "listId", "isActive"}, {"forceDelete"})
            translation = whole(item["translationId"], "translationId")
            self._by_translation(translation)
            if item.get("forceDelete"):
                # Seen live on 2026-12-10: this empties every list, not only the favourites.
                check(item["isActive"] is False and item["listId"] == 0, "forceDelete")
                self.bookmarks.pop(translation, None)
            elif item["isActive"]:
                self.bookmarks.setdefault(translation, set()).add(self._custom(item["listId"]))
            else:
                self.bookmarks.get(translation, set()).discard(self._custom(item["listId"]))
                if not self.bookmarks.get(translation):
                    self.bookmarks.pop(translation, None)

    def application(self) -> web.Application:
        app = web.Application(client_max_size=8 * 1024 * 1024)
        app.router.add_route("*", "/{path:.*}", self.handle)
        return app


class CloudThread:
    """Serve one ``LidlCloud`` over TLS on loopback, beside a synchronous test."""

    def __init__(self, cloud: LidlCloud, directory: Path) -> None:
        self.cloud = cloud
        self.bundle, self._tls = self_signed(directory)
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)

    def __enter__(self) -> CloudThread:
        async def start() -> None:
            self._runner = web.AppRunner(self.cloud.application(), access_log=None)
            await self._runner.setup()
            site = web.TCPSite(self._runner, HOST, 0, ssl_context=self._tls)
            await site.start()
            self.cloud.base = f"https://{HOST}:{self._runner.addresses[0][1]}"

        self._thread.start()
        asyncio.run_coroutine_threadsafe(start(), self._loop).result(20)
        return self

    def __exit__(self, *exc: object) -> None:
        asyncio.run_coroutine_threadsafe(self._runner.cleanup(), self._loop).result(20)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(20)
        self._loop.close()
