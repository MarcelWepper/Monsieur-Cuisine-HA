# Monsieur Cuisine Cloud for Home Assistant (unofficial)

<p align="center">
  <img src="custom_components/monsieur_cuisine_cloud/brand/icon.png" width="116" alt="Monsieur Cuisine Cloud (unofficial)">
</p>

<p align="center">
  <a href="https://github.com/MarcelWepper/Monsieur-Cuisine-HA/actions/workflows/tests.yml"><img src="https://github.com/MarcelWepper/Monsieur-Cuisine-HA/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/MarcelWepper/Monsieur-Cuisine-HA/actions/workflows/hassfest.yml"><img src="https://github.com/MarcelWepper/Monsieur-Cuisine-HA/actions/workflows/hassfest.yml/badge.svg" alt="hassfest"></a>
  <img src="https://img.shields.io/badge/HACS-custom-41BDF5.svg" alt="HACS custom">
  <img src="https://img.shields.io/github/v/release/MarcelWepper/Monsieur-Cuisine-HA?sort=semver&display_name=tag" alt="Release">
  <img src="https://img.shields.io/github/license/MarcelWepper/Monsieur-Cuisine-HA" alt="License">
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=MarcelWepper&repository=Monsieur-Cuisine-HA&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS"></a>
</p>

> ⚠️ **Unofficial.** Not affiliated with Lidl, SilverCrest or Tecpal. Uses the undocumented
> cloud interface of the Monsieur Cuisine app. May break at any time if the vendor changes things.
> For your own account only, gentle polling (max. 1 request/second).

**Deutsch or English.** Choose the language of your Lidl account during setup: **Deutsch** for accounts from Germany, **English** for accounts from Cyprus. The Lidl sign-in page and the Home Assistant confirmation use the selected account language. English uses `en-CY` for sign-in and `en-US` for the Monsieur Cuisine recipe catalogue and new drafts. Deutsch uses `de-DE`. Existing entries retain their German settings until you select **Reconfigure** and sign in to the same account.

👉 **Setup guide:** [`docs/SETUP.md`](docs/SETUP.md) · **How it works:** [`docs/HOW-IT-WORKS.md`](docs/HOW-IT-WORKS.md) · Deutsch: [Einrichtung](docs/EINRICHTUNG.md) · [Funktionsweise](docs/FUNKTIONSWEISE.md)

## Use it without a Lidl account

Choose **Local Kitchen (Monsieur Cooking — no account)** during setup. Recipes, lists, the weekly planner, notes and ratings are then stored in Home Assistant, and no sign-in is needed. Live cooking status and opening recipes on the Smart need a Lidl account. You can connect one later with **Reconfigure** on the same entry and keep your local recipes. **Reconfigure** also switches back to the local kitchen.

## Home Assistant and the IHateCooking app

**Use the integration to bring your Monsieur Cuisine Smart into Home Assistant.** Its panel lets you browse recipes, open one on a paired Smart, and follow cooking progress. You can use these features from Home Assistant on your phone or computer.

**IHateCooking is an optional iPhone companion for the rest of the cooking routine.** The app gives your household a place to plan meals, shop, and follow a recipe at the stove. Wiener, the dachshund mascot and cooking assistant, can read steps aloud and help with timers. The app can guide you through a recipe on its own, including when you cook with a regular pot.

### What connecting them adds

When you link the integration to an IHateCooking household, the app and Home Assistant share recipes, the meal plan, and the shopping list through the household's Firebase connection. For example, you can plan a recipe on your iPhone and find it in the Home Assistant panel when you get home.

The optional relay adds live cooking status and requests from the app. With the relay enabled, you can ask the app to open a recipe on your paired Smart, then follow the appliance's step and remaining time from your iPhone. The integration handles the appliance connection. In the app, you can also chat with the Home Assistant conversation agent selected by your administrator. The relay uses a dedicated non-admin Home Assistant account for those requests. [Connect the app and see what data is shared](#ihatecooking-app-and-firebase-optional).

### Cooking with Wiener

