# Plan

List and favourite calls live in `mcbridge/client.py` (`_request_encrypted`, `bookmark_memberships`, `remove_recipes_from_list`). The panel in `recipe_panel.py` exposes them, and `calendar.py` turns planner rows into events. The planner window check sits next to the planner commands.

Tests build the request bodies with a fake encrypted channel (`tests/test_encrypted_bookmarks.py`), so no cloud is needed. A live check of the planner writes needs Marcel's yes.
