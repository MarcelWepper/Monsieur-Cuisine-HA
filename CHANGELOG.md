# Changelog

All notable changes to this integration. Format based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Unofficial – not
affiliated with Lidl, SilverCrest or Tecpal.

## [2.11.1] – 2026-12-30

### Changed
- **Setup (H030):** the account choice shows only **Deutsch** and **English**, without country names. Existing
  accounts and the Lidl sign-in stay as they are.

### Fixed
- **Large syncs with IHateCooking (H027):** when more than 200 recipes (or 100 lists) had changed at once, only
  the first part arrived and the rest was never fetched. The integration now reads all parts. After the update
  the first sync reads everything once, so entries that were missed before arrive as well.
- **Lost and mixed-up changes in the sync with IHateCooking (H028):**
  - When Home Assistant and the app had both changed an entry, the app's newer version was dropped.
  - After setting up the integration again, new recipes, lists and planner entries could replace existing ones.
  - Items ticked on a phone without a network, and changes made while a sync was running, never arrived.
  - Notes and ratings of an app recipe that is also in the Lidl account were sent under the wrong number.
  - A recipe saved in Home Assistant was written to the Lidl account a second time after the sync.
- **Local Kitchen (H029):**
  - The planner and the calendar showed own recipes without a name, and a deleted recipe stayed in the planner for a while.
  - Editing a recipe lost its difficulty and its categories.
  - The panel offered a Smart and a website that a Local Kitchen does not have.
- **Connecting IHateCooking by hand (H032):**
  - The fields under **Advanced** had no names, only internal keys.
  - A wrong address or key folded the form up again without a word. The message now shows, and the input stays.
  - A key that IHateCooking refuses was saved as "connected". **Sync now** says when it did not work, for Lidl as well.
  - After connecting to another household, only changes since the last sync were sent. It now gets everything.
  - Before the first sync the English form said "noch nie".
  - An expired Lidl session broke the form when syncing or pairing.
- **Local Kitchen (H032):** **Leave out staples** had no effect on the kitchen's own shopping list.
- **One odd entry held up the others (H031):**
  - Sending a new app recipe to the Smart failed when several new recipes were waiting. The requested one now goes first.
  - Three empty drafts in the Lidl account kept new recipes from being taken over.
  - A recipe that could not be written to the Lidl account three times was given up on. It is now tried again later.
  - A very long text with emoji stopped the whole sync with IHateCooking. A refused sync now shows in the log.
  - An entry without a recipe in the app's planner would have stopped the sync after a change in Home Assistant.
  - With several accounts, the app showed the cooking status of every Smart. It now shows only its own account's.
- **Outdated texts (H029):** covers no longer promise a title, and the relay option no longer mentions controlling devices.

## [2.11.0] – 2026-12-28

### Security
- **Recipe list actions (H025):** reading, creating, renaming, deleting and filling recipe lists now checks
  the user's permission on the account, like the panel and the other actions. This also applies to an
  assistant's favourites tools. Thanks to @frenck for the review.
- **Diagnostics (H025, H026):** the user ID of the relay account, your cooking preferences for assistants and
  device lists of older versions are redacted.
- **Assistants (H026):** cooking status, skills, your cooking preferences and the shopping list's name reach an
  assistant only for users who may read the account.
- **Copying the shopping list (H026):** `copy_shopping_list` needs read access to the list it copies.

### Removed
- **Switching and sharing Home Assistant devices (H023):** the integration covers cooking only. IHateCooking
  talks to Home Assistant itself and needs a version with that direct connection. The two device options
  are gone, and older entries keep loading. To remove devices you shared from the cloud, clear the
  selection under "Share devices with IHateCooking" **before** you update.

### Changed
- **Photos (H025):** recipe and chat photos go through Home Assistant's public AI Task function, which also
  checks permissions.
- **Documentation (H026):** the README no longer describes sharing and switching Home Assistant devices, which
  the integration does not do any more (H023).

## [2.10.0] – 2026-12-22

### Added
- **Cooking details for the app (H006):** while a Smart is cooking, IHateCooking also receives the name of
  the device, its mode and the text of the next step.

### Changed
- **Agent in the Bot tab (H008):** the tab always shows which agent answers, and you can change it within a
  chat. Before, the choice was hidden once a default agent was set, so an old chat stayed with its old agent
  unnoticed. A new chat now starts with the default agent, not with the one last used on the device.
- **Documentation (H017):** the README, setup guides and action texts match the current behaviour:
  `image_url` accepts public addresses only, the planner can be edited, the browser helper is
  optional, and the local kitchen without a Lidl account is described. The specs H001 to H016 no
  longer list merged, released or verified work as open.
- **Development (H018):** outdated code comments and unused helpers are gone, `strings.json` matches the
  English translation, CI runs the relay acceptance on Home Assistant 2026.11 and Dependabot can read
  the Python test packages.
- **Development (H019):** CI clicks through recipes, favourites, shopping list, planner and bot in a real
  Home Assistant, against a simulated Lidl cloud that refuses every request outside the known contract.

### Fixed
- **Shopping list without a Lidl account (H020):** in the local kitchen, adding a recipe to the shopping
  list and clearing the list failed with an error. A recipe now adds its ingredients as single items,
  and adding it again creates no duplicates.
- **Lost connection (H008):** the panel says that the connection to Home Assistant was interrupted instead of
  only "Action failed".
- **Confirmation before the assistant deletes (H014):** an answer that took longer than five seconds could
  confirm its own deletion of a recipe or planner entry. The code now only works after your next message.

## [2.9.0] – 2026-12-21

### Security
- **Sync address (H011):** the connector token goes only to the project's own Cloud Functions host
  (`*.cloudfunctions.net`, https, port 443) or a local emulator. A saved foreign address is replaced
  by the default and a repair notice appears.
- **Cover download (H012):** `set_recipe_cover` with `image_url` refuses private, loopback and
  link-local targets and does not follow redirects blindly. Local files only through `image_path`.
- **Relay jobs (H013):** message, chat id and user id are length-limited; the history from a relayed
  chat is cut and stripped of speaker markers. The options text names the trust boundary.
- **Destructive AI tools (H014):** replacing a recipe, deleting a recipe and removing a planner entry
  need a one-time confirmation code from an earlier chat turn. The prompt marks fetched text as data.
- **Sign-in tokens (H015):** flow tokens expire after 15 minutes and are dropped after five wrong
  guesses. The CLI writes its secrets file with mode `0600`.
- **CI (H016):** third-party actions are pinned to commit SHAs, workflows default to read-only
  permissions, Dependabot keeps both current.

### Fixed
- **Amount of a free shopping item:** the shopping list now declares that it accepts a description, so `todo.add_item` with `description` (used as the amount) works. In 2.8.0 Home Assistant refused it with `Entity does not support setting field: description`.

## [2.8.0] – 2026-12-21

### Added
- **Free shopping items:** you can add an item that is not from a recipe to the account's shopping
  list with the to-do list's own "add item" (`todo.add_item`): the title is the name, the description
  the amount. You can tick and delete it as before. The local kitchen does the same.

### Changed
- The planner (add, move, remove) was checked live against the Monsieur Cuisine cloud.
- Development: the integration is specified in `specs/` (Spec Kit, H001-H010) with a requirement-to-test
  check in CI, test names are English, and the Home Assistant test job pins `habluetooth==7.3.0`.

## [2.7.0] – 2026-12-20

### Added
- **Devices in the app:** you choose which devices IHateCooking may show (“Geräte mit IHateCooking teilen”,
  default: none). Lights, sockets, fans, extractor hoods and the vacuum robot can be shared. Locks and
  alarms are never shared. Changes reach the app within about 10 seconds.
- **Switching from the app:** a light, socket or fan that you also tick under “Geräte, die die App schalten
  darf” can be switched on or off from the app with one tap (default: none). The switch path also
  knows the vacuum robot (start, pause, back to base). Heating is never switched on. Names that sound like a lock,
  alarm, door or gate are refused, lights are not affected.

### Changed
- The IHateCooking relay has a separate opt-in and is off by default. It requires an explicitly
  selected conversation agent and a dedicated active Home Assistant account without administrator
  rights. Chat and recipe-open requests use that account's permissions. The relay stops polling if
  the account or agent is no longer eligible.
- The README explains who operates the IHateCooking Firebase project, what data is shared, what
  the relay can do in Home Assistant, and how to disconnect it.
- The Lidl sign-in state token now uses 16 random bytes.
- The chat relay also accepts plain `http` towards `127.0.0.1`/`localhost`, like the data sync, so it
  can be tested against local Firebase emulators. Other hosts still need `https`.

### Fixed
- Deleting a recipe from the Local Kitchen editor removes the local recipe.

## [2.6.0] – 2026-12-14

### Added
- **Shopping list in step:** with IHateCooking connected and a to-do list chosen in the options
  (e.g. Bring!), new entries, ticks and removals travel both ways; the newest change wins.
- **Recipes in step:** own recipes created or changed in the Monsieur Cuisine account reach the app
  within a few minutes, list memberships within half an hour. If both sides changed, the newer wins.
  A recipe deleted in the app is not brought back by this.

## [2.5.0] – 2026-12-14

- **Send to the Smart from the app:** IHateCooking can ask Home Assistant to open a recipe on the Smart.
- **Live cooking in the app:** while the Smart cooks, step, instruction, temperature, speed and time are reported.
- **Lists and favourites:** `import_lidl_recipes` now also copies everything saved in favourites and
  recipe lists, labelled with the list names. Recipes already in the app keep their content.
- **Recipe pictures:** the account's picture address reaches the app.
- **Fixed:** saving app recipes to the Lidl account failed with `detailsImage must be a non-empty object`.
  Recipes that had been given up on are tried again.

## [2.4.0] – 2026-12-14

IHateCooking's Firebase is now the source for recipes.

- **App to Lidl:** complete recipes created in the app are saved to the Lidl account as private
  recipes, a few per update cycle. Nothing is deleted on the Lidl side.
- **Home Assistant to app:** recipes saved through the panel or the actions reach IHateCooking with
  ingredients and steps. The account's bare title list is no longer sent.
- **One-off import:** the new admin action `monsieur_cuisine_cloud.import_lidl_recipes` copies the
  account's own recipes into the connected household.

## [2.3.0] – 2026-12-14