The IHateCooking iPhone app is in early alpha. Ask the project maintainer for a TestFlight invitation if you would like to try it.

- **Plan the week.** Pick recipes for upcoming meals and share a shopping list with your household.
- **Get ready.** Check the ingredients and quantities for your servings before you start. You can reopen the list from any cooking step.
- **Cook hands-free.** Have the app read instructions aloud. Say “Hey Wiener” to repeat a step, move forward or back, or set a timer.
- **Follow your Monsieur Cuisine with Home Assistant.** See the appliance’s current step, remaining time, temperature and speed alongside your instructions. If the machine is ahead, tap its step to catch up.

<p>
  <img src="docs/images/ihc-ingredients.png" width="240" alt="Wiener shows the ingredients for two servings of potato soup alongside the Monsieur Cuisine timer.">
  <img src="docs/images/ihc-cooking.png" width="240" alt="The app shows how to prepare the potatoes and offers a shortcut to the appliance’s second step.">
</p>

*German iPhone alpha screens with a sample recipe. The phone is on step one while the appliance is already on step two.*

**Follow the cook from your iPhone Lock Screen.** A Live Activity shows the current step, remaining time, temperature and speed without opening I Hate Cooking.

<p align="center">
  <img src="docs/images/ihc-live-activity.png" width="516" alt="Bihunsuppe on step 5 of 5 with 9:03 remaining at 120 °C and speed 1.">
</p>

One idea we’re exploring is a Tamagotchi-style companion that grows as you cook together. Take a week off and Wiener will be just as happy to see you.

### Designed for AI agents and MCP

We designed this integration so AI assistants can use kitchen features through the **Model Context Protocol (MCP)**. A separately configured MCP server provides the endpoint. You choose which Home Assistant actions and sensors to expose. With the appropriate permissions, an assistant can search recipes, manage shopping lists, plan meals and follow cooking progress independently of the I Hate Cooking app.

## Recipes in Home Assistant

Open **Monsieur Cooking** in the Home Assistant sidebar. Choose your account and Smart if prompted, search your own recipes by title, and select the recipe with its cover. Tap **Open on Smart**, then **Open** on the appliance. The panel shows the confirmation status. If a phone is the active controller, the connection checkbox lets you explicitly switch to HA.

Tap a recipe in the results to see its **Ingredients** with all amounts, folded under the buttons, before you start. The **+** and **−** next to *Servings* scale every amount to the number of servings you want to cook for (this only changes the list on screen, not the recipe). The button **Put on the shopping list** under it adds the dish to your shopping list for exactly those servings.

On the **Shopping** tab, **Add recipes** puts the ingredients of the recipes you tick on a Home Assistant to-do list, on the shopping list of your Lidl account, or both. On the to-do list, equal ingredients are added together.

**Delete recipe** removes one of your own recipes after a second tap. As on the website, it goes to the manufacturer's trash.

The **Favourites** tab shows your favourites and your own recipe lists, as in the manufacturer's app. You can create, rename and delete lists, remove recipes, and pick a recipe for the Smart. To save a recipe, select it in the search under **Recipes** and tap a list chip (♥ Favourites or one of your lists); the same chips on each card move a recipe between lists. Own recipes have a **Change photo** button that takes a picture from the gallery. The Smart shows only private recipes; drafts have a **Put on the Smart** button. **New recipe** creates one in the four steps of the manufacturer's website (details, time, ingredients, steps) with a preview, saved as a draft or put on the Smart. The pencil button opens an own recipe in the same four steps. Under **Recipes**, the chips above the results limit them to one list.

While the Smart cooks, the status card above the recipes shows the current step with its settings and the timer, lets you read ahead and back, and has a folded **Ingredients** list with every amount. The same view is on its own page, **Kochen**, which appears in the sidebar only while a Smart is cooking and disappears afterwards; a dashboard card can link to `/mc-cooking`.

The **Bot** tab is a chat with a conversation agent of your choice (see *Talk to your recipes* below). Start as many chats as you like, switch between them and delete them; they are kept per Home Assistant user on the server, so the phone and the computer show the same ones. **Agent** shows who answers and can be changed within a chat; a new chat starts with your default agent. Home Assistant forgets a conversation after five minutes; when you continue an older chat, its recent messages go to the agent so it still knows what you talked about.

