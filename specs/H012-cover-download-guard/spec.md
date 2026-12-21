# H012 Cover download guard: no private addresses, no blind redirects

Status: implemented and tested locally, not yet merged (2026-12-21). Linked: Security review of v2.8.0 by the reviewer session, relayed on 2026-12-21, finding 4. Related: H003 FR-04 (`set_recipe_cover`).

## Scope

Module: `recipe_services.py` (`_download_cover`), `recipe_fetch.py` (the existing guard). Only the download of `image_url`.

## User Scenarios & Testing

### 1. A cover link cannot reach the home network (Priority: P1)

Given an admin gives `image_url`, when the address or a redirect points to a loopback, private or link-local address, then the download is refused.

### 2. Public images still work (Priority: P1)

Given a public https image, the download is capped in size and time and then handled as before.

## Edge cases

- The action is admin only and `render_cover` validates the image, so the exposure is low. `_download_cover` today follows redirects and checks no address, while `recipe_fetch.py` already resolves publicly and refuses redirects.
- The spec H003 FR-04 says LAN addresses are allowed for `image_url`. This spec changes that for downloads by URL (FR-04); a LAN image stays possible through `image_path` under `is_allowed_path`.

## Out of scope

The image rendering and the panel `cover` action.

## Requirements

- FR-01 The cover download resolves the host with the same public-address guard as `recipe_fetch.py` and refuses loopback, private, link-local, site-local, IPv4-mapped and NAT64 targets.
- FR-02 Redirects are not followed blindly: each hop is checked, at most `MAX_REDIRECTS` hops.
- FR-03 The size cap `MAX_COVER_DOWNLOAD_BYTES` and the 20 s limit stay; a bytes variant of the page fetch is shared instead of a second copy of the guard.
- FR-04 H003 FR-04 is amended: `image_url` must be public; `image_path` covers local files.
- FR-05 A refused or failed download raises `cover_download_failed`.

## Success criteria

- SC-01 Tests prove a redirect to `127.0.0.1` and to a `10.x` address, a direct private address and an oversize body are refused and a public image passes.
