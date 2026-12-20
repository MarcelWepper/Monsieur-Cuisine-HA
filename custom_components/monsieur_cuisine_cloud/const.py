"""Konstanten der Monsieur-Cuisine-Integration."""
from datetime import timedelta

DOMAIN = "monsieur_cuisine_cloud"
CONF_MODE = "mode"
MODE_LOCAL = "local"
MODE_LIDL = "lidl"
CONF_REGION = "region"
# Lidl sign-in and the recipe catalogue use different English locale codes.
LOGIN_LANGUAGES = {"CY": "en-CY", "DE": "de-DE"}
CLOUD_LANGUAGES = {"CY": "en-US", "DE": "de-DE", "LOCAL": "de-DE"}
REGION_LABELS = {"LOCAL": "Local Kitchen (Monsieur Cooking — no account)", "CY": "Cyprus (English)", "DE": "Deutschland (Deutsch)"}
LEGACY_REGION = "DE"
COVER_PATH = f"/api/{DOMAIN}/cover"

# Anmeldung (Tecpal-Sitzung aus dem Lidl-Login)
CONF_JWT = "jwt"
CONF_USER_ID = "user_id"
CONF_COMPANION_APP_ID = "companion_app_id"
CONF_LIDL_REFRESH_TOKEN = "lidl_refresh_token"
CONF_REFRESH_TOKEN = "refresh_token"  # alt (v1), nur zur Abwärtskompatibilität

UPDATE_INTERVAL = timedelta(minutes=15)

# Refresh the account while the grocery list is in use.
DATA_ACCOUNT = "account"
ACCOUNT_UPDATE_INTERVAL = timedelta(minutes=2)
# Wochenplaner-Vorschaufenster (Tage ab heute) für den Zustand des Kalenders.
# Die API erlaubt höchstens ~1 Monat Spanne, deshalb unter 31 bleiben.
PLANNER_WINDOW_DAYS = 30

# Live-Status über gRPC (Push, kein Abruf-Intervall)
DATA_LIVE = "live"
# Nur dieses Modell liefert einen Rahmen, den wir deuten können.
LIVE_MODEL = "MC3.0"
# Modelle, deren Live-Status gedeutet wird (MC0.5 = Compact, über extraInfo).
LIVE_MODELS = ("MC3.0", "MC0.5")
# Wiederverbinden mit wachsender Wartezeit (Sekunden)
LIVE_RETRY_START = 5
LIVE_RETRY_MAX = 300
# Nach so langer Stille gilt der Live-Status als veraltet (das Gerät schaltet
# sich selbst ab, dann kommt einfach nichts mehr).
LIVE_STALE_AFTER = timedelta(minutes=10)
# Kommt so lange keine Meldung, bauen wir den Strom mit frischem Token neu auf.
# Sicherheitsnetz zusätzlich zum Keepalive: fängt den Fall ab, dass die
# Verbindung zwar lebt, der Dienst aber nach langer Geräte-Pause nichts mehr
# schickt. Großzügig gewählt, damit ein ruhender Strom nicht ständig neu
# aufgebaut wird.
LIVE_WATCHDOG = timedelta(minutes=15)

SERVICE_SEND_RECIPE = "send_recipe"
SERVICE_OPEN_RECIPE = "open_recipe_on_smart"
# Lights, sockets and fans the app may switch. Empty by default: nothing switches until the household allows it.
CONF_SWITCHABLE_DEVICES = "switchable_device_ids"
SERVICE_COPY_SHOPPING = "copy_shopping_list"
SERVICE_LIST_RECIPE_LISTS = "list_recipe_lists"
SERVICE_CREATE_RECIPE_LIST = "create_recipe_list"
SERVICE_RENAME_RECIPE_LIST = "rename_recipe_list"
SERVICE_DELETE_RECIPE_LIST = "delete_recipe_list"
SERVICE_LIST_RECIPES_IN_LIST = "list_recipes_in_list"
SERVICE_ADD_RECIPES_TO_LIST = "add_recipes_to_list"
SERVICE_REMOVE_RECIPES_FROM_LIST = "remove_recipes_from_list"
CONF_SMART_PAIRINGS = "smart_pairings"
# Options: wake a sleeping Smart through its smart plug.
CONF_WAKE = "wake_smart"
CONF_WAKE_SWITCH = "wake_switch"
PAIR_PANEL = "mc-smart-pairing"
PAIR_QR_FIELD = "smart_pairing_qr"
ATTR_URL = "url"
ATTR_RECIPE = "recipe"
ATTR_RECIPE_ID = "recipe_id"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_DRY_RUN = "dry_run"
ATTR_PRIVATE = "private"
ATTR_CONNECT_IF_NEEDED = "connect_if_needed"

EVENT_RECIPE_SENT = f"{DOMAIN}_recipe_sent"

# Login über den Browser-Helfer:
# Die Empfangs-Adresse, an die der Helfer den `code` schickt.
CALLBACK_PATH = f"/api/{DOMAIN}/callback"
# Page behind the setup dialog's "Open website" link: checks the browser, then forwards to Lidl.
START_PATH = f"/api/{DOMAIN}/start"
# Pending sign-ins map a flow ID to its token and selected Lidl language.
DATA_FLOW_TOKENS = "flow_tokens"
# Sign-in link per running setup dialog, served by the start page.
DATA_FLOW_STARTS = "flow_starts"
# Flow-IDs, bei denen der Abschluss-Schritt schon betreten wurde. Nötig, weil
# Dialog und Empfangs-Adresse ihn beide aufrufen könnten: wer zuerst drin ist,
# beansprucht ihn, der andere hält sich still raus.
DATA_FLOW_FINISHING = "flow_finishing"
# Merker, dass die Empfangs-Adresse (HTTP-View) registriert ist
DATA_VIEW_REGISTERED = "view_registered"

# Options for AI assistants (1.15.0): the recipe tools any conversation agent can use, and the
# to-do list (for example Bring!) that recipes go to.
CONF_AI_TOOLS = "ai_tools"
CONF_AI_ACCESS = "ai_access"          # read | shopping | full
CONF_AI_INSTRUCTIONS = "ai_instructions"
CONF_CHAT_AGENT = "chat_agent"        # default agent of the Cooking bot tab
CONF_SHOPPING_LIST = "shopping_list"
CONF_LIST_STYLE = "list_style"        # auto | products | lines
CONF_SKIP_STAPLES = "skip_staples"
CONF_ASLEEP_WATTS = "asleep_watts"
AI_ACCESS_LEVELS = ("read", "shopping", "full")
LIST_STYLES = ("auto", "products", "lines")
CONF_SYNC_MODE = "sync_mode"
SYNC_MODE_LOCAL_PRIMARY = "local_primary"
SYNC_MODE_LIDL_PRIMARY = "lidl_primary"
SYNC_MODE_LOCAL_ONLY = "local_only"
SYNC_MODES = (SYNC_MODE_LOCAL_PRIMARY, SYNC_MODE_LIDL_PRIMARY, SYNC_MODE_LOCAL_ONLY)
CONF_RELAY_ENABLED = "relay_enabled"
CONF_RELAY_AGENT = "relay_agent"
CONF_RELAY_USER = "relay_user"
CONF_FIREBASE_URL = "firebase_sync_url"
CONF_FIREBASE_TOKEN = "firebase_connector_token"
CONF_SHARED_DEVICES = "shared_device_ids"
SERVICE_SYNC_FIREBASE = "sync_firebase"
