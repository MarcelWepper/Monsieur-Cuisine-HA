# Plan

List and favourite calls live in `mcbridge/client.py` (`_request_encrypted`, `bookmark_memberships`, `remove_recipes_from_list`). The panel in `recipe_panel.py` exposes them, and `calendar.py` turns planner rows into events. The planner window check sits next to the planner commands.

Tests build the request bodies with a fake encrypted channel (`tests/test_encrypted_bookmarks.py`), so no cloud is needed. The planner writes were checked live on 2026-12-21 with Marcel's yes; another live check needs a new yes.
