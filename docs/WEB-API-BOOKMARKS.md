# Favourites and recipe lists: website requests (captured 2026-12-10)

Captured live on monsieur-cuisine.com while signed in. Cookies and tokens are left out,
and so are the account's own list IDs and names.

**Verified NOT compatible with `mc-api.tecpal.com` + Companion JWT (tested live 2026-12-10).**
The website sends these requests through its own server (`/proxy-api`). Sending the exact
same paths and payloads directly to `mc-api.tecpal.com` with the integration's Companion JWT
behaves differently:
- `GET` / `POST` / `DELETE api/v1/bookmarks/customList`: **works** directly on `mc-api.tecpal.com`.
- `PUT` / `PATCH api/v1/bookmarks/customList`: **HTTP 404** (`no Route matched with those values` from Kong).
- `POST api/v2/bookmarks/recipe` (with `{"bookmarkItem": [{"translationId": ...}]}`): **HTTP 400, code 10000** (`Missing or invalid parameter`), both with `Device-Type: web` and `android`.
- `GET api/v2/bookmarks/recipe/details/page/1/size/12` with `sortBy`: **HTTP 422, code 10005** (`"sortBy" is not allowed`); without `sortBy`: **HTTP 500**.
- `GET api/v2/bookmarks/details/page/1/size/12` with `Device-Type: android`: **HTTP 400, code 90002** (`Invalid request header`).

To support bookmarking/listing recipes directly via `mc-api.tecpal.com`, a traffic capture from
the **iOS/Android Companion App** (not the website) is needed to obtain the app's exact route,
headers and payload.

## Transport (website)

Every request is a `POST https://www.monsieur-cuisine.com/proxy-api` with
`Content-Type: application/json` and this body:

```json
{"endpoint": "<api path>", "lang": "de-DE", "method": "<GET|PUT|POST>", "payload": <payload>}
```

The API paths are the ones the integration already uses. What matters is the payload
format.

## Requests

1. **Get the lists.**
   - Request: `api/v1/bookmarks/customList`, `GET`.
   - Response: `data.customFavoritesLists[]` with `{id, name, seqNo, recipeCount, coverPhoto}`.
     `id 0` is the default list ("Favoriten").
2. **Rename a list.**
   - Request: `api/v1/bookmarks/customList`, `PUT`. The payload is an **array**:
     `[{"listId": <id>, "name": "<new name>", "isActive": true}]`.
   - Response: code 0, "Custom favorites lists are edited successfully".
3. **Add a recipe to a list.** The website replaces all list memberships of the recipe in
   two steps:
   1. `api/v2/bookmarks/recipe`, `PUT`, payload
      `{"bookmarkItem":[{"translationId":<recipe>,"isActive":false,"forceDelete":true}]}`.
      Response: "recipe bookmark updated successfully".
   2. `api/v2/bookmarks/recipe`, `POST`, payload
      `{"bookmarkItem":[{"translationId":<recipe>},{"translationId":<recipe>,"listId":<list>}]}`.
      Response: "New recipe bookmark added successfully".

   An entry without `listId` puts the recipe in the favourites (default list). Add one
   entry per custom list. For favourites only, POST just `[{"translationId": X}]`.
4. **Remove a recipe from a list.** Same pattern: the PUT with `forceDelete` from step 3,
   then a POST with the memberships that remain.
   - To remove the recipe from the favourites completely, send only the PUT
     (`isActive: false`, `forceDelete: true`) and no POST.
   - So that other lists are not lost, read the current memberships first (request 5,
     `listInfo`).
5. **Get all bookmark memberships.**
   - Request: `api/v2/bookmarks/recipe/page/1/size/100`, `GET`.
   - Response: `data.bookmarks[]` with `{translationId, lastUpdated, listInfo:[{listId, name, lastUpdated}]}`.
6. **Get the recipes of a list with details.**
   - Request:
     `api/v2/bookmarks/recipe/details/page/1/size/12?filters[listId]=<list>&sortBy[0][field]=date&sortBy[0][direction]=DESC`,
     `GET`. The query string is part of the endpoint.

`translationId` is the website's recipe ID.


## Companion app routes (Android APK, read 2026-12-10)

The app (`com.monsieurcuisine.companion`, interface `CompanionAppUserApiService`) uses **encrypted**
routes for lists and bookmarks. That's why the plain requests above were refused.

**Encryption** (`CompanionAppEncrypt*Converter`, the same scheme as the sign-in):
- Headers: `x-app-aes` (a fresh AES-256 key, RSA-PKCS1v15-wrapped with
  `api/v1/authkey/server/request-public-key`), `x-key-id: 351756051523999` and
  `x-encrypt-method: AES`.
- Request body: `{"payload": b64(AES-CBC-PKCS7(json)), "iv": b64(iv)}`.
- Response: `{"code", "payload", "iv"}`. When `code` is 0, `payload` is decrypted with the same key.

| App method | Route | Body (Gson; field names as written) |
|---|---|---|
| getCustomBookmarkGroups | `GET api/encrypt/v1/bookmarks/customList` | – |
| addCustomBookmarkGroup | `POST api/encrypt/v1/bookmarks/customList` | `[{"name"}]` |
| updateCustomBookmarkGroupName | `PUT api/encrypt/v1/bookmarks/customList` | `[{"listId","name"}]` |
| deleteCustomBookmarkGroup | `PUT api/encrypt/v1/bookmarks/customList` | `[{"listId","name","isActive":false}]` |
| getCustomBookmarks | `GET api/encrypt/v3/bookmarks/recipe` | – (answer `bookmarks[{translationId, listInfo[{listId,name,lastUpdated}]}]`) |
| updateCustomBookmark | `PUT api/encrypt/v3/bookmarks/recipe` | `{"bookmarkItem":[{"translationId","listId","isActive"}]}` |
| deleteCustomBookmark | `PUT api/encrypt/v3/bookmarks/recipe` | `{"bookmarkItem":[{"translationId","listId","isActive","forceDelete"}]}` |
| getCustomBookmarkRecipeDetails | `GET api/encrypt/v3/bookmarks/recipe/details/page/{page}/size/{size}` | query `filters[listId]`, `sortBy[0][field]`, `sortBy[0][direction]` |
| getAllCustomBookmarkRecipeDetails | same path | query `sortBy[0][field]`, `sortBy[0][direction]` |
| addDefaultBookmark (favourites) | `POST api/v2/bookmarks/` (encrypted) | `{"translationId"}` |
| deleteBookmark | `DELETE api/v2/bookmarks/{translationId}` (encrypted headers) | – |

v0.9.3 uses these routes for rename, list contents, add and remove. **Verified live on 2026-12-10** (German account, Smart MC3.0): rename and rename back, add to a list, list contents, remove, add to and remove from favourites.