To import a web recipe, paste its link, review the preview and choose **Save as draft** or **Save privately** (with an optional cover photo — if omitted, a plain default cover is generated so the recipe can be opened on the Smart right away). The manufacturer editor can finish existing drafts.

## Home Assistant panel screenshots

The **Monsieur Cooking** panel in Home Assistant on an iPhone.

<p align="center">
  <img src="docs/images/ha-panel-recipes.jpg" width="220" alt="Recipes tab with search, filters and a grid of recipe covers">
  <img src="docs/images/ha-panel-recipe-actions.jpg" width="220" alt="Selected recipe with Open on Smart, ingredients, notes and list controls">
  <img src="docs/images/ha-panel-favourites.jpg" width="220" alt="Favourites tab with recipe collections and Cook buttons">
</p>

<p align="center">
  <img src="docs/images/ha-panel-shopping.jpg" width="220" alt="Shopping tab with recipe selection and an option to copy items to a Home Assistant to-do list">
  <img src="docs/images/ha-panel-planner.jpg" width="220" alt="Planner tab with a recipe and date selected for a new entry">
</p>

The Bot tab shows a recipe conversation and the available skills. In this example, the bot reports a failed attempt to save the steps as a machine program.

<p align="center">
  <img src="docs/images/ha-panel-bot-chat.jpg" width="220" alt="Bot chat with cooking instructions and a message about a failed program save">
  <img src="docs/images/ha-panel-bot-skills.jpg" width="220" alt="Bot skills drawer showing steaming and dessert skills">
</p>

## What it does

| Feature | State |
|---|---|
| **Import a personal recipe** (`monsieur_cuisine_cloud.send_recipe`) from a schema.org recipe page or Recipe JSON | ✅ Preview the machine steps with `dry_run: true`, then save a draft in your Lidl account. |
| **Open a catalogue recipe on the Smart** (`monsieur_cuisine_cloud.open_recipe_on_smart`) | ✅ Tested on a paired MC Smart. Confirm **Open** on the appliance to display the recipe overview. Start cooking from that overview. |
| **Open a private recipe from My Recipes** | ✅ Tested on a paired MC Smart. After **Open** on the appliance, the Smart shows the private recipe with its cover and Home Assistant receives the acceptance. |
| **Step translator**: “30 sec/speed 5”, “10 min/100 °C/reverse/speed 1”, “weigh 250 g” → device values | ✅ |
| Sensor *Own recipes* | ✅ |
| Diagnostic *Cloud connection* | ✅ Latest status from the cloud device list, normally refreshed every 15 minutes. Cooking updates arrive separately. |
| Sign-in (Lidl login directly in Home Assistant) | ✅ setup dialog |
| **Live cooking status** (cooking state, mode, target temperature, speed, remaining time, recipe & step, preheating, scale) | ✅ via the cloud (gRPC push), decoded – for the MC Smart |
| **Recipe navigation** | Search your recipes, shopping list and weekly planner by title. Select a result to see its source and available serving or time information. The shopping list and weekly planner have their own addresses under `/mc-recipes`. Their **Back** button opens the recipe search with your query and selection in place. |
| **Shopping list** as a to-do list, **weekly planner** as a calendar | ✅ Tick off lines, delete free items, copy open lines into another to-do list (`monsieur_cuisine_cloud.copy_shopping_list`), and add, move or remove meals in the weekly planner. |
| **Finish a personal recipe with a picture** | New private recipes accept an original photo and landscape crop in the panel. The manufacturer editor remains available for existing drafts. |

## Entities

Set up on the device *Monsieur Cuisine*:

