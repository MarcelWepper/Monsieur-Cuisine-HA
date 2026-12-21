# Plan

`config_flow.py` owns the dialog: region, a menu for the browser helper or the pasted address, an external step for the helper and a state token per flow (`_new_state`). `http.py` receives the helper's callback. `paste.py` reads a pasted address. `mcbridge/` redeems the code, refreshes the JWT and builds PKCE parameters. `smart_setup.py` and `pairing_issue.py` pair the Smart and raise the repair notice.

Order of checks: code once, entry once, same account once. Tests keep Lidl and the Smart out of the loop with stubs. A real sign-in stays a manual step on Marcel's account.
