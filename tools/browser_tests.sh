#!/bin/sh
# Browser tests without installing Node: Python's Playwright package brings its own Node driver.
# First run sets up .pwvenv (ignored by git) and downloads Chromium to Playwright's cache.
set -e
cd "$(dirname "$0")/.."
VENV=.pwvenv
if [ ! -x "$VENV/bin/playwright" ]; then
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q playwright==1.58.0
  "$VENV/bin/playwright" install chromium
fi
DRIVER=$("$VENV/bin/python" -c "import pathlib, playwright; print(pathlib.Path(playwright.__file__).parent / 'driver')")
# The tests require("playwright"); the driver package is that module.
mkdir -p "$VENV/node_modules"
ln -sfn "$DRIVER/package" "$VENV/node_modules/playwright"
# Optional local photo of the Smart's QR code (never in the repository); the test skips without it.
QR_PHOTO="$HOME/.config/mc-dev/qr-test/smart-pairing-expired.jpg"
[ -f "$QR_PHOTO" ] && export MC_QR_PHOTO="${MC_QR_PHOTO:-$QR_PHOTO}"
NODE_PATH="$VENV/node_modules" "$DRIVER/node" --test tests/browser_helper.test.mjs \
  tests/recipe_panel_browser.cjs tests/kitchen_card_browser.cjs tests/chat_tab_browser.cjs tests/cooking_page_browser.cjs tests/recipe_ingredients_browser.cjs tests/pantry_remix_photo_browser.cjs tests/pairing_photo_browser.cjs tests/full_ui_browser.cjs "$@"
