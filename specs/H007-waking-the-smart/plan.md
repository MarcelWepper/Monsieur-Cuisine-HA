# Plan

`wake.py` reads the plug state and meter, decides whether the Smart sleeps and power-cycles the plug through `homeassistant` switch services. The options flow offers the plug and the threshold. The action `open_recipe_on_smart` in `__init__.py` passes `wake_if_asleep` to `ensure_connected` as the wake callback when a plug is configured. `smart_setup.py` offers the wake step in the options menu.

Tests stub the plug and the kitchen status. The real cycle on Marcel's plug stays a manual check.
