# H029 Every screen is tested in a real Home Assistant

Status: planned for 2.11.1. Linked: H019 (the recipe panel in a real Home Assistant), H018 (supported Home Assistant), H023 (device switching removed). IHateCooking tests its iOS app itself.

## Scope

Marcel wants every screen of the integration tested with Playwright, on the test system (2026-12-30). One runner opens all of them, checks each one and takes a picture. The faults that the first runs showed are fixed here too.

## User Scenarios & Testing

### 1. A change breaks a screen (Priority: P1)

Given a change that breaks a screen, its layout or its texts, when CI runs, then the run fails and names the screen.

### 2. The same screens on the test system (Priority: P1)

Given the running test instance with a Local Kitchen, when the runner gets its address and an account, then it shows the Local Kitchen's screens there and leaves nothing behind.

### 3. The Local Kitchen tells the truth (Priority: P2)

Given a Local Kitchen without a Smart, when a person creates, plans, edits and deletes a recipe, then the planner shows its name, the editor keeps its difficulty and categories, and no text promises a Smart or a website.

## Edge cases

- The runner refuses any address that is not on the own machine, and any instance whose account is not a Local Kitchen.
- If a step fails on the test system, the runner still deletes its recipe, plan and shopping entries.
- The page for cooking exists only while a Smart reports a step. The runner sets that state through Home Assistant's API.

## Out of scope

- Lidl's own sign-in page, the camera and the physical Smart.
- The notice about a refused sync address: no screen can save such an address any more. `tests_ha/test_sync_url_issue.py` covers it.
- Comparing pictures pixel by pixel. A person looks at them.
- The workflow that reaches the test instance. It lives in IHateCooking.

## Requirements

- FR-01 The runner opens the integration page, all options, adding an account, signing in again, changing the region, the repair notice, the five tabs, the recipe editor, a recipe, the connect and pairing pages, the cooking page and the pages behind the sign-in link. A screen on the list that was not shown fails the run.
- FR-02 Each screen is checked for its expected content, for parts wider than the screen, missing translations and browser errors. It runs in German at 390 x 844 and in English at 1280 x 900.
- FR-03 With `HA_TEST_URL` the runner uses an instance that is already running, on a loopback address only, and removes what it created.
- FR-04 The planner and the calendar show the name of a Local Kitchen's own recipe. A deleted recipe leaves the planner at once.
- FR-05 The editor keeps the difficulty and the categories of a Local Kitchen's recipe.
- FR-06 In a Local Kitchen the panel offers no Smart and no website. Texts about covers with a title and about controlling devices are gone.

## Success criteria

- SC-01 All 41 screens pass in both languages and sizes, locally and in CI, and the pictures were looked at.
- SC-02 The Local Kitchen's screens pass on the test instance.
