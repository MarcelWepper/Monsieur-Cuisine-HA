"""Encrypted companion routes (api/encrypt/...): request wrapping and answer decryption."""
import asyncio
import base64
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives import padding, serialization
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

sys.path.append(str(Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine_cloud"))

from mcbridge import auth as auth_module  # noqa: E402
from mcbridge.client import McClient  # noqa: E402

PRIVATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_B64 = base64.b64encode(PRIVATE.public_key().public_bytes(
    serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()


def _aes(key, iv, data, encrypt):
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    if encrypt:
        padder = padding.PKCS7(128).padder()
        data = padder.update(data) + padder.finalize()
        e = cipher.encryptor()
        return e.update(data) + e.finalize()
    d = cipher.decryptor()
    out = d.update(data) + d.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    return unpadder.update(out) + unpadder.finalize()


def _client(calls, answer):
    client = McClient(session=None, auth=None)

    async def fake_request(method, path, *, params=None, json=None, extra_headers=None, **kw):
        key = PRIVATE.decrypt(base64.b64decode(extra_headers["x-app-aes"]), asym_padding.PKCS1v15())
        sent = None
        if json is not None:
            sent = jsonlib.loads(_aes(key, base64.b64decode(json["iv"]), base64.b64decode(json["payload"]), False))
        calls.append((method, path, params, extra_headers, sent))
        iv = b"0123456789abcdef"
        payload = _aes(key, iv, jsonlib.dumps({"code": 0, "data": answer}).encode(), True)
        return {"code": 0, "payload": base64.b64encode(payload).decode(), "iv": base64.b64encode(iv).decode()}

    client._request = fake_request
    return client


jsonlib = json


async def _public_key(session):
    return PUBLIC_B64


def test_add_to_custom_list_uses_the_app_route(monkeypatch):
    monkeypatch.setattr(auth_module, "server_public_key", _public_key)
    calls = []
    client = _client(calls, {"ok": True})

    async def lists():
        return [{"id": 0}, {"id": 42, "name": "One Pot"}]
    client.list_custom_lists = lists
    result = asyncio.run(client.add_recipes_to_list([70924], list_id=42))
    assert result == {"ok": True}
    method, path, _, headers, sent = calls[0]
    assert (method, path) == ("PUT", "api/encrypt/v3/bookmarks/recipe")
    assert headers["x-key-id"] == auth_module.KEY_ID and headers["x-encrypt-method"] == "AES"
    assert sent == {"bookmarkItem": [{"translationId": 70924, "listId": 42, "isActive": True}]}


def test_remove_from_favourites_force_deletes(monkeypatch):
    monkeypatch.setattr(auth_module, "server_public_key", _public_key)
    calls = []
    client = _client(calls, {})

    async def memberships():
        return {70924: [0, 42, 43]}
    client.bookmark_memberships = memberships
    asyncio.run(client.remove_recipes_from_list([70924]))
    assert calls[0][4] == {"bookmarkItem": [
        {"translationId": 70924, "listId": 0, "isActive": False, "forceDelete": True}]}
    # forceDelete empties every list, so the recipe goes back into its own lists.
    assert calls[1][4] == {"bookmarkItem": [
        {"translationId": 70924, "listId": 42, "isActive": True},
        {"translationId": 70924, "listId": 43, "isActive": True}]}
    assert len(calls) == 2


def test_rename_sends_list_of_names_and_rereads(monkeypatch):
    monkeypatch.setattr(auth_module, "server_public_key", _public_key)
    calls = []
    client = _client(calls, None)
    reads = []

    async def lists():
        reads.append(1)
        return [{"id": 0}, {"id": 42, "name": "One Pot"}]
    client.list_custom_lists = lists
    asyncio.run(client.rename_custom_list(42, "One Pot X"))
    assert calls[0][:2] == ("PUT", "api/encrypt/v1/bookmarks/customList")
    assert calls[0][4] == [{"listId": 42, "name": "One Pot X"}]
    assert len(reads) == 2  # check before, read back after


def test_list_contents_is_a_get_without_body_and_decrypts_the_answer(monkeypatch):
    monkeypatch.setattr(auth_module, "server_public_key", _public_key)
    calls = []
    client = _client(calls, {"bookmarks": [{"translationId": 1}]})

    async def lists():
        return [{"id": 0}, {"id": 42}]
    client.list_custom_lists = lists
    data = asyncio.run(client.list_recipes_in_list(42, page=1, page_size=12))
    method, path, params, headers, sent = calls[0]
    assert method == "GET" and path == "api/encrypt/v3/bookmarks/recipe/details/page/1/size/12"
    assert params == {"filters[listId]": 42, "sortBy[0][field]": "date", "sortBy[0][direction]": "DESC"}
    assert sent is None and "x-app-aes" in headers
    assert data == {"bookmarks": [{"translationId": 1}]}


def test_bookmark_memberships_map_recipes_to_lists(monkeypatch):
    reader = McClient(None, None, language="de-DE")
    seen = []

    async def answer(method, path, **options):
        seen.append((method, path))
        return {"bookmarks": [{"translationId": 50, "listInfo": [{"listId": 7, "name": "Soups"}]},
                              {"translationId": 51, "listInfo": []}, {"listInfo": []}]}

    monkeypatch.setattr(reader, "_request_encrypted", answer)
    assert asyncio.run(reader.bookmark_memberships()) == {50: [7], 51: [0]}
    assert seen == [("GET", "api/encrypt/v3/bookmarks/recipe")]


def test_favourites_list_leaves_out_recipes_of_other_lists(monkeypatch):
    reader = McClient(None, None, language="de-DE")
    seen = []

    async def answer(method, path, **options):
        seen.append(options.get("params"))
        return {"bookmarks": [{"translationId": 1, "listInfo": [{"listId": 7}, {"listId": 0}]},
                              {"translationId": 2, "listInfo": [{"listId": 7}]},
                              {"translationId": 3, "listInfo": []}], "totalPage": 1}

    monkeypatch.setattr(reader, "_request_encrypted", answer)
    data = asyncio.run(reader.list_recipes_in_list(0, page=1, page_size=1))
    assert [row["translationId"] for row in data["bookmarks"]] == [1]
    assert (data["total"], data["totalPage"]) == (2, 2)
    assert "filters[listId]" not in seen[0]