- **Sensors** (live while cooking): cooking state, mode, target temperature, speed, remaining time, recipe, step. Live values are available on the MC Smart; while the device is off they read *unavailable*.
- **Binary sensors**: preheating, scale active, cloud connection (diagnostic).
- **Sensor** *Recipe request* tracks the last request from Home Assistant for this Smart, including the recipe title and the appliance's acceptance or refusal.
- **Sensor** *Own recipes*: number of your own recipes.
- **To-do list** *Shopping list* and **calendar** *Weekly planner* from your account. Lines can be ticked off and free items deleted; meals can be added, moved and removed in the planner.

> The MC Smart sends a **command echo** over the cloud (setpoints, not measurements), so there is **no actual temperature, lid or error-code** value — confirmed by live testing. Those are only available locally at the device.

## Supported models

Only two Monsieur Cuisine models expose a live status over the cloud and are covered here:

| Model | Name | Live status |
|---|---|---|
| **MC3.0** | MC Smart | ✅ tested |
| **MC0.5** | MC Compact | ✅ format decoded, untested |
| MC2.0 | MC Connect | – not networked |
| MC1.1 | MC Plus | – not networked |

The integration reads status and account data, imports recipes into your account and can request a catalogue or privately saved recipe on a paired Smart. Cooking starts at the appliance.

### Open a recipe on the Smart

1. Open **Settings → Devices & services → Monsieur Cuisine → Configure → Pair the Smart** in Home Assistant on your phone. On the Smart, open **Settings → Connections**. Select **Scan the QR code with your phone** in HA and photograph the current code with its white border in view. If you have already copied the current QR text on your phone, choose **Enter QR text** on the same page.
2. In **Developer Tools → Actions**, choose **Open on Monsieur Cuisine Smart**. Enter the catalogue recipe ID or the `recipe-id` from the saved detail page under **My Recipes**. Select the account or Smart if you have several.
3. Select **Connect to Home Assistant if needed** when you want HA to use the active connection. The Smart supports one active controller. Switching can end the current phone connection. Pairing is retained. HA waits for the Smart to identify HA as the connected controller before requesting the recipe.
4. Choose **Open** or **Deny** before the countdown on the Smart expires. **Recipe request** reports the appliance's reply, or **No matching reply** when Home Assistant's observation window ends. The live cooking state updates when you enter the cooking guide.

For a favourite recipe, add a **Button** card to your dashboard. Set its tap action to **Perform action**, choose **Open on Monsieur Cuisine Smart** and enter the catalogue recipe ID once. Give the button the recipe's name. With Home Assistant actively connected, one tap asks the Smart to open that recipe. [Home Assistant button card](https://www.home-assistant.io/dashboards/button/)

### Recipes, shopping list and planner as actions

For scripts, automations and AI agents (for example through an MCP server for Home Assistant), the recipe panel's functions are also actions that return data:

| Action | What it does |
|---|---|
| `search_recipes` | Finds own recipes by title; `include_catalog` adds catalogue, community and favourites |
| `get_recipe` | Reads a recipe with ingredients and steps (`catalog: true` for catalogue recipes) |
| `save_recipe` | Creates an own recipe, or replaces one with `recipe_id`, in the form `get_recipe` returns; amounts in programme steps get their own step (`split_amounts`, on by default) |
| `delete_recipe`, `repair_recipe` | Trash an own recipe; give it the plain cover and amounts in their own steps |
| `find_recipes_by_ingredients` | Own and favourite recipes that use the `ingredients` you have, ranked by what is missing |
| `list_recipe_lists`, `list_recipes_in_list` | Read the recipe lists and their recipes (list `0` is the favourites) |
| `create_recipe_list`, `rename_recipe_list`, `delete_recipe_list` | Manage own recipe lists |
| `add_recipes_to_list`, `remove_recipes_from_list` | Change which recipes a list holds |
| `get_shopping_list`, `add_to_shopping_list`, `clear_shopping_list` | Manufacturer list and, with `targets: [local]`, a Home Assistant to-do list (the one chosen in the options when `target` is left out) |
| `get_weekly_planner` | The planned recipes (with `entry_id` for moving or removing) |
| `add_to_weekly_planner` | Add a recipe to a day (`recipe_id`, `date`) |
| `move_in_weekly_planner` | Move a planned entry to another day (`entry_id`, `date`) |
| `remove_from_weekly_planner` | Remove a planned entry (`entry_id`) |
| `set_recipe_cover` | Replace an own recipe's cover photo from `image_path` (under `allowlist_external_dirs` or `/media`) or `image_url` (public addresses only; addresses in the home network are refused); admin only |

