# Plan

`cooking_panel.py` registers and removes the panel `mc-cooking` through `async_track_state_change_event` and builds the details. `www/cooking.js` draws the page. The sensor attribute `ingredients` comes from the step helpers in `mcbridge/`. The export maps machine steps into the account payload.

`cooking_panel.py` and `tests_ha/test_cooking_details.py` have uncommitted changes of another contributor. This spec describes the working tree as it is and does not change those two files.