- Connect IHateCooking from the app: a hidden page `/mc-connect` takes the connector token, asks
  an administrator to confirm, sends the full kitchen to the household and restarts the chat relay.

## [2.2.2] – 2026-12-14

- **Recipe sync:** fix two type errors in the ingredient mapping that failed the strict typing check.
  No change in behaviour.

## [2.2.1] – 2026-12-13

- **Recipe sync:** preserve catalogue ingredients stored beside heading-only ingredient groups and
  use the recipe's default serving size when syncing to Firebase.
- **App chat voice:** make Wiener lightly goofy and vary phrasing while keeping recipe facts accurate.

## [2.2.0] – 2026-12-13

- **Firebase kitchen sync:** optionally synchronize recipes, shopping items and planner entries
  with IHateCooking through the existing Firebase connector.
- **Wiener chat relay:** handle app chat through the configured Home Assistant conversation agent,
  preserve conversation context, and report live cooking status. Food-safety questions use the
  Spür-Wiener detective instructions.

## [2.1.1] – 2026-12-13

- **AI Task auto-fallback for photos:** when no preferred AI Task entity is explicitly selected in
  Home Assistant's General settings, cookbook photo scan and Bot photo analysis now automatically
  fall back to the first available vision-capable `ai_task.*` entity (e.g. `ai_task.google_ai_task`).
- **Bot input resize on error:** properly resizes the chat input textarea when restoring multi-line
  text after an error.

## [2.1.0] – 2026-12-13

- **Send photos in the Cooking Bot + 1-tap quick actions:** attach a photo (fridge, ingredients,
  cookbook page, or dish) directly in the **Bot** tab. Home Assistant's configured AI Task vision
  entity analyzes the photo and passes structured context to the bot so it directly uses its
  Monsieur Cuisine tools (`find_recipes_by_ingredients`, `save_recipe`, `add_to_shopping_list`,
  `add_to_weekly_planner`). Includes 1-tap quick chips (*Match leftovers*, *Adapt recipe*, *Import
  as recipe*) when a photo is attached.

## [2.0.1] – 2026-12-13

- **Bot tab UI fix:** replaced the overflowing fixed-height chat log + sticky input bar with a
  proper flex column so messages never scroll behind the input bar on phones.
- **Cleaner Bot header:** hides the Agent selector when a default agent is already configured
  (or only one agent exists) and condenses the chat switcher + buttons into a single compact row.

## [2.0.0] – 2026-12-13

- **Monsieur Cooking — Local-First mode (no Lidl account required):** choosing *Local kitchen*
  (`LOCAL`) during setup creates a standalone, offline-first kitchen hub inside Home Assistant
  (`KitchenStore` + `LocalMcClient`) with full recipes, lists, weekly planner, pantry matching,
  cookbook photo scan, AI remix, and local cover storage (`/api/monsieur_cuisine_cloud/cover/{id}`).
- **Optional Monsieur Cuisine Sync & Primary Source choice:** start local and connect (or
  disconnect) a Lidl / Monsieur Cuisine account at any time via **Reconfigure** without losing
  local recipes, notes, ratings, lists or planner entries. Under **Configure → Primary source &
  sync**, choose whether Home Assistant (`local_primary`), Lidl (`lidl_primary`) or local-only
  (`local_only`) leads, with automatic background synchronization (`SyncAdapter` /
  `LidlSyncAdapter`, ready for future cooking-app adapters). Existing Lidl accounts keep working
  with zero breaking changes (domain `monsieur_cuisine_cloud` and URLs `/mc-recipes`, `/mc-cooking`
  stay unchanged).
- **Personal notes, 1–5★ ratings & cook history:** every recipe card now includes a collapsible
  **Notes & rating** section stored locally in Home Assistant (`recipe_note_get`, `recipe_note_set`,
  `cook_history`), preserved across cloud syncs.
- **Branding:** sidebar and panel header renamed to **Monsieur Cooking**.

## [1.18.0] – 2026-12-12

- **Pantry & leftover matching ("What's in your fridge?"):** collapsible ingredient filter in the
  **Recipes** tab matches ingredients you have on hand against your own recipes and favourites
  (ignoring household staples like salt and oil), shows missing ingredients per dish, and lets you
  add only the missing ones to Bring!/your to-do list in one tap. Also available as the
  `find_recipes_by_ingredients` action and read-only AI tool.
- **1-Tap AI Remix:** every selected recipe card has a **Remix with Bot** menu (*Vegetarian*,
  *Faster*, *With my ingredients*, *Custom…*) that opens the **Bot** tab pre-seeded with the recipe
  and your current fridge ingredients.
- **Cookbook photo scan:** in the **New recipe** wizard, **Scan cookbook photo** uses Home
  Assistant's configured AI Task vision entity (e.g. Google Gemini, OpenAI, Ollama — no API keys in
  the integration) to extract title, times, ingredients and Monsieur Cuisine steps straight into
  the 4-step editor.
- **Test coverage:** expanded the Home Assistant harness test suite (`tests_ha/`) to 95 % total
  coverage across the integration (`quality_scale.yaml`: `test-coverage: done`, enforced in CI).

## [1.17.2] – 2026-12-12