The actions check the caller's Home Assistant permissions: reading needs read access to the integration's entities, changing needs control. Automations run without a user and are allowed.

### Talk to your recipes: AI assistants (optional)

Any conversation agent in Home Assistant can use your recipes: Google Gemini, OpenAI, Anthropic, Ollama or another one you set up. You bring the AI service; the integration only offers the tools.

1. **Settings → Devices & services → Monsieur Cuisine → Configure → AI assistants**: leave **Offer recipe tools to AI assistants** on (the default). There you also choose what assistants may do (read only; also shopping list, favourites, plan meals and the Smart; or also create, change and delete own recipes, the default) and write your cooking preferences, which go to every assistant that uses the tools.
2. Open your agent's settings (for example **Google Gemini → Conversation agent → Configure**) and tick **Monsieur Cuisine** under **AI tools**, next to **Device control** if you want both.
3. Use that agent in the panel's **Bot** tab (choose it under **Agent for the Bot tab** on the same options page), in Assist in the Home Assistant app, on a voice satellite, or in a pipeline of its own.

Then ask things like "Was brauche ich für die Lauchsuppe?", "Was kommt als Nächstes?", "Setz die Käse-Lauch-Suppe auf die Einkaufsliste" or "Mach statt 13 Minuten 17". The agent can search, read, create and change own recipes, delete them after you agree, fill and read the shopping list, read and change the weekly planner, favourites and the Smart's current step, and open a recipe on the Smart. Changes go through the same actions and permission checks as the panel. A user who may not control the integration's entities cannot change anything through an agent either, and one who may not read them gets no recipes, lists or cooking status.

Your cooking preferences ("brown minced meat for 7 minutes") belong in **Your cooking preferences** on the same page, so every agent follows them.

For longer workflows (such as meal planning or recipe authoring), add Markdown **skills** as `<config>/monsieur_cuisine_skills/<slug>.md` (or `<slug>/SKILL.md`, with optional `name` and `description` frontmatter) or manage them directly in **Cooking bot → Skills** (admin only). The assistant sees only the short index and loads a skill's full text on demand via `load_skill`.

### Shopping list app (optional)

Choose a Home Assistant to-do list under **Configure → Shopping list**. Recipes then go there from the panel, the `add_to_shopping_list` action and AI assistants.

- **How items are written.** *Automatic* (default): a **Bring!** list (Bring! integration) gets plain product names in Bring!'s own catalogue wording with the amount as the description, so the app sorts them into supermarket sections; repeated recipes add up, and items ticked off in the app start afresh. Other lists, such as **Local To-do**, get one line per ingredient with its total. *Product names* or *one line per ingredient* use that style for any list.
- **Leave out staples.** Salt, pepper, sugar, oil, vinegar, water and dried herbs and spices are not added.

### IHateCooking app and Firebase (optional)

Dr. Marcel-René Wepper operates the IHateCooking Firebase project. Connecting the
app lets Home Assistant exchange data with the selected IHateCooking household.
The connector uses the Firebase endpoint and token saved in Home Assistant.

1. In the IHateCooking iPhone app, open **Settings → Home Assistant** and tap
   **Connect** (**Verbinden** in German).
2. In the Home Assistant companion app, sign in as an administrator and confirm
   **Connect**. If the connector field is empty, paste the code IHateCooking
   copied for you.
3. Return to IHateCooking and check that Home Assistant appears as connected.

The connection shares the following data:

- **Recipes** sync between the integration and Firebase with ingredients, steps,
  available images and list memberships.
- **Shopping lists** sync item names, quantities and checked status.
- **Weekly planner** syncs scheduled recipes and dates.
- **Live cooking status** is sent while the relay polls, including the current
  recipe and step when available.

Sync also exchanges notes and cooking history. The integration does not share or
switch other Home Assistant devices.

