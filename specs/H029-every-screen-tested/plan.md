# Plan

- `tools/screens_ha_playwright.py` reuses the instance, the simulated Lidl cloud and the simulated household of the other two runners. `show` checks and photographs one screen; the names in `LOCAL_SCREENS` and `LIDL_SCREENS` are the list that must be complete.
- Texts are looked up in the integration's translation files, so a missing or renamed text fails.
- `kitchen_store.py` gives the planner's readers the title as `name`, as the cloud does. `recipe_from_api` also reads the ids that the local store keeps.
- `recipes.js` asks `localKitchen` for texts and controls that need a Smart.