- **Put a dish on the shopping list from its ingredients.** A button under the ingredient list sends
  the recipe to the shopping list chosen under **Configure → Shopping list**, for the number of
  servings shown (the amounts are scaled before they are added up). Without a chosen list only
  catalogue recipes go to the Lidl list. The action `add_to_shopping_list` and the AI tool take the
  same optional `servings` (one recipe only; the Lidl list always uses the recipe's own size).
  A recipe that is already on the list is not added a second time.
- **Servings with + and −.** The folded ingredient list of a recipe has a servings stepper; every
  amount follows ("400 g" at 4 servings becomes "600 g" at 6, "2 Zwiebeln" becomes "3"). Fractions such
  as 1/2 or ½ and decimal commas are read; text such as "nach Geschmack" stays as it is. This only
  changes what the panel shows, not the recipe on the Smart. `catalog_get` also returns the
  ingredients in parts (`ingredient_rows`).

## [1.17.1] – 2026-12-12

- **Panel:** the fifth tab is called **Bot** (short enough for a phone's tab bar). Its chat now
  scrolls inside its own box instead of making the page longer; new messages scroll to the end.
- **Ingredients of a dish.** Tap a recipe in the panel and a folded **Ingredients** list opens under
  it, with every amount (own recipes, catalogue and favourites). The list is fetched when you open it.
- **Quality scale:** an appliance added to the account later gets its entities on the next poll,
  without a reload; an appliance that leaves the account is removed from the device registry (an
  empty or failed answer removes nothing). Icons moved to `icons.json` (entities and actions). The
  sign-in dialog is tested in the Home Assistant harness end to end (duplicate account, wrong code,
  browser helper, paste, reauth, reconfigure): `config_flow.py` is at 100 % coverage.
- **Strict typing:** the whole integration passes `mypy --strict` (`mypy.ini`, checked in CI) and ships
  `py.typed`. Schemas use `probatio`, Home Assistant's own validation library since 2026.10.

## [1.17.0] – 2026-12-12

- **Ingredients while cooking.** The kitchen status card has a folded **Ingredients (n)** list with
  every ingredient and its total ("200 g Babyspinat", "200 g Feta"), so you can look up an amount in
  any step. It stays open when the Smart moves on. The data is the new `ingredients` attribute of
  the kitchen status sensor (not stored in the history). Catalogue recipes show it only when the
  cloud sends their ingredient names.
- **"Kochen" page, only while cooking.** A sidebar page with the live step, settings, timer and the
  ingredient list. It is added to the sidebar when a Smart starts cooking and removed when it
  stops, so it is there only during a live cook. Link to it from a dashboard card
  (`/mc-cooking`), for example one that is shown only while the kitchen status is cooking.

## [1.16.0] – 2026-12-12

- **Loadable Markdown cooking skills for AI assistants:** drop `<slug>.md` or `<slug>/SKILL.md`
  files into `<config>/monsieur_cuisine_skills/` — or create, edit and delete them directly in the
  **Cooking bot → Skills** drawer (admin only). The assistant sees only a compact skill index in
  its prompt and calls the read-only `load_skill` tool to load full instructions on demand.
- **Panel (iOS):** wrap the planner date inputs in a `.date-wrap` flex container so iOS WebKit
  cannot add padding/border outside `width: 100%` and push the field past the right edge; align the
  date text left to match the recipe dropdown.

## [1.15.1] – 2026-12-11

- **AI tools on Home Assistant 2026.12+:** initialise `MonsieurCuisineAPI` via `llm.API.__init__` so
  new `llm.API` dataclass fields (such as `requires_admin`) are populated and conversation agents
  don't fail with `AttributeError`.
- **Panel (Planner & iOS):** group the planner recipe picker by recipe lists (and favourites /
  remaining own recipes) in alphabetical order; keep the planner date picker inside the viewport on
  narrow iOS screens; and guard `customElements.define("mc-recipe-panel", ...)` against duplicate
  registration on hot reload.

## [1.15.0] – 2026-12-11

- **AI assistants.** The integration offers its recipe tools to any conversation agent (Google Gemini,
  OpenAI, Anthropic, Ollama, …): tick **Monsieur Cuisine** under **AI tools** in the agent's
  settings. Fourteen tools: search, read, save and delete recipes, read and fill the shopping list,
  read and edit the weekly planner (add, move, remove), the Smart's cooking status, open a recipe
  on the Smart, favourites. They run the integration's actions with the caller's context, so the
  same permission checks apply. No API key is part of the integration; users bring their own AI
  service.
- **Cooking bot tab** in the panel: chat with a conversation agent, with separate chats that are
  kept per Home Assistant user on the server (up to 50 chats of 200 messages). When a chat continues
  after Home Assistant has forgotten the conversation (five minutes), its recent messages go to the
  agent as context. The agent it starts with is an option.
- **Configure → AI assistants:** turn the tools on or off; choose what assistants may do (read only;
  also shopping list, favourites, plan meals and the Smart; or also create, change and delete own
  recipes); write cooking preferences that go to every assistant using the tools.
- **Weekly planner editing:** add, move and remove meals from the Planner tab, via actions
  (`add_to_weekly_planner`, `move_in_weekly_planner`, `remove_from_weekly_planner`), or through the
  AI assistant tools (`add_to_planner`, `move_planned`, `remove_planned`). `get_weekly_planner` now
  returns each row's `entry_id`.
- **`set_recipe_cover` action (admin only):** replace an own recipe's cover photo from a local file
  (`image_path`, under `allowlist_external_dirs` or `/media`) or URL (`image_url`, including LAN
  addresses), centre-cropped and resized to 1560×945 and 780×473 in-place.
- **Configure → Shopping list:** the Home Assistant to-do list that recipes go to (for example
  Bring! or Local To-do), used by the panel, `add_to_shopping_list` without `target` and the AI
  tools; how items are written (automatic, product names, or one line per ingredient); and whether
  to leave out staples such as salt, oil and dried spices.
- **Configure → Wake the Smart automatically:** the power reading below which the Smart counts as
  asleep (3 W by default).
- `save_recipe` moves amounts named in a programme step into a text step before it
  (`split_amounts`, on by default), since the Smart shows no text while a programme runs. The panel's
  editor is unchanged.
- The recipe panel and `open_recipe_on_smart` look up the Smart with the device registry's
  per-entry call (`async_get_device_by_identifier`). Home Assistant had warned that the old
  `async_get_device` call stops working in 2027.8.
- The Bring! article list is read in an executor on first use, not at import inside the event
  loop (Home Assistant logged a blocking-call warning).

## [1.14.2] – 2026-12-11

- Bring! lists: ingredients get Bring!'s article names (Babyspinat → Spinat, Gemüsebrühe → Brühe,
  Orzo → Nudeln, Eigelb → Eier), so the app sorts them into supermarket sections instead of "Eigene
  Artikel". The recipe's own wording stays next to the amount ("200 g Babyspinat"). The article list
  is vendored from Bring!'s public German catalogue; nothing is fetched at runtime.

## [1.14.1] – 2026-12-11

- Adding recipes to a Bring! list (and other shopping apps that show the description as the
  amount): the item is the plain product name ("Mehl") and the description only the amount
  ("1,08 kg"), so the app recognises the product. What was counted is kept in Home Assistant's
  storage; a product ticked off in the app starts afresh, and amounts typed by hand stay.

## [1.14.0] – 2026-12-11

- New actions for agents, scripts and MCP servers: `search_recipes`, `get_recipe`, `save_recipe`,
  `delete_recipe`, `repair_recipe`, `get_shopping_list`, `add_to_shopping_list`, `clear_shopping_list`
  and `get_weekly_planner`. They run the sidebar panel's own commands.
- Kitchen status: arrows show the previous and next step with its time, temperature and speed.
- Imported recipes: an instruction that names an amount (such as "1 TL Salz") gets its own step
  before the programme, because the Smart shows no text while a programme step is open.
- Generated covers are plain dark without a title, so the Smart's step text stays readable.
- Sending `cover` without a picture repairs a stored recipe: plain cover and amounts in their own
  steps.

## [1.13.2] – 2026-12-11

### Fixed
- Adding to the Lidl list: the cloud takes one recipe per request.

### Changed
- On the Home Assistant list, kilograms and grams (and litres and millilitres) are added
  together, and sums of 1000 or more read as kg or l.

## [1.13.1] – 2026-12-11

### Fixed
- Adding recipes to the Lidl list used an address that does not exist on the cloud host.
- Lidl's own recipes now come with their real ingredient lists on the Home Assistant list.
- One product gets one line there, whether a recipe says "Butter" or "Butter, in Stücken".

## [1.13.0] – 2026-12-11

### Added
- **Add recipes** on the Shopping tab has two checkboxes: a Home Assistant to-do list, the
  Lidl list, or both. On the Home Assistant list, equal ingredients are added together and a
  recipe added twice is not counted twice.

### Fixed
- Adding recipes to the Lidl list was refused: the serving size id must be sent as text.
- A refusal by the Lidl cloud no longer stops the Home Assistant list, and its reason is
  logged.

## [1.12.0] – 2026-12-11

### Added
- **Add recipes** on the Shopping tab: tick own recipes and favourites and put them on the
  manufacturer's shopping list, which then shows what to buy by aisle.

## [1.11.0] – 2026-12-11

### Added
- Read a catalogue recipe (official or community) with its ingredients, steps and device
  settings: panel command `catalog_get`, read only.

### Fixed
- On the iPhone app the panel header sat too low: Home Assistant and the panel both left room
  for the clock.
- After deleting recipes the list showed fewer entries per page and a wrong total.

## [1.10.0] – 2026-12-11

### Added
- **Delete recipe** for own recipes on the Recipes tab (tap twice). Like the website, it moves
  the recipe to the manufacturer's trash.

## [1.9.1] – 2026-12-11

### Fixed
- Automatic wake-up did nothing in the first quarter hour of standby, while the cloud still
  reports the Smart as connected. The plug's power reading (below 3 W) now decides, and the
  connection request is repeated while the Smart boots.

## [1.9.0] – 2026-12-11

### Added
- Optional automatic wake-up: if the Smart sits on a smart plug with a power meter, **Open on
  Smart** can switch that plug off and on when the Smart is asleep. It is offered as the last
  setup step and under **Configure**, and only acts while the plug draws less than 10 W.

### Changed
- **Configure** now opens a menu: pair the Smart, or wake it automatically.

## [1.8.2] – 2026-12-11

### Fixed
- Opening a recipe on a Smart that is off or asleep now says so and how to wake it.
- On the iPhone app the panel title no longer sits under the clock.

## [1.8.1] – 2026-12-11

### Changed
- Warmer panel background that follows the light or dark theme.

## [1.8.0] – 2026-12-11

### Added
- **New recipe** in the panel, in the four steps of the manufacturer's website: details (with
  photo, difficulty and categories), time, ingredients (with groups) and steps (manual, scale or
  roast), then a preview. Save as a draft or put it on the Smart.
- Editing an own recipe uses the same four steps, and can now change description, photo,
  difficulty and categories.

### Changed
- The link import is now called **Import from a link**.

## [1.7.1] – 2026-12-11

### Fixed
- Recipe and list names no longer show `&amp;` or other HTML codes. The Lidl cloud stores typed
  text escaped; it is now decoded when read.

## [1.7.0] – 2026-12-11

### Added
- **Edit** your own recipes in the panel: title, portions, times, ingredients and steps with
  their appliance settings, optionally with a new title cover. Recipes with details the editor
  could not keep (several portion sizes, programme settings, step ingredients) are refused.

## [1.6.0] – 2026-12-11

### Changed
- New look for the sidebar panel: warm accent colour, plain header, one-line search, two photo
  cards side by side on phones, a single **Cook** button with icon buttons for web, photo and
  remove, and compact list tiles.
- The kitchen status box is hidden while nothing is cooking, and the account picker while there
  is only one account.

## [1.5.3] – 2026-12-10

### Added
- **Put on the Smart** for drafts: the Smart shows only private recipes, so a draft can now be
  saved as private from the panel, keeping its picture.

### Changed
- Changing the photo of a draft also saves it as private. Both need a preparation and a total time.

## [1.5.2] – 2026-12-10

### Fixed
- The **Favourites** list (list 0) showed every saved recipe of all lists, in the panel, in the
  list filter, in the search's "Favourite" label and in `list_recipes_in_list`. It now holds
  only the favourites.

## [1.5.1] – 2026-12-10

### Fixed
- Generated recipe covers show ä, ö, ü, ß and accented letters instead of boxes. The integration
  now ships Noto Sans Bold (SIL Open Font License) for them.
- **Change photo** refuses recipes it could not save back completely (several portion sizes,
  several settings per step, step ingredients) instead of simplifying them.

## [1.5.0] – 2026-12-10

### Added
- **List filter** in the Recipes tab: show only your favourites or one of your lists, and search
  within it.

### Fixed
- The confirmation banner ("New photo saved", "Saved to …") now closes by itself after a few
  seconds; any message closes with a tap.

## [1.4.0] – 2026-12-10

### Changed
- Redesigned the **Monsieur Cuisine** sidebar panel and live **Kitchen status** card with a unified
  card-based layout matching the Home Assistant light and dark themes:
  - Sticky header with icon badge and a segmented pill tab bar with Material Design icons across
    **Recipes**, **Favourites**, **Shopping**, and **Planner**.
  - **Recipes** search results are now photo-first cards in a responsive grid with an inline action
    drawer, loading skeletons, and a touch-friendly overlaid photo picker for imports on iOS.
  - **Kitchen status** card shows a state-aware icon, live pulsing indicator, step pill, and
    tabular timer while cooking, collapsing to a compact single-row banner when idle.
  - **Shopping** tab has aisle icons, card-styled category/recipe sections, polished checklist rows,
    and a cleaner toolbar for copying or clearing the list.
  - **Planner** tab elevates Today's hero card, week day cards, and start-time badges, with unified
    loading and empty states across all four tabs.

## [1.3.1] – 2026-12-10

### Fixed
- Removing a recipe from the favourites no longer takes it out of your own lists as well. The
  manufacturer's removal empties every list, so the integration now puts the recipe back into
  its other lists right away.

## [1.3.0] – 2026-12-10

### Added
- **Change photo** for own recipes, on their cards in the Favourites tab and on a selected own
  recipe in the search. The photo comes from the gallery or camera (at least 1560 × 945) and is
  cropped like a new cover; the recipe is saved again with the new picture.

## [1.2.0] – 2026-12-10

### Changed
- Redesigned **Favourites** tab: list tiles with a photo collage of each list, recipe cards with
  cooking time, and loading placeholders.
- Every recipe card and every selected search result shows one chip per list (♥ Favourites and
  your own lists). A filled chip means the recipe is in that list; tap to add or remove it.

## [1.1.0] – 2026-12-10

### Added
- **Favourites** tab in the sidebar panel: favourites and own recipe lists with their recipes;
  create, rename and delete lists, remove recipes, pick a recipe for the Smart.
- **Add to list** for a selected search result.

### Fixed
- Favourites in the search ("Favourite" label) load again, through the app's encrypted list route.
  The old routes were refused, so the panel said "Your favourites could not be loaded."

## [1.0.0] – 2026-12-10
First stable release.

### Added
- Own icon (chef hat and cloud, from Material Design Icons) instead of the original's icon.