The app relay is off by default. To enable it, first connect Firebase, then go to
**Configure → IHateCooking relay**. Select a conversation agent and a dedicated
active Home Assistant account without administrator rights, enable the relay and
save. The relay uses that account's permissions to run the selected agent, convert
recipes for the Smart and open them on the paired Smart. Opening
a recipe requires control of the Smart and read access to private recipes. If
automatic wake is configured, the account also needs control of the wake plug.
The relay pauses when the selected agent or account is unavailable or loses
access. Recipe sync can run independently.

To disconnect the app:

1. In Home Assistant, go to **Settings → Devices & services → Monsieur Cuisine**.
   Open **Configure → Primary source & sync** on the connected entry.
2. Select **Disconnect** and submit. This clears the saved Firebase
   endpoint and token and turns off the relay.
3. Reopen **Primary source & sync** to confirm the connector setup form is shown. Under
   **IHateCooking relay**, verify that **Enable relay** is off. Home Assistant
   stops syncing and forwarding app requests for that entry. Previously synced
   household data can still be present in Firebase.

### Wake a sleeping Smart automatically (optional)

A Smart in standby cannot receive recipes. If it is plugged into a smart plug with a power meter, turn on **Settings → Devices & services → Monsieur Cuisine → Configure → Wake the Smart automatically** and choose that plug. The same question is the last step of a new setup.

**Open on Smart** then switches the plug off for 20 seconds, back on, and sends the recipe once the Smart is online, which usually takes about 2 minutes. This happens only when all of these are true:

- the connection checkbox is ticked,
- the plug's power sensor reads below 3 W (asleep is under 1 W, awake without a programme about 6 W; change the limit under **Asleep below** if your plug reads differently),
- the live status shows no programme,
- the account has exactly one Smart.

Without a power reading the plug is left alone. The plug decides because the cloud still reports a sleeping Smart as connected for about 15 minutes. Some plugs report small changes late; in that case an idle Smart may be restarted although its screen is on.

## Example

```yaml
action: monsieur_cuisine_cloud.send_recipe
data:
  url: https://example.org/recipe/tomato-soup
  dry_run: true   # preview first
```

Response (shortened):

```yaml
title: Tomato soup
steps:
  - title: Chop
    setting: 5 sec / speed 5
  - title: Cook
    setting: 20 min / 100 °C / speed 1 / reverse
  - title: Stir in cream
    setting: null
warnings: []
```

Without `dry_run` the recipe is created as a **draft** in your account (`recipe_id` in the response).
Set `private: true` (with `prepTime`, `totalTime`, ingredients and steps) to save it privately with a plain default cover (or pass `private_cover` to use your own photo), so you can open it on the Smart with `monsieur_cuisine_cloud.open_recipe_on_smart` right away.
Pass `recipe_id` to update an existing draft. Updating a previously private recipe through this action saves it as a draft again.

## Translator limitations

- Turbo is not applied yet (kept as text, with a warning).
- The browning programme (**Roast** in the manufacturer editor) is applied when the instruction names it with exactly one time and one temperature, up to 14 minutes and 130 °C. Otherwise it stays a text step and the preview says why.
- A conditional instruction such as “if still firm, cook another 3 to 5 minutes” stays a text step.
- English recipes use the units of the manufacturer editor: g, tbsp, tsp, pinch and punnet. Other units are appended in brackets to the ingredient name.
- “Varoma” is applied as 120 °C – for steaming, pick the “Steam” program instead.
- Half speeds (e.g. 4.5) are rounded up.
- Units the Monsieur Cuisine editor doesn’t know (ml, packet, can …) are appended in brackets to the ingredient name.
- Difficulty is not part of schema.org recipe data. Imports use Medium. `recipeCategory` accepts a category name of the manufacturer editor in the account language, for example `Soups & stews` or `Suppen & Eintöpfe`.
- A private recipe needs a preparation time and a total time of at least 1 minute. Add `prepTime` to the recipe data when the source has none. The preview reports the gap.
- Everything detected is a **suggestion** – check it in the recipe before cooking.

