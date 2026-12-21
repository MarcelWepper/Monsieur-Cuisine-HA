# Plan

`recipe_panel.py` handles panel commands. `recipe_fetch.py` fetches and parses a link with an address check. The translator in `mcbridge/` builds machine chains. `cover_image.py` renders and resizes covers with Pillow. `recipe_edit.py` reads and saves with a round trip. `recipe_services.py` exposes the panel commands as actions for agents. `lidl_export.py` mirrors own recipes into the account.

Tests use stubbed clients. The Bot tab and panel are checked in the browser tests (`tests/recipe_panel_browser.cjs`, `tests/recipe_ingredients_browser.cjs`), which run in the CI job `recipe-panel`.