### Changed
- `list_recipes_in_list` returns a compact summary per recipe (`translation_id`, `recipe_id`,
  `name`, times, complexity, rating, `url`, `image`, `lists`, `added`) instead of the full recipe.

### Verified live
- Sign-in without the browser helper, Smart pairing (photo of the QR code), live cooking status,
  shopping list, weekly planner, private recipes with generated cover, and all recipe-list
  services (encrypted companion routes).

## [0.9.3] – 2026-12-10
### Fixed
- Recipe lists: `rename_recipe_list`, `list_recipes_in_list`, `add_recipes_to_list` and
  `remove_recipes_from_list` now use the companion app's encrypted routes
  (`api/encrypt/v1/bookmarks/customList`, `api/encrypt/v3/bookmarks/recipe[/details/...]`), with the
  app's AES/RSA wrapping, read from the Android APK. The plain website routes are refused by
  `mc-api.tecpal.com`. Favourites (list 0) use the app's `POST api/v2/bookmarks/` and a
  force-delete.

## [0.9.2] – 2026-12-10
### Fixed
- `list_recipes_in_list`: removed unsupported `sortBy` query parameters (fixed HTTP 422 code 10005)
  and added companion-app route fallback.
- `add_recipes_to_list`: added explicit `isActive` / `listId` fields and header/route fallbacks to
  resolve HTTP 400 code 10000 on `mc-api.tecpal.com`.

## [0.9.1] – 2026-12-10
### Fixed
- `rename_recipe_list`: fall back to `PATCH api/v1/bookmarks/customList` if `PUT` returns HTTP 404.
- Log the vendor's error message and validation details when bookmark/list requests fail.

## [0.9.0] – 2026-12-10
### Added
- **Custom recipe lists & favourites services:**
  - `monsieur_cuisine_cloud.list_recipe_lists` (`GET api/v1/bookmarks/customList`)
  - `monsieur_cuisine_cloud.create_recipe_list` (`POST api/v1/bookmarks/customList`)
  - `monsieur_cuisine_cloud.rename_recipe_list` (`PUT api/v1/bookmarks/customList`)
  - `monsieur_cuisine_cloud.delete_recipe_list` (`DELETE api/v1/bookmarks/customList`)
  - `monsieur_cuisine_cloud.list_recipes_in_list` (`GET api/v2/bookmarks/recipe/details/page/{p}/size/{s}`)
  - `monsieur_cuisine_cloud.add_recipes_to_list` (`POST api/v2/bookmarks/recipe`, accepts `translation_ids` or `recipe_ids`)
  - `monsieur_cuisine_cloud.remove_recipes_from_list` (`PUT api/v2/bookmarks/recipe`, accepts `translation_ids` or `recipe_ids`)

## [0.8.2] – 2026-12-10
### Fixed
- **QR detection on photos of the Smart's red LCD QR code:**
  - Added green/blue-channel contrast boost (`min(G, B)` + contrast stretch) and 3×3 box blur to
    suppress LCD pixel-grid moiré on the Monsieur Cuisine Smart's dark-red QR code.
  - Replaced fixed 1600 px tiling (which cut off corners on close-up phone photos) with multi-scale
    full-frame decoding (`1000`, `1400`, `750`, `1800`, `2200` px) plus percentage-based 65% crops.

## [0.8.1] – 2026-12-10
### Changed
- **Auto-generated cover with recipe title:** When saving a private recipe with `private: true`
  and no photo, the generated cover now renders a dark slate-teal background with a subtle border
  and centred white recipe title text (using Pillow in Home Assistant, with solid-JPEG fallback).

### Fixed
- **Pairing page buttons disabled / not clickable on iOS:**
  - Opening the pairing link from *Configure* closes the original `flow_id` when navigating away,
    leaving all buttons disabled. `pairing.js` now automatically opens a fresh options flow when
    the `flow_id` in the URL has expired.
  - Replaced programmatic `input.click()` on a hidden 1×1 `pointer-events: none` file input inside
    Shadow DOM with a native `<input type="file">` overlaid directly on the "Scan a photo" button
    so iOS Safari and the Home Assistant Companion App open the photo picker reliably on tap.

## [0.8.0] – 2026-12-10
### Added
- **Private recipes without a photo (`private: true`).** `monsieur_cuisine_cloud.send_recipe` now
  accepts `private: true` without `private_cover`, generating a plain default JPEG cover at the
  sizes required by Lidl (1560×945 details and 780×473 thumbnail) so the recipe can be opened on
  the Smart via `open_recipe_on_smart` right away.
- Recipe panel: **Save privately** works with an optional cover photo (falls back to the generated
  default cover when none is selected).

## [0.7.2] – 2026-12-10
### Fixed
- Pairing page crashed the Home Assistant iPhone app when opening the camera. The photo button now
  uses the system picker (take photo, photo library or file) without `capture`, and "Scan live" is
  hidden inside the companion app.

### Added
- `AGENTS.md`: handover notes for coding agents (layout, tests, release, lessons, open work).

## [0.7.1] – 2026-12-10
### Fixed
- Pairing page: "Scan a photo" did nothing on iPhone (Safari and the Home Assistant app). iOS ignores
  a click on a hidden file input; the input is now rendered but invisible, so the camera opens.

## [0.7.0] – 2026-12-10
### Added
- **Repair notice for an unpaired Smart.** Until a Monsieur Cuisine Smart of the account is
  paired, Home Assistant shows "Pair your Monsieur Cuisine Smart" with the steps; it disappears
  once the Smart is paired. Seen on a real device: Wi-Fi connected but cloud "DISCONNECT" until
  it was paired, then the live status arrived at once.
- README: pairing section (photo, live scan or pasted text), troubleshooting for
  "disconnected" and standby, and pairing through a coding agent from a photo of the QR code.

## [0.6.1] – 2026-12-10
### Changed
- The sign-in choice lists the browser helper first; copying the line from the developer tools
  is the alternative for everyone who doesn't want an extension. Shorter step texts.

## [0.6.0] – 2026-12-10
### Added
- **Sign in without the browser helper.** After choosing the region, the setup dialog asks how
  to sign in. "Without an extension" shows a link to the Lidl sign-in and a field for the
  address Lidl sends you to (`lidl-com.monsieur-cuisine.Companion://login/prod?code=…`), copied
  from the browser's developer tools: the whole Chrome Console line, the Network tab's
  `location` header, the address or just the code. A pasted address from an earlier attempt
  is refused. Works in any desktop browser; phones are still stopped.

### Changed
- The region and re-login steps no longer assume the browser helper; its address hint moved
  to the sign-in choice.

## [0.5.3] – 2026-12-10
### Changed
- The sign-in step's text now holds a clickable link to the Lidl sign-in. Current Home Assistant
  frontends open that window by themselves and show no "Open website" button; when the browser
  blocks the pop-up, the link is the way on. The text also says that sign-in needs a computer.

## [0.5.2] – 2026-12-10
### Fixed
- The setup dialog's sign-in link was missing in 0.5.1: Home Assistant's frontend only opens
  absolute http(s) links in that step. The link now carries the full Home Assistant address.

## [0.5.1] – 2026-12-10
### Added
- **Browser check before the Lidl sign-in.** "Open website" in the setup dialog now opens a
  page on your Home Assistant first. On iPhone, iPad, Android and in the Home Assistant app it
  explains that sign-in only works on a computer, and never opens the Lidl link (there the
  Monsieur Cuisine app would take the one-time code). In Safari or Firefox on a computer it
  warns that the helper needs Chrome, Edge or Brave. Chromium browsers go straight on to Lidl.