## Installation (HACS, custom repository)

1. HACS → top right ⋮ → **Custom repositories** → this repo, category *Integration*.
2. Install “Monsieur Cuisine Cloud (unofficial)”, restart Home Assistant.
3. Settings → Devices & Services → Add integration → *Monsieur Cuisine Cloud*.

Lidl only ever hands the one-time code to an address compiled into the vendor
app (`lidl-com…://login/prod`), and a browser cannot pass that on to Home
Assistant by itself. The setup dialog offers **two** ways, both on a computer
(on iPhone, iPad or Android the Monsieur Cuisine app takes the code):

- **Without an extension:** after signing in, copy that address from the
  browser's developer tools (Console or Network tab) and paste it into the
  dialog. Works in Chrome, Edge, Brave and Safari.
- **With the browser helper:** a tiny add-on from
  [`browser-helper/`](browser-helper/) catches the redirect and hands the code to
  the Home Assistant origin you saved in the extension options; the dialog then
  finishes by itself. The add-on may only read redirects from `accounts.lidl.com`.

Your e-mail, password and the captcha always stay between you and Lidl; the
captcha is never bypassed.

Step-by-step: [`docs/SETUP.md`](docs/SETUP.md) (Deutsch: [`docs/EINRICHTUNG.md`](docs/EINRICHTUNG.md)).

## Pair the Smart (recommended)

After signing in, pair your Monsieur Cuisine Smart once. Home Assistant shows a
repair notice until you do. Without pairing, the Smart may stay off the
Monsieur Cuisine cloud even while its Wi-Fi is connected, so no live cooking
status arrives; pairing is also needed to open recipes on the Smart.

1. On the Smart: **Settings → Connections**. A QR code appears (it expires
   after a short time).
2. In Home Assistant: **Settings → Devices & services → Monsieur Cuisine Cloud →
   Configure → Pair the Smart**.
3. Open the scan link and **take a photo** of the QR code (works on a phone),
   **scan it live** (needs HTTPS), or paste the QR text. The Smart confirms the
   pairing through the cloud.

## Sign in with a coding agent

