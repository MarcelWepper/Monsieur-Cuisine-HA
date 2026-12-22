# Setup – Monsieur Cuisine for Home Assistant (Alpha)

🌐 **English** · [Deutsch](EINRICHTUNG.md)

> **Unofficial.** Not affiliated with Lidl, SilverCrest or Tecpal. Uses the
> undocumented cloud interface of the Monsieur Cuisine app – for your **own account**
> only. May break at any time if the vendor changes things. Alpha test – feedback welcome.

## What you need
- Home Assistant (current), with [HACS](https://hacs.xyz).
- A **Monsieur Cuisine account** and a **Monsieur Cuisine Smart**. Without an account,
  choose **Local Kitchen** as the region: recipes, lists and planner then stay in Home
  Assistant, and step 3 is not needed.
- **A browser on a computer** for the one-time sign-in. It does not work on
  iPhone, iPad or Android: there the Monsieur Cuisine app takes the sign-in code. The
  sign-in link from the setup dialog checks this and tells you.
- Optional: the small **browser helper** from `browser-helper/` (Chrome, Edge or Brave).
  With it the sign-in finishes by itself; without it you paste one address (step 3).

## 1. Install via HACS (custom repository)
1. HACS → top right **⋮** → **Custom repositories**.
2. Repository: `https://github.com/MarcelWepper/Monsieur-Cuisine-HA`, category **Integration**, add.
3. In HACS, search for **"Monsieur Cuisine"** and **download** it.
4. **Restart Home Assistant**.

## 2. Add the integration
1. Settings → **Devices & Services** → **Add Integration**.
2. Search for **"Monsieur Cuisine"** and select it.

## 3. Sign in with Lidl
Lidl sends the sign-in code only to an address built into the vendor app
(`lidl-com.monsieur-cuisine.Companion://login/prod?code=…`). A browser cannot
open it, so the code has to reach Home Assistant another way. Choose your
account region, press **Submit**, then pick one of two routes. Both need a
computer: on iPhone, iPad or Android the Monsieur Cuisine app takes the code.

### Without an extension (paste the address)
1. Choose **Without an extension** and open the **Lidl sign-in** link from the dialog.
2. In the new tab, open the developer tools (Chrome **⌥⌘I** / **F12**; Safari:
   Develop → Show Web Inspector) and choose **Console**.
3. Sign in with your **e-mail, password and captcha**. If the browser offers to
   open the Monsieur Cuisine app, choose **Cancel**.
4. Copy the red line `Failed to launch 'lidl-com.monsieur-cuisine.Companion://…'`
   (or just the address in it) and paste it into the dialog. No red line? Tick
   **Preserve log** in the **Network** tab, sign in again and copy the
   **location** response header of the last `accounts.lidl.com` request.
5. The code is valid once and for a few minutes only; paste it right away.

### With the browser helper (finishes by itself)
1. Install the **browser helper** once – guide in
   [`../browser-helper/README.md`](../browser-helper/README.md), about a minute.
2. Save the Home Assistant address shown in the dialog in the helper's options.
3. Choose **With the browser helper**. A window with the Lidl sign-in opens (if
   the browser blocks the pop-up, click the link in the dialog). Sign in.
4. The helper hands the code to Home Assistant; the dialog **closes on its own**.

The helper may only read redirects from `accounts.lidl.com` and nothing else.
Your password and captcha stay entirely between you and Lidl.

### Verify a Cyprus account

If you have an existing integration entry, keep it and use **Reconfigure** to select Cyprus. After sign-in, compare a known recipe ingredient and a custom item with the app's shopping list, including their checked status. Open the HA calendar on a date with a known planned recipe. Set the HA time zone to **Asia/Nicosia** if that is your home time zone. An unavailable source indicates a failed read. A successful read with zero items is an empty list.

For an English import, run **monsieur_cuisine_cloud.send_recipe** with **dry_run: true** first. A schema.org page or JSON recipe with “30 sec/speed 5” previews a 30-second mixing step. A normal baking instruction stays text. Cups and spoons stay with the ingredient name. New drafts use en-US. Updating an existing recipe retains its stored locale. Source text is imported in its original language. Meals can also be added, moved and removed in the weekly planner.

## 4. What you get
- **Device "Monsieur Cuisine Smart"** with:
  - **Live cooking status** (MC Smart): cooking state, operating mode, target
    temperature, speed, remaining time, recipe (name/image/ID) and step number,
    plus the binary sensors **Pre-heating** and **Scale active**. While the device
    is off, the live sensors read "unavailable".
    *(Actual temperature, lid and error code are **not** available via the cloud on
    the MC3.0 – see [How it works](HOW-IT-WORKS.md).)*
  - Diagnostic **Cloud connection** (connected/disconnected).
  - Sensor **Own recipes** (count).
- **Shopping list** as a to-do list and **Weekly planner** as a calendar from your
  account. Lines can be ticked off and free items deleted; meals can be added,
  moved and removed in the planner.
- **Action "Send recipe to Monsieur Cuisine"** (`monsieur_cuisine_cloud.send_recipe`):
  converts a recipe web page (schema.org, e.g. Chefkoch/Mealie) into a device
  recipe with machine steps.

## Troubleshooting
- **"Login failed":** The `code` is valid only briefly. Cancel the dialog and
  restart the sign-in.
- **Dialog stays on the sign-in step:** If you chose the browser helper, it is
  not installed or not active. Install it, or start again and choose **Without an extension**.
- **"Connection failed":** Network/cloud not reachable right now – try again later.
- **Cloud connection shows disconnected while cooking updates arrive.** Compare the time of the last device update with the cloud device-list reading. The two sources update independently.

## Privacy
- **No credentials** are stored – only the cloud session tokens (in the HA entry).
  Each user uses their **own account**. The captcha is never bypassed.

## Preview a recipe from the iPhone share sheet

On iOS 17 or later, open Shortcuts and create a shortcut that accepts **URLs** from the share sheet. Add a **Dictionary** with the text key `url` set to the shared URL and the Boolean key `dry_run` set to true. In the Home Assistant **Perform action** step, select your server, choose `monsieur_cuisine_cloud.send_recipe`, and use that dictionary for the action data. If several Monsieur Cuisine accounts are loaded, add the chosen account's `config_entry_id`. Use **Show Result** to read the returned preview and warnings. Sharing a recipe this way leaves it available for review before you decide to save a draft. [HA Companion shortcut setup](https://companion.home-assistant.io/docs/integrations/siri-shortcuts/)