## [0.5.0] – 2026-12-10
Own repository, based on [MrVain74/ha-monsieur-cuisine](https://github.com/MrVain74/ha-monsieur-cuisine) 0.4.13.

### Changed
- **New domain `monsieur_cuisine_cloud`** and name "Monsieur Cuisine Cloud (unofficial)",
  so this integration can be installed next to the original without a clash.
  Services are now `monsieur_cuisine_cloud.*`; the sign-in callback moved to
  `/api/monsieur_cuisine_cloud/callback`, panel assets to `/monsieur-cuisine-cloud-assets/`.
- Requires Home Assistant 2026.11 or newer.
- German and Austrian sign-in send both the lower-case `country_code`/`language`
  (from #8) and the 0.4.x `CountryCode`/`Language` parameters.

### Added
- **Diagnostics download** with tokens, account and device IDs and recipe names removed.
- `quality_scale.yaml` with the status of every Home Assistant quality rule.
- Tests in Home Assistant's own test harness (`tests_ha/`, pytest-homeassistant-custom-component).
- Release workflow: a `v*` tag publishes a GitHub release with notes from this file.
- README sections on removal and diagnostics.

### Changed (Home Assistant conventions)
- Account data lives in `entry.runtime_data` instead of `hass.data`.
- Actions are registered once in `async_setup` and raise a translated error while no account is loaded.
- All service and calendar errors are translated (7 plain-text messages replaced).
- `PARALLEL_UPDATES` set on every platform.
- The setup dialog pre-selects the region from Home Assistant's country (Germany unless the country is Cyprus).

### Added (from open upstream pull requests)
- #8 (@Cryptoom): Cyprus English accounts, region-aware sign-in, reauth on refused JWT refresh.
- #9 (@Cryptoom): pair a Smart from its QR code, open recipes on the Smart, recipe panel, import review.
- #10 (@Cryptoom): copy the shopping list into a to-do list, tick off and delete items.
- #7 (@giuseppe-falco): live status for the MC Compact (MC0.5), per device.

### Fixed (from open upstream pull requests)
- #6 (@fight4christ): `send_recipe` picks a loaded config entry.

### Added (after 0.4.13, first released with 0.5.0)
- **Cyprus (English) accounts.** Setup and **Reconfigure** offer Cyprus / English and Germany / German. Cyprus signs in with `country_code=CY` and `language=en-CY` and reads data with `en-US`; Germany keeps `de-DE`.
- The account locale is used for shopping lists, weekly plans, recipe details and imported drafts.
- English machine instructions and fractional ingredients are imported from schema.org pages and JSON.
- With several accounts loaded, the recipe destination is selected explicitly.
- **Open a recipe on the Smart.** Pair Home Assistant with a Smart by photographing its current QR code (or pasting the QR text) in the integration's **Configure** dialog; the scanner reads dense and off-centre codes and, in compatible browsers, live camera frames. `monsieur_cuisine_cloud.open_recipe_on_smart` requests a catalogue recipe or a privately saved one (resolved through its owner's account), checks the paired connection first and waits up to 5 min 30 s for **Open** or **Deny** on the appliance. A **Recipe request** sensor reports the answer.
- **Recipe panel** (Monsieur Cuisine in the sidebar): search your own recipes, the localized catalogue, community recipes and favourites; select a result and open it on the Smart; follow the kitchen status (current recipe, step and timer) in a compact bar. The shopping list and the weekly planner have their own views (`/mc-recipes/shopping`, `/mc-recipes/planner`).
- Shopping list view grouped by supermarket aisle or by recipe, with same-named ingredients added up, staples folded into "Probably at home" and bought items into "Done".
- Weekly planner view: today's dish with picture, ingredients and a start time for a chosen ready time (in Home Assistant's 12/24-hour format), the week as day cards and a summary of dishes, cooking time and items still to buy.
- **Recipe import review.** `monsieur_cuisine_cloud.send_recipe` and the panel preview a link or recipe JSON as machine steps before anything is saved. **Save privately with image** crops a cover photo and saves a new recipe twice, as the manufacturer editor does (the first save stays a draft). English and German category and difficulty identifiers of the respective catalogue are used; a missing preparation time is reported before any upload.
- Browning instructions with one time and one temperature become a **Roast** step; English recipes keep tablespoons, teaspoons, pinches and punnets as units; imported steps keep the step names of their source.
- Recipe guides for AI assistants (`skills/monsieur-cuisine-recipes`).
- Read-only `language_check` panel command that compares account counts across request languages (see HOW-IT-WORKS, issue 4).
- **Copy the shopping list into a to-do list.** `monsieur_cuisine_cloud.copy_shopping_list` (and a control on the panel's shopping view) copies the open lines with their totals into a to-do list that stores descriptions, for example Local To-do. Repeating it adds nothing twice; a line renamed or ticked off in the target list stays that way until its amount changes, then the copied line is updated. `dry_run` reports the plan without writing. Two copies into the same list run one after the other.
- **Edit the Monsieur Cuisine shopping list from Home Assistant** through the companion app's plain shopping list routes (Android app 1.4.3): ticking a line in the to-do entity or on the panel writes it back, free items can be deleted, and the panel removes a recipe from the list or clears the list after a second tap. Removing and clearing apply only to the account and the list as shown.

### Changed
- The sign-in confirmation in Home Assistant follows the language of the Lidl account, also when the browser prefers another language.
- Browser helper 0.3.0 requires a trusted Home Assistant origin. Reload the unpacked copy in Chrome after updating it.
- Favourites try the route of the manufacturer's favourites page first and the companion app route second; a refusal is logged and retried after ten minutes.
- When the manufacturer declines a Smart request, the log records its short reason next to the HTTP status and code, without pairing credentials or device identifiers.
- The panel files are served under a path with the integration version, so browsers load a new panel after an update.
- The supermarket aisles are assigned by the integration and shared by the panel and the copy. A copy merges same-named lines.

### Fixed
- Local calendar dates stay correct at midnight and across daylight-saving transitions.
- A refused JWT refresh (HTTP 400, 401 or 403) now starts reauthentication; a server outage during the refresh is reported as a temporary error instead.
- The sign-in callback compares its one-time token in constant time.
- Recipe links reach only public websites: addresses in the home network are refused, also after a redirect (at most three, each checked) and in the connection's own name resolution. Pages are capped at 4 MB and 300 ingredient or step lines and parsed outside the event loop.
- The recipe search reads at most ten pages of own recipes, the planner calendar at most 400 days per request. A failed setup stops the live connection again. Panel and import errors are translated.

## [0.4.13] – 2026-10-14
### Added
- **Debug dump of the raw live frame.** With debug logging enabled, every live
  message is logged once as `MC-Live Rohframe: model=… extraInfo=… hexCommand=…`,
  **before** the model gate. This lets testers with other models
  (MC Compact/Connect/Plus) capture their raw data for decoding without owning a
  packet sniffer. Debug-level only; may contain device ID / recipe data, so
  anonymize before sharing.

## [0.4.12] – 2026-10-14
### Changed
- **Notification blueprint now alerts only on device-initiated events** – a step
  that ran out on its own, the whole process finishing, or the target temperature
  being reached. Step changes/cancels *you* trigger no longer notify (you're
  standing at the device anyway); detected via the previous state
  (`from_state == 'running'`). Adds a "target temperature reached" message and
  fixes a stray "None" when a step has no text. Verified against the real device.
  (Built by Code, integrated here.)

### Docs
- **Repo moved to English** for its public face: README wording, issue templates
  and the Changelog headings. The integration's in-app texts are now **English by
  default** (`strings.json`); **German ships as a translation** (`translations/de.json`).
- No core functionality change; 172 tests green.

## [0.4.11] – 2026-10-14
### Presentation
- **Eigenes Icon** (`custom_components/monsieur_cuisine_cloud/brand/icon.png` +
  `icon@2x.png`, eigenes Design, kein Hersteller-Logo) – erscheint in HACS und
  deckt zugleich den HACS-brands-Rückfallpfad ab.
- **README** mit Logo, Badges (Tests, hassfest, HACS, Release, Lizenz) und
  **„In HACS öffnen"-Button** (My-Home-Assistant, 1-Klick-Repo).
- **Issue-Vorlagen** (Fehler/Wunsch) mit Hinweis „keine Zugangsdaten/Tokens/
  Geräte-IDs posten".
- **Workflows aufgeteilt** in `tests`, `hassfest`, `hacs` – damit jeder Check
  ein eigenes (grünes) Badge hat.
- Keine Funktionsänderung; 172 Tests grün.

## [0.4.10] – 2026-10-14
### Fixed – getting CI/validation green
- **hassfest:** Übersetzungstexte dürfen **keine URLs** enthalten. Der
  Browser-Helfer-Link im Schritt `user` steht jetzt als Platzhalter
  `{helper_link}` in `strings.json`/`translations` und wird im Config-Flow über
  `description_placeholders` gefüllt (Link bleibt klickbar).
- **hassfest-Warnung** behoben: `CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)`
  in `__init__.py` (Integration hat keine YAML-Konfiguration).
- **Test-Workflow:** installiert jetzt `aiohttp` (für den Koordinator-Test
  nötig; vorher nur `pytest`).

### Note
- **HACS-Validierung** bleibt rot, bis die GitHub-**Topics** gesetzt sind und ein
  **brands**-Icon vorliegt (`brand/icon.png` oder PR an `home-assistant/brands`).
  Vermerkt in `hacs-default-checkliste.md`. Keine Funktionsänderung; **172 Tests** grün.

## [0.4.9] – 2026-10-14
### Added
- **Schritt-Text und Gesamtzahl.** Der Schritt-Sensor zeigt weiterhin die
  Nummer als Zustand, bekommt aber Attribute dazu: `text`, `schritte_gesamt`,
  `titel` und `schritt_modus`. Damit lässt sich „Schritt 8 von 8: Dampfgaren"
  anzeigen, ohne am Gerät zu stehen.
- `McClient.get_recipe(id)` holt das Rezept über **`api/v2/recipes/{id}`**.
  Der v1-Pfad liefert `servingSizes` nur mit `amount` und `id`, also ohne
  Schritte – im APK ist `UrlConstant.Recipe.RECIPES_ID` zwar auf v1 deklariert,
  wird dort aber nirgends benutzt (toter Code, der in die Irre führt).
- Der Live-Coordinator lädt das Rezept **einmal bei Rezeptwechsel** nachträglich
  und hält es im Speicher – nicht pro Frame, der Strom pusht im Sekundentakt.
  Scheitert der Abruf, bleibt es bei der blanken Schrittnummer.
- Neu: `mcbridge/steps.py` mit der reinen Auswahllogik (kein Netz, kein HA).

### Wichtig dabei – drei Stolperfallen, am echten Rezept geprüft
- **Die Gesamtzahl hängt an der Portionsgröße.** Bei „Kartoffeln kochen"
  (ID 57325) hat die 6-Portionen-Größe **7** Schritte, die anderen **8**. Blind
  `servingSizes[0]` zu nehmen zeigt irgendwann „Schritt 7 von 8". Gewählt wird
  daher nach `currentServingSizeId` aus dem Strom, sonst
  `defaultServingSizeId`, sonst die erste.
- `currentServingSizeId` passt auf `servingSizes[].id` (kleine Ordnungszahlen
  1, 2, 3) – **nicht** auf `amount` (4, 2, 6).
- `description` kann **leer** sein; dann trägt `name` den Text (Schritt
  „Dampfgaren"). Die Anzeige fällt entsprechend zurück.
- `stepIndex` aus dem Strom ist **1-basiert** und bildet direkt auf `step` ab
  (am Gerät geprüft: Dampfgar-Schritt meldete 8, `step` war 8). Rückfälle über
  `order` und die Listenposition sind eingebaut.

### Nicht übernommen
- `deviceSetting` aus dem Rezept wird **nicht** als Zustand ausgegeben, nur
  `mode` als Attribut. Es ist kein verlässliches Abbild: Beim Dampfgar-Schritt
  steht dort `temperature: 0` und `speed: null`, während das Gerät 120 °C und
  Stufe 1 fuhr. Nur `time: 900` stimmte. Ist-Werte kommen weiter aus dem Strom.

### Tests
- Neu: `tests/test_steps.py` mit 26 Fällen – Portionsgrößen-Auswahl samt
  Rückfällen, unterschiedliche Schrittzahlen je Größe, leeres `description`,
  1-basierte Zuordnung und die Attribute für den Sensor. Der Prüfstand bildet
  die Eigenheiten des echten Rezepts nach; die Logik wurde zusätzlich gegen die
  echte API-Antwort gegengeprüft. Gesamt **172 Tests**.

## [0.4.8] – 2026-10-13
### Fixed
- **„verstrichen"-Attribut der Restzeit.** Beim Countdown zeigte es die Restzeit
  statt der verstrichenen Zeit. Jetzt wird es aus **Gesamt − Rest** abgeleitet,
  wenn der Dienst keine verstrichene Zeit mitschickt (MC3.0 und MC0.5).

### Changed
- **Diagnose-Logzeilen (`MC-…`) auf `debug` gesenkt**, soweit sie Routine sind
  (Callback-Ablauf, „Einloesung erfolgreich"). Echte Fehler bleiben `warning`.
  Das Log ist im Normalbetrieb damit ruhig.

### HACS preparation
- **`hacs.json`** im Repo-Root (Anzeigename, README-Anzeige).
- **GitHub-Workflows** `.github/workflows/`: HACS-Action + hassfest (Validierung)
  und eine Test-CI (pytest).

### Added
- **Blueprint** `blueprints/automation/monsieur_cuisine_cloud/koch_benachrichtigung.yaml`:
  Push-Mitteilung bei fertigem Schritt (`step_done`) und/oder fertigem Rezept/
  Vorgang (`done`/`recipe_done`), Ziel-Dienst und Umfang wählbar.

### Tests
- `tests/test_status_frame.py` + `tests/test_live_status.py`: „verstrichen"-
  Ableitung für TLV und MC3.0. Gesamt **146 Tests**.

## [0.4.7] – 2026-10-13
### Docs
- **README und `FUNKTIONSWEISE.md` an die v0.4.6-Entitäten angepasst.** Die
  Beschreibungen nannten noch die entfernten Entitäten (Ist-Temperatur, Deckel,
  Fehlercode) und keine der neuen.
  - README: Status v0.4.7; „Live cooking status" und die Entitätenliste neu
    (Kochzustand, Betriebsart, Ziel-Temperatur, Stufe, Restzeit, Rezept, Schritt;
    Binärsensoren Vorheizen/Waage/Cloud-Verbindung). Hinweis ergänzt, dass der
    MC3.0 ein Befehls-Echo schickt – keine Messwerte (Ist-Temp/Deckel/Fehlercode).
  - `FUNKTIONSWEISE.md`: `hexCommand` beim MC3.0 als Befehls-Echo beschrieben;
    Modellunterschiede und Grenzen auf „Messwerte über die Cloud nicht verfügbar"
    aktualisiert; neue Entitätenliste und der `DONE`/`RECIPE_DONE`-Hinweis für
    Benachrichtigungen; Schritttext/Gesamtzahl als offener Punkt.
- Keine Code-Änderung; **145 Tests** unverändert grün.

## [0.4.6] – 2026-10-13
### Removed – values the cloud doesn't expose
Am Testabend mit dem echten Gerät gemessen (vier Mitschnitte, 150 Frames):
- **Ist-Temperatur**: 2 Minuten Heizen von kalt auf 100 °C – kein Byte wandert
  mit, kein Feld in `extraInfo`. Auch der Griff „Ziel 130 → 65 °C bei kochendem
  Topf" (Heizung zwangsweise aus) änderte nichts.
- **Deckel**: nicht übertragen. Selbst PAUSE und STOP stehen nicht im Rahmen.
- **Fehlercode**: „Topf zu heiß" stand auf dem Display, das Gerät kochte weiter,
  `commandType` blieb `RUNNING` – kein Feld, kein Byte.

Die drei Entitäten standen dauerhaft auf „unbekannt" und sind raus.

### Added
- **Betriebsart** (`sensor`): aus **Byte 19** des Rahmens, das der
  Geräte-Nummerierung folgt (`DeviceConstants.CookModeConstants`). Live belegt:
  1 manuell, 3 dämpfen, 5 kneten. Hier ist der Rahmen die **bessere** Quelle –
  beim Kneten schickte der Dienst `extraInfo.cookMode = 124`, einen Wert ohne
  Tabelle, während Byte 19 klar „kneten" sagte. Bei Rezepten wechselt die
  Betriebsart pro Schritt.
- **Rezept** (`sensor`): Name des laufenden Rezepts, mit Rezept-ID, Bild-URL und
  Portionsgröße als Attribute. Diese Felder schickt der Dienst nur im
  Rezeptbetrieb (`type == 1`).
- **Schritt** (`sensor`): Nummer des laufenden Rezeptschritts.
- **Vorheizen** (`binary_sensor`): aus `isPreHeat`. Der Wechsel von an auf aus
  **ist** das Signal „Zieltemperatur erreicht" – erst danach läuft der
  Schritt-Timer. Es gibt nur im Rezeptbetrieb eine Vorheizphase.
- **Waage** (`binary_sensor`): `cookMode == 17`. Das Gewicht überträgt der
  Dienst nicht, nur die Tatsache, dass gewogen wird.
- **Drehrichtung** als Attribut der Betriebsart, aus Byte 17 (im Knetprogramm
  wechselt es – Deutung als Linkslauf noch zu bestätigen).

### Notee für Automatisierungen
- Fertig-Meldung: auf `done` oder `recipe_done` hören, **nicht** auf
  `step_done` – sonst meldet es jeden Zwischenschritt. Beobachtet wurden
  `PREPARE`, `START`, `RUNNING`, `PAUSE`, `RESUME`, `STOP`, `DONE`,
  `STEP_DONE`, `STEP_STOP`, `RECIPE_DONE`.
- Zustandswechsel kommen in 1–2 s als Ereignis, dazwischen alle 10 s ein
  Herzschlag. Nach `DONE` endet der Strom.
- „Vorheizen" bleibt bei Zielen über dem Siedepunkt dauerhaft an (Dampfgaren
  mit 120 °C: der Fühler sieht nie mehr als 100 °C). Das ist korrekt.
- Im Knetprogramm schwankt die Stufe im Intervall zwischen 0 und 4.

### Tests
- 19 neue Fälle: Betriebsart aus Byte 19 (inkl. unbekannter Wert), Drehrichtung,
  der gemessene Knetschritt, Rezeptfelder, manueller Betrieb ohne Rezeptfelder,
  alle beobachteten Zustände, und dass Byte 19 den unbrauchbaren
  `cookMode = 124` schlägt. Gesamt **145 Tests**.

## [0.4.5] – 2026-10-13
### Fixed
- **Live-Status erholt sich nach langer Geräte-Pause von allein.** Beim
  Live-Test am 13.10. standen die Sensoren still: Werte eingefroren seit Stunden,
  Cloud-Verbindung „off", und erst ein Neuladen der Integration brachte sie
  zurück. Ursache war **nicht** das Gerät (es war tagelang aus und wurde erst zum
  Test eingeschaltet), sondern der Live-Strom:
  * **Kein Keepalive am gRPC-Kanal.** Liegt der Strom lange still (Gerät aus),
    kann die TCP-Verbindung unbemerkt sterben (NAT-/Idle-Timeout). Der Client
    merkte das nie – `async for` hing für immer, der Reconnect lief nie wieder an.
    Jetzt sendet der Kanal Keepalive-Pings; eine tote Verbindung fällt als Fehler
    auf und wird neu aufgebaut.
  * **Reconnect holte keinen frischen JWT.** `token()` erneuerte nur, wenn der
    Token fehlt, nicht wenn er abgelaufen ist – ein Neuaufbau wäre mit totem
    Token ins Leere gelaufen. Vor jedem Neuaufbau wird jetzt ein frischer Token
    erzwungen (der allererste Verbindungsaufbau nutzt den gespeicherten weiter).
  * **Watchdog.** Kommt über `LIVE_WATCHDOG` (15 min) keine Meldung, wird der
    Strom mit frischem Token neu aufgebaut – Sicherheitsnetz zusätzlich zum
    Keepalive. Ein sauberes Strom-Ende zieht die Wartezeit nicht hoch; nur echte
    Fehler laufen in die wachsende Backoff-Zeit.

### Tests
- Neu: `tests/test_live_reconnect.py` – Keepalive-Optionen am Kanal, Watchdog
  baut neu auf und erzwingt dabei einen frischen Token, normale Meldung wird
  verarbeitet. Gesamt **126 Tests**.

## [0.4.4] – 2026-10-13
### Added
- **Erneute Anmeldung (Reauth) ohne Löschen.** Wird die gespeicherte Sitzung
  ungültig (z. B. Passwortwechsel bei Lidl oder längere Pause), wirft der Abruf
  `ConfigEntryAuthFailed` – HA bietet jetzt einen **„Erneut anmelden"**-Knopf.
  Der Flow (`async_step_reauth` → `reauth_confirm` → Browser-Helfer-Login)
  **frischt den bestehenden Eintrag auf** statt einen zweiten anzulegen; Gerät
  und Einstellungen bleiben. Meldet sich ein **anderes** Konto an, bricht er mit
  `reauth_account_mismatch` ab. Neue Texte in `strings.json` + de/en.
- **Config-Entry-Migration (`async_migrate_entry`).** Hebt einen Eintrag beim
  Versionssprung aufs aktuelle Format, **ohne neue Anmeldung** – die Tokens
  bleiben erhalten, nur Felder ziehen um. Erster Schritt v1 → v2: `refresh_token`
  → `lidl_refresh_token`. Die reine Umzugslogik steht HA-frei in `migration.py`
  (`migrate_data`); ein Downgrade (Eintrag neuer als der Code) wird abgelehnt.

### Background
- Damit ist beantwortet, was bis dahin ungetestet war: **Ein Update der
  Integration erzwingt keine neue Anmeldung.** Die Anmeldung liegt im
  Config-Eintrag (`.storage`), den ein HACS-Update nicht anfasst; der JWT wird
  ohnehin automatisch erneuert. Die beiden neuen Bausteine sichern die zwei
  Restfälle ab: Format-Änderung (Migration) und serverseitig entzogene Sitzung
  (Reauth).

### Rule
- `McConfigFlow.VERSION` nie anheben, ohne in `migration.migrate_data` einen
  Umzug **und** einen Test zu ergänzen. Ein Test wacht darüber, dass
  `VERSION == migration.CURRENT_VERSION`.

### Tests
- Neu: `tests/test_migration.py` (v1→v2-Umzug, keine Seiteneffekte, Versions-
  Gleichheit) und `tests/test_reauth.py` (Hinweis zuerst, External Step,
  Eintrag-Auffrischung + reload, Konto-Mismatch). Gesamt **123 Tests**.

## [0.4.3] – 2026-10-13
### Docs
- **Nutzer-Doku von erledigten Entwicklungsthemen bereinigt.** In `README.md`,
  `docs/EINRICHTUNG.md` und `docs/FUNKTIONSWEISE.md` standen noch Hinweise auf
  inzwischen gelöste Probleme und entfernte Anmeldewege. Wer über HACS neu
  installiert, bekommt immer die aktuelle Version; solche Versions-Notizen
  gehören in diesen Änderungsverlauf, nicht in die Anleitung.
  - `EINRICHTUNG.md`: die beiden historischen Login-Fehler (Dialog-Hänger bis
    v0.3.2/0.3.3, Doppel-Einlösung `invalid_grant` v0.3.3) aus „Problemlösung"
    entfernt – die vier aktuellen Symptom-Punkte bleiben. „In Arbeit: Live-Status"
    entfernt (ist deployt). „Was du bekommst" um **Live-Status** (Kochzustand,
    Temperaturen, Stufe, Restzeit, Fehlercode, Deckel), **Einkaufsliste** (To-do)
    und **Wochenplaner** (Kalender) ergänzt. Verweis auf die bis 0.3.9 entfernten
    Anmeldewege gestrichen.
  - `README.md`: Status auf v0.4.3; Satz über die in 0.4.0 entfernten Wege
    (Lesezeichen/manuell) gestrichen – die Begründung für den einen Weg bleibt.
  - `FUNKTIONSWEISE.md`: „Drei Anmeldewege" → der eine Weg über den Browser-Helfer.
- Keine Code-Änderung; **114 Tests** unverändert grün.

## [0.4.2] – 2026-10-13
### Fixed
- **Die Lidl-Anmeldung öffnete sich beim Hinzufügen sofort**, ohne Vorab-Hinweis
  (Folge des Umbaus in 0.4.0: `async_step_user` gab direkt den External Step
  zurück). Wer nicht wusste, dass dafür der Browser-Helfer laufen muss, stand
  vor einer Lidl-Seite, die nichts zurückmeldet.

  Jetzt kommt zuerst ein **einzelner Hinweis-Schritt** ohne Eingabefeld:
  „Browser-Helfer bereit?" samt Installationslink. Erst nach **Absenden** folgt
  der External Step mit der Lidl-Anmeldung. Kein Menü – nur dieser eine Hinweis.

### Changed
- Der External Step heißt jetzt `login` (`async_step_login`), der Hinweis bleibt
  `user`. Die Empfangs-Adresse findet den Schritt über die `step_id`, also ohne
  Änderung am Callback.
- Texte für beide Schritte in `strings.json` und den Übersetzungen (de + en);
  der Installationslink des Helfers sitzt jetzt im Hinweis-Schritt, wo er vor
  der Anmeldung gelesen wird.

### Unchanged
- Die Doppel-Treiber-Logik aus 0.4.1 (`DATA_FLOW_FINISHING`, `_redeem_once`,
  Vortritt für den Dialog, `already_configured` als Erfolg) und die
  Empfangs-Adresse selbst: nicht angetastet.

### Tests
- Neu in `tests/test_redeem_once.py`: der erste Aufruf muss ein **Formular**
  liefern und dabei weder einen `state` anlegen noch eine Adresse öffnen; nach
  dem Absenden kommt der External Step mit `step_id="login"`; der Code läuft
  über `async_step_login` herein. Gegen 0.4.1 scheitern sie mit
  `assert 'external' == 'form'`. Gesamt **114 Tests**.

## [0.4.1] – 2026-10-13
### Fixed
- **Ersteinrichtung zeigte zwei Fehlerdialoge, obwohl sie klappte.** Der Eintrag
  wurde angelegt, danach erschienen „Invalid flow specified" auf der
  Integrationsseite und „Anmeldung nicht abgeschlossen (already_configured)" auf
  der Callback-Seite.

  Ursache war **nicht**, dass die „ein Treiber"-Logik gefehlt hätte – sie war da,
  aber ihr Signal war unzuverlässig. Die Empfangs-Adresse fragte „steht der Flow
  noch in HAs `async_progress`?". HA entfernt ihn dort aber erst, **nachdem** der
  Eintrag angelegt **und eingerichtet** ist (erster Coordinator-Abruf übers Netz
  inklusive). Das dauert länger als die zwei Sekunden Vortritt – die
  Empfangs-Adresse hielt den Dialog für untätig und lief ein zweites Mal los.
  Der zweite Durchlauf brach mit `already_configured` ab (Fehlerseite) und
  entfernte dabei den Flow, worauf der noch laufende Aufruf der Oberfläche in
  `UnknownFlow` lief („Invalid flow specified").

  Zwei Änderungen:
  * `async_step_finish` **beansprucht** den Abschluss jetzt synchron beim
    Betreten (`DATA_FLOW_FINISHING` in `hass.data`). Die Empfangs-Adresse wartet
    auf diese Markierung statt auf `async_progress` und hält sich heraus, sobald
    der Dialog angetreten ist – im Normalfall nach Millisekunden.
  * `already_configured` gilt auf der Callback-Seite als **Erfolg**, nicht als
    Fehler. Es bedeutet genau das: jemand anderes war schneller. Echte Abbrüche
    (`invalid_auth`, `cannot_connect`) bleiben Fehler.
- `McConfigFlow.async_remove()` räumt Token und Beanspruchung auf, wenn HA den
  Flow verwirft – etwa wenn der Nutzer den Dialog abbricht.

### Tests
- `tests/test_callback_flow.py`: vier neue Fälle, darunter die Reproduktion
  (Dialog hat beansprucht, Flow steht aber noch in `async_progress` → kein
  zweiter Aufruf, keine Fehlerseite) und die Beanspruchung mitten in der
  Vortrittszeit. Gegen v0.4.0 scheitern sie mit `assert 400 == 200`.
- `tests/test_redeem_once.py`: Doppel-Aufruf von `finish` ergibt **genau einen**
  Eintrag (Unique-ID-Schutz von HA im Testdoppel nachgebildet), die
  Beanspruchung wird gesetzt, `async_remove` räumt auf. Gesamt **111 Tests**.

### Known limitation
- Träte die Oberfläche erst **nach** Ablauf der Vortrittszeit an (also später als
  zwei Sekunden), könnte sie weiterhin als Zweite in den Abschluss laufen und
  einen Hinweis zeigen. Im Normalfall meldet sie sich nach Millisekunden; diese
  Lücke lässt sich ohne Eingriff in HAs Flow-Verwaltung nicht ganz schließen.

## [0.4.0] – 2026-10-13
### Changed – user-facing
- **Nur noch ein Anmeldeweg: der Browser-Helfer.** Das Auswahlmenü beim
  Hinzufügen ist weg; die Einrichtung geht direkt in den Login. Die Wege
  „Ohne Zusatzprogramm (Lesezeichen)" und „Manuell (Quelltext einfügen)" sind
  **vollständig entfernt** – sie waren in Chrome nicht zuverlässig: die
  Weiterleitung auf die App-Adresse wird dort stillschweigend verworfen, und die
  `form_post`-Seite mit dem Code ist flüchtig (Chrome unterbricht sie mit der
  „nicht sicher"-Warnung).
- `async_step_user` ist jetzt der Login-Schritt selbst (vorher `async_step_auto`
  hinter einem Menü). Wer die Integration erneut hinzufügt, landet sofort im
  gewohnten „Website öffnen".

### Removed
- Flow-Schritte `async_step_bookmark` und `async_step_manual`.
- `McLoginView` samt Lesezeichen-Hilfsseite, `LOGIN_PATH`, Eingabefeld
  `redirect_url`.
- In `mcbridge/auth.py`: der Parameter `response_mode` von `authorize_url`
  (Weg A braucht den Query-Modus, und der ist die Vorgabe) sowie `extract_code`
  und `code_from_redirect` – beide gab es nur für die entfernten Wege.
- Alle zugehörigen Texte in `strings.json` und den Übersetzungen (de + en),
  einschließlich des nun gegenstandslosen `error`-Blocks.

### Unchanged
- `McCallbackView` und `ensure_views` bleiben – Weg A braucht die
  Empfangs-Adresse, und sie muss schon während des Dialogs registriert sein.
- Einmal-Einlösung (`_redeem_once`), Vortritt für den offenen Dialog,
  Live-Status, Einkaufsliste und Wochenplaner: nicht angetastet.

### Tests
- `tests/test_auth_code.py` → `tests/test_authorize_url.py`, neu geschrieben für
  den einen Weg (Rückleit-Adresse, state, PKCE, Pflichtparameter, kein
  `response_mode`). `tests/test_redeem_once.py` prüft jetzt `async_step_user`.
  Gesamt **105 Tests**.

### Doku
- README und `docs/EINRICHTUNG.md` beschreiben nur noch den Helfer-Weg, mit der
  Begründung, warum ein Zusatzprogramm nötig ist.

## [0.3.9] – 2026-10-13
### Docs
- README aktualisiert: Live-Status-Sensoren sowie Einkaufsliste/Wochenplaner
  sind **erledigt** (vorher „geplant"); Entitätenliste und Tabelle der
  unterstützten Modelle ergänzt; Hinweis, dass die Integration nur liest und
  keine Steuerbefehle sendet.
- Neu: `docs/FUNKTIONSWEISE.md` – wie die Integration arbeitet (Modell-Abdeckung,
  Live-Status über gRPC, Einkaufsliste/Kalender, Anmeldung, Rezepte, Grenzen),
  ohne interne Details des dekompilierten App-Codes.

## [0.3.8] – 2026-10-13
### Fixed
- **`extraInfo` wurde beim MC3.0 nicht ausgewertet.** Seit 0.3.5 las
  `decode_extra_info` die Feldnamen des **MC0.5** (`temperatureValue`,
  `speedLevel`). Der MC3.0 benutzt laut App-Quellcode aber `ExtraInfoEntity`
  mit `temperature` und `speed` – beide Werte blieben deshalb leer. Jetzt
  greifen **beide** Namenssätze; `-1` gilt als „nicht vorhanden".
- **Stufe aus `extraInfo` wird nicht mehr halbiert.** Die App gibt sie
  unverändert an die Anzeige weiter (`fe/b.java`, `fe/c.java`); nur der Rohwert
  aus dem Hex-Rahmen ist ein Doppelwert. Die Halbierung bleibt dort.
- `extraInfo` mit `command != 1` wird vermerkt (die App wertet nur `1` aus),
  aber nicht verworfen.

### Docs
- Modell-Abdeckung aus dem APK geklärt: **MC3.0** (Smart) und **MC0.5**
  (Compact) sind IoT-/live-fähig, **MC2.0** und **MC1.1** nicht. Die App
  klassifiziert über die **Geräte-ID** (`MC30` ist die Vorgabe). Ein Parser mit
  zwei Zweigen deckt beide Formate ab – genau so ist `status.py` gebaut.
- Negativbefund: die App enthält **keinen** Bild-Upload und **kein** Anlegen
  von Rezepten – dieser Weg liegt in der Website-API, nicht im APK.
- Der Steuerbefehl-Katalog (`iot/v1/sendCommand`) ist als reine Referenz
  festgehalten; diese Integration sendet nichts davon.
- Die ausführlichen Befunde liegen in den (privaten) Projektunterlagen; eine
  bereinigte öffentliche Fassung folgt erst nach Freigabe.

### Security
- Georgs echte `user_id` durch einen Dummy ersetzt (`tools/grpc_status.py`
  sowie `tests/test_live_status.py`). **Hinweis:** in der bereits
  veröffentlichten Historie (Commit `31c1f1f`) steht sie noch.

### Tests
- `tests/test_live_status.py` um die MC3.0-Feldnamen erweitert (eigener
  Namenssatz, `-1` als „fehlt", fehlende Ist-Temperatur und Fehlercode,
  `command`-Vermerk). Gesamt **114 Tests**.

## [0.3.7] – 2026-10-13
### Changed
- Einkaufsliste und Wochenplaner hängen jetzt am Monsieur-Cuisine-Gerät statt
  frei zu stehen. Dadurch heißen sie eindeutig „Monsieur Cuisine Einkaufsliste"
  bzw. „… Wochenplaner" (vorher bloß „Einkaufsliste"/„Wochenplaner", was mit
  anderen Listen kollidierte) und erscheinen auf der Gerätekarte.

## [0.3.6] – 2026-10-13
### Added
- **Einkaufsliste als Aufgabenliste (`todo`).** Zeigt die Konto-Einkaufsliste in
  Home Assistant – Rezept-Zutaten und freie Einträge in einer Liste, mit Menge
  und Einheit als Text (Unicode-Brüche ½/¼ bleiben erhalten), inklusive
  abgehakt/offen. Vorerst **nur lesend**; das Abhaken im HA folgt, sobald der
  Schreib-Endpunkt am echten Konto bestätigt ist.
- **Wochenplaner als Kalender (`calendar`).** Geplante Rezepte erscheinen als
  **Ganztagstermine** (der Planer kennt nur Tagesfächer; `date` statt `datetime`,
  sonst verschiebt die Zeitzone den Eintrag auf den Vortag). Rezeptname als Titel,
  URL und Dauer in der Beschreibung. Beliebige Zeiträume werden in
  ≤1-Monats-Scheiben geholt (API-Grenze).
- `McAccountCoordinator`: ruhiger Abruf (30 min) von Einkaufsliste und
  Planer-Vorschaufenster; ein Planer-Fehler reißt die Einkaufsliste nicht mit.

## [0.3.5] – 2026-10-13
### Added
- **Live-Status beim Kochen (Push über gRPC).** `McLiveCoordinator` abonniert
  `loginDeviceStatus` auf `mc-grpc.tecpal.com`, hält den Strom offen, verbindet
  mit wachsender Wartezeit neu (5 s → 5 min) und holt den JWT vor jedem Versuch
  frisch. Kein Abrufintervall – jede Meldung wird durchgeschoben. Nur Geräte des
  Modells **MC3.0** werden gedeutet; andere Modelle werden einmal gemeldet und
  übersprungen.
- **Neue Entitäten** am bekannten Gerät: Kochzustand, Ist-Temperatur,
  Ziel-Temperatur, Stufe, Restzeit (mit `zeitmodus` countdown/stoppuhr sowie
  Gesamt- und verstrichener Zeit als Attribute), Fehlercode (Diagnose) und
  Deckel (Binärsensor).
- `mcbridge/status.proto` liegt jetzt in der Integration; `grpcio` ist als
  Anforderung im Manifest eingetragen.

### Changed
- `mcbridge/status.py` versteht jetzt **beide** Statusformen: den TLV-Rahmen der
  MC05-Kette (unverändert) **und** den festen MC3.0-Rahmen aus dem Live-Strom,
  dazu `extraInfo` als strukturierte und bevorzugte Quelle. `decode_status`
  entscheidet anhand des Inhalts, verschmilzt beide Quellen und **wirft nie** –
  was schieflief, steht in `problems`, woher ein Wert kommt, in `sources`.
- Erkenntnis aus dem APK: Die Ziel-Temperatur des MC3.0 ist ein **Index**
  (0 = aus, 1 = 37 °C, ab 2 in Fünferschritten von 40 °C) – damit erklärt sich
  der Sonderfall 37 °C. Zeiten stehen in `extraInfo` in **Millisekunden**, im
  TLV-Rahmen in Sekunden.

### Open (to confirm with a live capture)
- Startkennung des MC3.0-Rahmens (`AA 00 …` statt `5A A5`) und ob die Stufe
  wirklich halbiert werden muss – der Rohwert steht als Attribut `rohwert` am
  Stufen-Sensor.
- Der Deckel kommt bisher nur aus dem TLV-Rahmen (Tag 0x0209); in `extraInfo`
  fehlt er, der Offset im MC3.0-Rahmen ist noch unbekannt. Bis dahin bleibt der
  Binärsensor unbestimmt.

### Tests
- Neu: `tests/test_live_status.py` – protobuf-Codec (gegen die offizielle
  Serialisierung geprüft: byte-identisch), MC3.0-Rahmen, Temperatur-Index,
  `extraInfo`, die Weiche und die Gesamtkette vom Draht bis zum Status.
  Gesamt **91 Tests**.

## [0.3.4] – 2026-10-13
### Fixed
- **Login schließt jetzt zuverlässig ab (kein `invalid_grant` mehr).** Nach dem
  Fix in 0.3.3 trieben zwei Stellen den Abschluss (der offene Einrichtungsdialog
  **und** die Empfangs-Adresse), wodurch der Einmal-Code **zweimal** eingelöst
  wurde – der zweite Tausch scheiterte mit `invalid_grant`, es entstand kein
  Gerät. Die Einlösung passiert jetzt über `_redeem_once` an einem gemeinsamen
  `asyncio.Task` – garantiert **genau einmal**, auch bei parallelen Aufrufen.
  `async_step_finish` legt nur noch den Eintrag an (kein Netzverkehr); die
  Empfangs-Adresse lässt dem Dialog Vortritt.
### Tests
- Neu: `tests/test_redeem_once.py` (Einmal-Einlösung bei zwei/parallelen
  Treibern). Gesamt 45 Tests.

## [0.3.3] – 2026-10-12
### Fixed
- **Dialog-Hänger nach dem Login behoben.** Home Assistant setzt einen
  Config-Flow nach einem External Step nicht von allein fort (die Schleife in
  `async_configure` läuft nur bei `SHOW_PROGRESS_DONE` weiter, nicht bei
  `EXTERNAL_STEP_DONE`). War der Einrichtungsdialog zu, wurde der Code zwar
  angenommen, aber kein Gerät angelegt. Die Empfangs-Adresse treibt den Flow
  jetzt selbst weiter und fängt `UnknownFlow` ab.
- Callback-Seite meldet das Ergebnis ehrlich (bei Abbruch nicht mehr
  „Angemeldet").
### Changed
- Menü/Doku nach Messlage: **Browser-Helfer = empfohlen** (in Chrome der einzig
  verlässliche Weg), Lesezeichen als fehleranfällig gekennzeichnet, Manuell als
  browserunabhängige Rückfallebene (zusätzlich DevTools-Netzwerkweg).

## [0.3.2] – 2026-10-12
### Changed
- Weg **Manuell** nutzt `response_mode=form_post`: Der Code steht danach im
  Seitenquelltext und ist in Chrome zuverlässig kopierbar (die `lidl-com…`-
  Adresse zeigt Chrome nicht in der Adressleiste).

## [0.3.1] – 2026-10-12
### Added
- Diagnose-Logging (`MC-`-Zeilen) für den Anmelde-Callback.

## [0.3.0] – 2026-10-12
### Added
- Dritter Login-Weg **„Ohne Zusatzprogramm"**: Home Assistant liefert eine
  Hilfsseite mit Lesezeichen aus; dank `form_post` steht der Code auf einer
  normalen Seite. `extract_code()` erkennt Weiterleitungs-Adresse,
  Seitenquelltext oder nackten Code.

## [0.2.1] – 2026-10-12
### Fixed
- 404 am Anmelde-Callback: Empfangs-Adresse (HTTP-View) wird schon im
  Config-Flow registriert, nicht erst in `async_setup`.

## [0.2.0] – 2026-10-12
### Added
- Automatischer Login über den **Browser-Helfer** (`browser-helper/`, MV3) +
  HA-Empfangsadresse (HAs `async_external_step`). Das Add-on fängt die
  Weiterleitung über `onHeadersReceived` (Location-Header) ab.

## [0.1.0] – 2026-10-11
### Added
- Erste Fassung: Aktion `send_recipe` (schema.org/JSON → Gerät-Rezept mit
  Maschinenschritten), Schritt-Übersetzer, Sensor „Eigene Rezepte",
  Diagnose „Cloud-Verbindung", Anmelde-Dialog. Installation über HACS.

[0.3.4]: https://github.com/MrVain74/ha-monsieur-cuisine/commits/main
[0.3.3]: https://github.com/MrVain74/ha-monsieur-cuisine/commits/main
[0.3.2]: https://github.com/MrVain74/ha-monsieur-cuisine/commits/main
[0.3.1]: https://github.com/MrVain74/ha-monsieur-cuisine/commits/main
[0.3.0]: https://github.com/MrVain74/ha-monsieur-cuisine/commits/main
[0.2.1]: https://github.com/MrVain74/ha-monsieur-cuisine/commits/main
[0.2.0]: https://github.com/MrVain74/ha-monsieur-cuisine/commits/main
[0.1.0]: https://github.com/MrVain74/ha-monsieur-cuisine/commits/main