An AI coding agent that controls Home Assistant through an MCP server (for
example [ha-mcp](https://github.com/homeassistant-ai/ha-mcp)) can do the whole
setup except the Lidl sign-in itself:

1. **Agent:** start the config flow for `monsieur_cuisine_cloud` with the region
   (`{"region": "DE"}` or `{"region": "CY"}`), then answer the menu with
   `login_manual`. With ha-mcp:
   `ha_set_integration(domain="monsieur_cuisine_cloud", config={"region": "DE"})`, then
   `ha_set_integration(domain=…, flow_id=…, menu_choice="login_manual")`.
2. **Agent → user:** pass on the sign-in link from the step's description
   (`…/api/monsieur_cuisine_cloud/start?flow=…&s=…&m=1`) with three instructions:
   open a new tab on a computer and open the browser console there first
   (Chrome ⌥⌘J / Ctrl+Shift+J), then load the link and sign in, then copy the red
   line `Failed to launch 'lidl-com.monsieur-cuisine.companion://login/prod?code=…'`
   back into the chat.
3. **Agent:** submit that line unchanged as the form field `redirect`
   (`ha_set_integration(domain=…, flow_id=…, config={"redirect": "<line>"})`).
   The code is single-use and expires within minutes, so submit it right away.

Notes for agents:
- Never type, read or store the user's Lidl password, and never try to solve
  or bypass the captcha. The user signs in themselves.
- Browser-automation extensions usually cannot see this redirect: query values
  are masked, response headers are hidden, and Chrome's "Failed to launch" line
  is not passed to extension console capture. Ask the user to copy it.
- Signing in from a phone or tablet cannot work (the Monsieur Cuisine app takes
  the code, and there are no developer tools).
- A flow left open for long may be closed by Home Assistant; start a new one and
  send a fresh link.
- Re-login works the same way through the entry's reauthentication flow.

**Pairing through an agent:** the user photographs the QR code on the Smart
(**Settings → Connections**) and sends the photo. The agent decodes it (for
example with OpenCV's `QRCodeDetector`), gets JSON with `deviceID`, `aesKey`, `iv`
and `cipherText`, and submits it unchanged to the entry's options flow:
`ha_set_integration(entry_id=…, config={"smart_pairing_qr": "<decoded text>"})`.
Do this right away (the code expires) and delete the decoded text afterwards;
it is a pairing secret.

## Removal

1. Settings → Devices & Services → *Monsieur Cuisine Cloud* → ⋮ → **Delete**.
   This removes the account, its entities and the stored sign-in tokens.
2. Optional: HACS → *Monsieur Cuisine Cloud (unofficial)* → ⋮ → **Remove**, then
   restart Home Assistant.
3. Optional: remove the browser helper in Chrome under `chrome://extensions`.

A Smart you paired from Home Assistant may still list it as a connected
companion afterwards; remove it there or in the Monsieur Cuisine app if needed.

## Troubleshooting

- **Cloud connection "disconnected" although the Smart's Wi-Fi is connected:**
  pair the Smart (see above). Also, the Smart goes to standby after 5–20 minutes
  without use (its **Settings → Standby time**) and then reports nothing; turn or
  press the knob to wake it. Live values only appear while it is awake.
- **Everything "unavailable":** normal while the Smart is off or in standby.

## Diagnostics

Settings → Devices & Services → *Monsieur Cuisine Cloud* → ⋮ → **Download
diagnostics**. Tokens, account, user and device IDs, recipe names and your cooking
preferences are removed.

## Testing & other models

Want to help? Bug reports and wishes go to the
[issues](https://github.com/MarcelWepper/Monsieur-Cuisine-HA/issues). Owners of other
models (MC Compact / Connect / Plus) can help add support by capturing a short
debug log – see [`docs/TESTING.md`](docs/TESTING.md) (Deutsch:
[`docs/TESTEN.md`](docs/TESTEN.md)).

## Development

```bash
python3 -m pytest tests            # unit tests (Home Assistant stubbed)
python3 -m pytest tests_ha         # against Home Assistant (pytest-homeassistant-custom-component, Python 3.14)
python3 tests/ha_runtime_smoke.py  # services and panel against a local cloud fixture
tools/browser_tests.sh             # panel and kitchen card in Chromium (Playwright, no Node install needed)
python3 tools/mc_cli.py parse "10 min/100 °C/speed 1" --language en-US
python3 tools/mc_cli.py preview --schema recipe.json
```

The `mcbridge` library has no dependency on Home Assistant.

## Credits

- **Original integration:** [MrVain74/ha-monsieur-cuisine](https://github.com/MrVain74/ha-monsieur-cuisine)
  by [@MrVain74](https://github.com/MrVain74), MIT licence. Sign-in, live status,
  recipe translator and the `mcbridge` library come from there.
- **Upstream pull requests merged here:**
  #6 by @fight4christ (config entry selection in `send_recipe`),
  #7 by @giuseppe-falco (MC Compact live status),
  #8, #9 and #10 by @Cryptoom (region-aware sign-in, Smart pairing and recipe
  panel, editable shopping list).
- **Vendored:** jsQR 1.4.0 (Apache-2.0, see `www/jsQR-LICENSE.txt`).
- **Icon:** chef hat and cloud from [Material Design Icons](https://pictogrammers.com/library/mdi/) (Apache-2.0).
- **Maintained by** [@MarcelWepper](https://github.com/MarcelWepper).

Unofficial, not affiliated with Lidl, SilverCrest or Tecpal.

License: MIT (see [LICENSE](LICENSE); the original copyright notice is kept).

> 💡 **Inspired by and based on [MrVain74/ha-monsieur-cuisine](https://github.com/MrVain74/ha-monsieur-cuisine)**
> (MIT). This repository continues that work under its own domain
> (`monsieur_cuisine_cloud`) and merges the open upstream pull requests #6–#10.
> All credit for reverse-engineering the sign-in, the live status and the recipe
> format goes to MrVain74 and the upstream contributors.
