import "./kitchen.js";
import {prepareCover} from "./cover.js";

const base = "/mc-recipes";

const words = {
  planner: ["Weekly planner", "Wochenplan"], own: ["Own recipe", "Eigenes Rezept"],
  planRecipe: ["Recipe", "Rezept"], planDate: ["Date", "Datum"],
  planAdd: ["Add", "Planen"], planMove: ["Move", "Verschieben"],
  planner_write_failed: ["Monsieur Cuisine did not accept the planner change.", "Monsieur Cuisine hat die Wochenplan-Änderung nicht angenommen."], importLink: ["Import from a link", "Aus Link importieren"],
  found: ["Results", "Treffer"], planEmpty: ["No planned recipes in the next 30 days.", "Keine geplanten Rezepte in den nächsten 30 Tagen."],
  planner_unavailable: ["Weekly planner unavailable", "Wochenplan nicht verfügbar"],
  photo: ["Cover image (optional, at least 1560 × 945)", "Titelbild (optional, mindestens 1560 × 945)"],
  crop: ["Crop position", "Bildausschnitt"], ai: ["AI-generated image", "KI-generiertes Bild"],
  privateSave: ["Save privately", "Privat speichern"],
  privateSaveImage: ["Save privately with image", "Privat mit Bild speichern"],
  privateDone: ["Private recipe verified", "Privates Rezept geprüft"],
  editRecipe: ["Recipe data (JSON)", "Rezeptdaten (JSON)"], recheck: ["Review changes", "Änderungen prüfen"],
  invalid_cover: ["Choose a photo of at least 1560 × 945 pixels, up to 16 MB.", "Wähle ein Foto mit mindestens 1560 × 945 Pixeln und höchstens 16 MB."],
  web: ["View recipe online", "Rezept im Web ansehen"],
  favoritesFailed: ["Your favourites could not be loaded.", "Deine Favoriten konnten nicht geladen werden."],
  official: ["MC Official", "MC Original"], community: ["Community", "Community"], catalog: ["Catalogue", "Katalog"],
  favorite: ["Favourite", "Favorit"], lists: ["Favourites", "Favoriten"], favorites: ["Favourites", "Favoriten"],
  tabChat: ["Bot", "Bot"], chatNew: ["New chat", "Neuer Chat"], chatPick: ["Chat", "Chat"],
  chatAgent: ["Agent", "Agent"], chatSend: ["Send", "Senden"], chatDelete: ["Delete chat", "Chat löschen"],
  chatConfirm: ["Tap again to delete", "Zum Löschen nochmal tippen"], chatThinking: ["Thinking …", "Denkt nach …"],
  chatPlaceholder: ["Ask the bot …", "Frag den Bot …"],
  chatEmpty: ["Ask for a recipe, put one on the shopping list, or ask what comes next while cooking.",
    "Frag nach einem Rezept, setz eins auf die Einkaufsliste oder frag beim Kochen, was als Nächstes kommt."],
  chatNoAgent: ["No conversation agent yet. Add one under Settings → Voice assistants (for example Google Gemini or OpenAI), tick Monsieur Cuisine under its AI tools, and choose it under Configure → AI assistants.",
    "Noch kein Gesprächsagent. Leg unter Einstellungen → Sprachassistenten einen an (zum Beispiel Google Gemini oder OpenAI), hake bei seinen KI-Werkzeugen Monsieur Cuisine an und wähle ihn unter Konfigurieren → KI-Assistenten."],
  chat_not_found: ["This chat no longer exists.", "Diesen Chat gibt es nicht mehr."],
  chat_agent_missing: ["The chosen agent is not available.", "Der gewählte Agent ist nicht verfügbar."],
  chat_needs_user: ["Chats need a signed-in user.", "Chats brauchen einen angemeldeten Benutzer."],
  tabShopping: ["Shopping", "Einkauf"], tabPlanner: ["Planner", "Wochenplan"], list: ["List", "Liste"], newList: ["New list", "Neue Liste"], renameList: ["Rename", "Umbenennen"],
  deleteList: ["Delete list", "Liste löschen"], listName: ["List name", "Listenname"], saveList: ["Save", "Speichern"],
  cancel: ["Cancel", "Abbrechen"], removeFromList: ["Remove from list", "Von der Liste nehmen"],
  addToList: ["Add to list", "Zur Liste hinzufügen"], addedToList: ["Saved to", "Gespeichert in"],
  removedFromList: ["Removed from", "Entfernt aus"], all: ["All", "Alle"], listFilter: ["Show list", "Liste anzeigen"], changePhoto: ["Change photo", "Foto ändern"],
  photoChanged: ["New photo saved", "Neues Foto gespeichert"], toSmart: ["Put on the Smart", "Auf den Smart bringen"], cook: ["Cook", "Kochen"],
  deleteRecipe: ["Delete recipe", "Rezept löschen"], recipeDeleted: ["Deleted", "Gelöscht"],
  recipe_delete_failed: ["The recipe was not deleted. Check My Recipes and try again.", "Das Rezept wurde nicht gelöscht. Bitte Meine Rezepte prüfen und erneut versuchen."],
  editOwn: ["Edit", "Bearbeiten"], editTitle: ["Edit recipe", "Rezept bearbeiten"], recipeName: ["Title", "Titel"],
  portions: ["Portions", "Portionen"], unitName: ["Unit", "Einheit"], prepMin: ["Preparation (min)", "Vorbereitung (Min.)"],
  totalMin: ["Total (min)", "Gesamt (Min.)"], steps: ["Steps", "Schritte"], step: ["Step", "Schritt"],
  amount: ["Amount", "Menge"], ingredient: ["Ingredient", "Zutat"], addIngredient: ["Ingredient", "Zutat"],
  addStep: ["Step", "Schritt"], stepTitle: ["Heading", "Überschrift"], instruction: ["Instruction", "Anleitung"],
  addSetting: ["Appliance setting", "Geräteeinstellung"], dropSetting: ["Remove setting", "Einstellung entfernen"],
  minutes: ["Min.", "Min."], seconds: ["Sec.", "Sek."], speed: ["Speed", "Stufe"], grams: ["Grams", "Gramm"],
  reverse: ["Reverse", "Linkslauf"], moveUp: ["Move up", "Nach oben"], groupName: ["Group", "Gruppe"],
  newCover: ["Draw a new plain cover (replaces the picture)", "Neues schlichtes Titelbild zeichnen (ersetzt das Bild)"],
  saveRecipe: ["Save recipe", "Rezept speichern"], edited: ["Recipe saved", "Rezept gespeichert"], mode_customized: ["Manual", "Manuell"], mode_scale: ["Scale", "Waage"],
  mode_roasting: ["Roast", "Anbraten"],
  newRecipe: ["New recipe", "Neues Rezept"], recipeDetails: ["Details", "Details"], timeStep: ["Time", "Zeit"],
  shortText: ["Short description", "Kurzbeschreibung"], namePlaceholder: ["Give the recipe a name", "Gib dem Rezept einen Namen"],
  choosePhoto: ["Choose a photo", "Foto wählen"], autoCover: ["Without a photo, the recipe gets a plain cover.", "Ohne Foto bekommt das Rezept ein schlichtes Titelbild."],
  difficulty: ["Difficulty", "Schwierigkeit"], category: ["Category", "Kategorie"], addGroup: ["New group", "Neue Gruppe"],
  prepHint: ["Time needed to prepare the ingredients.", "Die benötigte Vorbereitungszeit für die Zutaten."],
  totalHint: ["Total time, preparation and cooking.", "Die gesamte Zubereitungszeit (Vorbereitung und Kochen)."],
  saveDraft: ["Save draft", "Entwurf speichern"], stillMissing: ["Still missing:", "Es fehlt noch:"],
  needName: ["a title", "ein Titel"], needTimes: ["both times", "beide Zeiten"], needIngredient: ["an ingredient", "eine Zutat"], needStep: ["a step", "ein Schritt"],
  createdIncomplete: ["Saved as a draft only. Open it with the pencil and try again; don't create it a second time.", "Nur als Entwurf gespeichert. Öffne es mit dem Stift und versuche es erneut; lege es nicht ein zweites Mal an."],
  connection_required: ["Wake the Smart (switch it on or turn the knob), tick “Allow HA to take over an active phone connection” and tap again.", "Wecke den Smart (einschalten oder am Knopf drehen), setze den Haken, dass HA eine aktive Handyverbindung übernehmen darf, und tippe erneut."],
  connect_rejected: ["The Smart can't be reached. It is usually off or asleep: switch it on or turn the knob, wait a few seconds and tap again.", "Der Smart ist nicht erreichbar. Meist ist er aus oder im Ruhezustand: einschalten oder am Knopf drehen, ein paar Sekunden warten und erneut tippen."],
  connection_unconfirmed: ["The Smart didn't answer, so nothing was sent. Switch it on or turn the knob and try again.", "Der Smart hat nicht geantwortet, nichts wurde gesendet. Schalte ihn ein oder dreh am Knopf und versuche es erneut."],
  private_needs_content: ["A recipe for the Smart needs at least one ingredient and one step.", "Ein Rezept für den Smart braucht mindestens eine Zutat und einen Schritt."],
  edit_would_lose_data: ["This recipe has extra portion sizes or step details that would be lost. Edit it in the Monsieur Cuisine app.", "Dieses Rezept hat weitere Portionsgrößen oder Schrittdetails, die verloren gingen. Bearbeite es in der Monsieur-Cuisine-App."],
  onSmart: ["Now in My Recipes on the Smart", "Jetzt unter Meine Rezepte auf dem Smart"],
  photo_would_lose_data: ["This recipe has extra portion sizes or step details that would be lost. Change its photo in the Monsieur Cuisine app.", "Dieses Rezept hat weitere Portionsgrößen oder Schrittdetails, die verloren gingen. Ändere das Foto in der Monsieur-Cuisine-App."], saveTo: ["Save to", "Speichern in"], inLists: ["Lists", "Listen"],
  recipeOne: ["recipe", "Rezept"], recipeMany: ["recipes", "Rezepte"], remove: ["Remove", "Entfernen"],
  favEmpty: ["No favourites yet. Find a recipe under Recipes and tap ♥ Favourites.", "Noch keine Favoriten. Such ein Rezept unter Rezepte und tippe auf ♥ Favoriten."],
  listNoRecipes: ["No recipes in this list yet. Add them from the search under Recipes.", "Noch keine Rezepte in dieser Liste. Füge sie über die Suche unter Rezepte hinzu."],
  list_write_failed: ["Monsieur Cuisine did not accept the list change. The lists were reloaded.", "Monsieur Cuisine hat die Listenänderung nicht angenommen. Die Listen wurden neu geladen."],
  missing: ["Unavailable", "Nicht verfügbar"],
  shopping: ["Shopping list", "Einkaufsliste"], categories: ["By category", "Nach Kategorie"],
  recipes: ["By recipe", "Nach Rezept"], other: ["Other", "Sonstiges"],
  bought: ["Bought", "Gekauft"], needed: ["Still needed", "Noch offen"],
  listEmpty: ["Your shopping list is empty.", "Deine Einkaufsliste ist leer."],
  addRecipes: ["Add recipes", "Rezepte hinzufügen"], pickFilter: ["Filter recipes", "Rezepte filtern"],
  pickAdd: ["Add to shopping list", "Auf die Einkaufsliste"], onList: ["On the list", "Auf der Liste"],
  pickAdded: ["Recipes added", "Rezepte hinzugefügt"], pickFailed: ["not added", "nicht hinzugefügt"],
  pickNone: ["No recipes found.", "Keine Rezepte gefunden."],
  toLidl: ["Lidl list (Monsieur Cuisine)", "Lidl-Liste (Monsieur Cuisine)"], openList: ["Open", "Öffnen"],
  noLocal: ["No to-do list in Home Assistant yet", "Noch keine To-do-Liste in Home Assistant"],
  localDone: ["entries added or updated", "Einträge ergänzt oder geändert"], lidlDone: ["recipes on the Lidl list", "Rezepte auf der Lidl-Liste"],
  lidlRefused: ["Lidl did not accept the recipes", "Lidl hat die Rezepte nicht angenommen"],
  fromSteps: ["recipes read from the cooking steps, please check", "Rezepte aus den Kochschritten gelesen, bitte prüfen"],
  shopping_full: ["The list holds at most 50 recipes.", "Die Liste fasst höchstens 50 Rezepte."],
  shopping_unavailable: ["Shopping list unavailable", "Einkaufsliste nicht verfügbar"],
  account: ["Account", "Konto"], device: ["Smart", "Smart"], choose: ["Choose…", "Auswählen…"],
  title: ["Recipes", "Rezepte"], search: ["Search", "Suchen"], query: ["Recipe title", "Rezepttitel"],
  empty: ["No recipes found.", "Keine Rezepte gefunden."], more: ["Next", "Weiter"], back: ["Back", "Zurück"],
  open: ["Open on Smart", "Auf dem Smart öffnen"], draft: ["Draft", "Entwurf"],
  switch: ["Allow HA to take over an active phone connection", "HA darf eine aktive Handyverbindung übernehmen"],
  link: ["Recipe link", "Rezeptlink"], preview: ["Preview", "Vorschau"], save: ["Save as draft", "Als Entwurf speichern"],
  connecting: ["Checking the connection to the Smart…", "Verbindung zum Smart wird geprüft…"],
  connectingWake: ["Connecting to the Smart… If it is asleep, it is woken first; that takes about 2 minutes.", "Verbindung zum Smart… Schläft er, wird er zuerst geweckt; das dauert etwa 2 Minuten."],
  awaiting_confirmation: ["Confirm on the Smart", "Bitte am Smart bestätigen"],
  accepted: ["Accepted on Smart", "Am Smart bestätigt"], declined: ["Declined on Smart", "Am Smart abgelehnt"],
  no_reply: ["No reply from Smart", "Keine Antwort vom Smart"], delivery_unknown: ["Delivery unknown", "Versand ungeklärt"],
  request_failed: ["Request failed", "Anfrage fehlgeschlagen"], stale: ["Previous request", "Frühere Anfrage"],
  unknown: ["Status unavailable", "Status unbekannt"], saved: ["Draft saved", "Entwurf gespeichert"],
  editor: ["Add a photo and finish privately in the recipe editor.", "Im Rezepteditor ein Foto ergänzen und privat fertigstellen."],
  check: ["Check your drafts before another save", "Vor erneutem Speichern deine Entwürfe prüfen"],
  compare: ["Find drafts with this title", "Entwürfe mit diesem Titel suchen"],
  reviewed: ["I checked my drafts", "Ich habe meine Entwürfe geprüft"],
  preview_expired: ["Preview the recipe again before saving.", "Bitte vor dem Speichern erneut die Vorschau öffnen."],
  recipe_list_unavailable: ["Your recipe list could not be loaded. Try searching again.", "Deine Rezeptliste konnte nicht geladen werden. Bitte suche erneut."],
  recipe_page_unavailable: ["The recipe page could not be loaded.", "Die Rezeptseite konnte nicht geladen werden."],
  recipe_times_required: ["Add a preparation time and a total time of at least 1 minute (prepTime, totalTime) to the recipe data, then review the changes again.", "Bitte in den Rezeptdaten eine Vorbereitungszeit und eine Gesamtzeit von mindestens 1 Minute ergänzen (prepTime, totalTime) und die Änderungen erneut prüfen."],
  recipe_page_too_large: ["The recipe page is too large to import.", "Die Rezeptseite ist zu groß für den Import."],
  draft_changed: ["Refresh your drafts.", "Bitte deine Entwürfe erneut abrufen."],
  draft_journal_unavailable: ["Draft recovery is unavailable.", "Der Entwurfsabgleich ist nicht verfügbar."],
  draft_unknown: ["Check the account for the draft.", "Bitte prüfe die Entwürfe im Konto."],
  connection_lost: ["The connection to Home Assistant was interrupted. Check whether your request arrived, then try again.",
    "Die Verbindung zu Home Assistant war unterbrochen. Prüfe, ob deine Anfrage angekommen ist, und versuch es dann noch einmal."],
  none: ["No accessible account", "Kein zugängliches Konto"], failed: ["Action failed", "Aktion fehlgeschlagen"],
  current: ["Request on Smart", "Anfrage am Smart"], pair: ["Pair the Smart in the integration settings first.", "Den Smart zuerst in den Integrationseinstellungen koppeln."],
  similar: ["Similar recipes", "Ähnliche Rezepte"], week: ["This week", "Diese Woche"], mine: ["My recipes", "Meine Rezepte"],
  hint: ["e.g. soup, curry, lángos", "z. B. Suppe, Curry, Lángos"], versions: ["versions", "Varianten"],
  today: ["Today", "Heute"], nothing: ["Nothing planned", "Nichts geplant"],
  readyAt: ["Ready at", "Fertig um"], startAt: ["Start at", "Start um"],
  dish: ["dish", "Gericht"], dishes: ["dishes", "Gerichte"], cookTime: ["cooking time", "Kochzeit"], openItems: ["items still to buy", "Positionen noch offen"],
  ingredients: ["Ingredients", "Zutaten"], ingredientsLoading: ["Loading ingredients …", "Zutaten werden geladen …"],
  ingredientsNone: ["No ingredients listed for this recipe.", "Für dieses Rezept sind keine Zutaten angegeben."],
  addShopping: ["Put on the shopping list", "Auf die Einkaufsliste"], shoppingAdded: ["Put on the shopping list", "Auf die Einkaufsliste gesetzt"],
  shoppingAlready: ["Already on the shopping list", "Steht schon auf der Einkaufsliste"],
  forServings: ["servings", "Portionen"],
  servings: ["Servings", "Portionen"], fewerServings: ["One serving less", "Eine Portion weniger"], moreServings: ["One serving more", "Eine Portion mehr"],
  ingredientsFailed: ["The ingredients could not be loaded.", "Die Zutaten konnten nicht geladen werden."], select: ["Select for the Smart", "Für den Smart auswählen"],
  produce: ["Fruit & vegetables", "Obst & Gemüse"], meat: ["Meat & fish", "Fleisch & Fisch"],
  dairy: ["Dairy & eggs", "Milchprodukte & Eier"], bakery: ["Bread & bakery", "Brot & Backwaren"],
  pantry: ["Pantry", "Vorrat"], staples: ["Probably at home", "Vermutlich vorhanden"], done: ["Done", "Erledigt"],
  copyTo: ["Copy to to-do list", "In To-do-Liste übernehmen"], copyList: ["To-do list", "To-do-Liste"],
  copyStaples: ["Include items usually at home", "Auch Vorrat übernehmen"],
  copyNone: ["To copy the list, add a Local To-do list in Home Assistant.", "Zum Übernehmen in Home Assistant eine lokale To-do-Liste anlegen."],
  added: ["added", "neu"], updated: ["updated", "aktualisiert"], unchangedItems: ["already there", "schon vorhanden"],
  problems: ["need checking", "zu prüfen"],
  removeRecipe: ["Remove recipe from list", "Rezept von der Liste nehmen"], clearList: ["Clear shopping list", "Einkaufsliste leeren"],
  confirmAgain: ["Tap again to confirm", "Zum Bestätigen erneut tippen"],
  shopping_item_unknown: ["This line changed. The list was refreshed.", "Diese Position hat sich geändert. Die Liste wurde neu geladen."],
  recipe_page_not_public: ["Recipe links must point to a public website, not to an address in the home network.", "Rezeptlinks müssen auf eine öffentliche Website zeigen, nicht auf eine Adresse im Heimnetz."],
  recipe_data_invalid: ["The recipe data could not be read. Check the recipe page or the JSON.", "Die Rezeptdaten konnten nicht gelesen werden. Bitte Rezeptseite oder JSON prüfen."],
  recipe_save_failed: ["Saving did not complete. Check the cover photo and My Recipes before saving again.", "Das Speichern wurde nicht abgeschlossen. Bitte Titelbild und Meine Rezepte prüfen, bevor erneut gespeichert wird."],
  shopping_list_changed: ["The list changed in the meantime and was reloaded. Check it and tap again.", "Die Liste hat sich inzwischen geändert und wurde neu geladen. Bitte prüfen und erneut tippen."],
  shopping_write_failed: ["Monsieur Cuisine did not accept the change.", "Monsieur Cuisine hat die Änderung nicht angenommen."],
  copy_target_invalid: ["Choose another to-do list.", "Bitte eine andere To-do-Liste wählen."],
  copy_target_unsupported: ["This list cannot store descriptions. Use a Local To-do list.", "Diese Liste kann keine Beschreibungen speichern. Bitte eine lokale To-do-Liste nutzen."],
  skills: ["Skills", "Skills"], skillNew: ["New skill", "Neuer Skill"],
  skillSlug: ["Short ID (e.g. meal-prep)", "Kurzname (z. B. wochenplan)"],
  skillContent: ["Skill instructions (Markdown)", "Skill-Anleitung (Markdown)"],
  skillSave: ["Save skill", "Skill speichern"], skillCancel: ["Cancel", "Abbrechen"],
  skillSaved: ["Skill saved", "Skill gespeichert"], skillDeleted: ["Skill deleted", "Skill gelöscht"],
  skillEmpty: ["No skills yet.", "Noch keine Skills angelegt."], skillEdit: ["Edit", "Bearbeiten"],
  pantryTitle: ["What's in your fridge?", "Resteküche · Zutaten-Filter"],
  pantryPlaceholder: ["e.g. spinach, feta, tomatoes", "z. B. Spinat, Feta, Tomaten"],
  pantryFind: ["Match", "Finden"], pantryClear: ["Reset", "Zurücksetzen"],
  pantryMissing: ["Missing", "Fehlt"], pantryAllHere: ["All ingredients on hand!", "Alle Zutaten da!"],
  pantryAddMissing: ["Add missing to shopping list", "Fehlende auf Einkaufsliste"],
  pantryMissingAdded: ["Missing ingredients added", "Fehlende Zutaten hinzugefügt"],
  pantryEmpty: ["No matching recipes found.", "Keine passenden Rezepte gefunden."],
  remix: ["Remix with Bot", "Mit Bot anpassen"],
  remixVeg: ["Vegetarian", "Vegetarisch"], remixQuick: ["Faster", "Schneller"],
  remixFridge: ["With my ingredients", "Mit meinen Zutaten"], remixCustom: ["Custom…", "Eigener Wunsch…"],
  scanPhoto: ["Scan cookbook photo", "Kochbuch-Foto scannen"],
  scanningPhoto: ["Reading recipe from photo…", "Rezept wird aus Foto gelesen…"],
  photoScanned: ["Recipe loaded from photo — review and save.", "Rezept aus Foto geladen — bitte prüfen und speichern."],
  ai_task_unavailable: ["No Home Assistant AI Task entity is configured.", "Es ist kein Home-Assistant-KI-Task eingerichtet."],
  ai_task_no_vision: ["The preferred AI Task entity does not support images.", "Der bevorzugte KI-Task unterstützt keine Bilder."],
  photo_scan_failed: ["Could not read a recipe from this photo.", "Aus diesem Foto konnte kein Rezept gelesen werden."],
  notesTitle: ["Notes & rating", "Notizen & Bewertung"],
  notesPlaceholder: ["Personal tweaks (e.g. 17 min, extra garlic)…", "Eigene Notizen (z. B. 17 Min., mehr Knoblauch)…"],
  notesSave: ["Save note", "Notiz speichern"], notesSaved: ["Note saved", "Notiz gespeichert"],
  chatPhoto: ["Attach photo", "Foto anhängen"],
  chatPhotoRemove: ["Remove photo", "Foto entfernen"],
  chatQuickLeftovers: ["Match leftovers", "Reste finden"],
  chatQuickAdapt: ["Adapt recipe", "Rezept anpassen"],
  chatQuickImport: ["Import as recipe", "Als Rezept einlesen"],
  chatQuickPlan: ["Weekly plan", "Wochenplan"],
  chatQuickShop: ["Shopping list", "Einkaufsliste"],
};

// The server assigns each shopping line its aisle (mcbridge/account.py, aisle()).
const aisleOrder = ["produce", "meat", "dairy", "bakery", "pantry", "other", "staples"];
const aisleIcons = {
  produce: "carrot", meat: "food-steak", dairy: "cheese", bakery: "baguette",
  pantry: "jar-outline", other: "basket-outline", staples: "shaker-outline", done: "check-circle-outline",
};
const tabIcons = {
  title: "silverware-fork-knife", lists: "heart-outline",
  shopping: "cart-outline", planner: "calendar-week-outline", chat: "chef-hat",
};
const simplify = text => (text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\s+/g, " ").trim();

class McRecipePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: "open"});
    this.accounts = [];
    this.page = 1;
  }
  set hass(value) {
    const first = !this.ha || this.ha.user.id !== value.user.id || this.ha.language !== value.language;
    this.ha = value;
    if (first) {
      this.generation = (this.generation || 0) + 1;
      this.busy = false;
      this.accounts = [];
      this.account = this.attempt = this.selected = null;
      this.favoritesNoted = new Set();
      this.build();
      this.run(async () => {
        this.accounts = await this.ws("accounts");
        this.options("account", this.accounts);
        if (this.accounts.length === 1) this.el("account").value = this.accounts[0].id;
        this.el("account").closest("label").hidden = this.accounts.length === 1;
        await this.changeAccount();
        if (!this.accounts.length) this.message(this.t("none"));
      });
    } else {
      this.el("menu").hass = value;
      this.status();
    }
  }
  t(key) { return words[key][this.ha.language?.startsWith("de") ? 1 : 0]; }
  el(id) { return this.shadowRoot.getElementById(id); }
  // Confirmations pass brief and close by themselves; every message also closes on a tap.
  message(text, brief = false) {
    const el = this.el("message");
    clearTimeout(this.messageTimer);
    el.textContent = text;
    if (text && brief) this.messageTimer = setTimeout(() => { el.textContent = ""; }, 4000);
  }
  ws(action, data = {}) {
    return this.call({type: "monsieur_cuisine_cloud/recipes", action, ...data});
  }
  async call(request) {
    const generation = this.generation;
    const response = await this.ha.callWS(request);
    if (generation !== this.generation) throw new Error("Session changed");
    return response;
  }
  options(id, values) {
    const labels = values.map(v => v.region ? v.name + " · " + v.region : v.name);
    const options = values.map((v, i) => {
      const label = labels.indexOf(labels[i]) === labels.lastIndexOf(labels[i]) ?
        labels[i] : labels[i] + " · " + v.id.slice(-8);
      return new Option(label, v.id);
    });
    this.el(id).replaceChildren(new Option(this.t("choose"), ""), ...options);
  }
  // Known translation keys and a lost connection get the panel's own text. Home Assistant's frontend
  // reports a lost connection as the bare code 3 or as a result that wraps it, both without a message.
  errorText(err) {
    const key = [err, err?.code, err?.error?.code].includes(3) ? "connection_lost" : err?.translation_key || err?.message || "";
    return Object.hasOwn(words, key) ? this.t(key) : this.t("failed") + ". " + (err?.message || key);
  }
  async run(fn) {
    if (this.busy) return;
    const generation = this.generation;
    this.busy = true;
    this.el("controls").disabled = true;
    this.message("");
    try { await fn(); }
    catch (err) {
      if (generation === this.generation) this.message(this.errorText(err));
    } finally {
      if (generation === this.generation) {
        this.busy = false;
        this.el("controls").disabled = false;
        this.status();
      }
    }
  }
  build() {
    this.shadowRoot.innerHTML = `
      <style>
        :host{
          --mc-surface:var(--card-background-color,Canvas);
          --mc-bg:var(--primary-background-color,Canvas);
          --mc-text:var(--primary-text-color,CanvasText);
          --mc-muted:var(--secondary-text-color,color-mix(in srgb,var(--mc-text) 68%,transparent));
          --mc-accent:var(--primary-color,Highlight);
          --mc-border:color-mix(in srgb,var(--mc-text) 12%,transparent);
          --mc-border-strong:color-mix(in srgb,var(--mc-text) 26%,transparent);
          --mc-soft:color-mix(in srgb,var(--mc-text) 6%,var(--mc-surface));
          --mc-shadow:0 1px 2px rgb(0 0 0/.05),0 6px 20px rgb(0 0 0/.06);
          --mc-shadow-hover:0 12px 28px rgb(0 0 0/.15);
          display:block;color:var(--mc-text);background:var(--mc-bg);min-height:100%;font-size:16px;line-height:1.45;
          overflow-x:clip;
        }
        *,*::before,*::after{box-sizing:border-box}
        ha-icon{display:inline-flex;align-items:center;justify-content:center;flex:none}
        header{display:flex;align-items:center;gap:12px;padding:10px 16px;
          background:linear-gradient(135deg,var(--app-header-background-color,var(--mc-accent)),color-mix(in srgb,var(--app-header-background-color,var(--mc-accent)) 82%,black));
          color:var(--app-header-text-color,#fff);box-shadow:0 2px 10px rgb(0 0 0/.14);position:sticky;top:0;z-index:3}
        .brand-icon{display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:11px;flex:none;
          background:rgb(255 255 255/.18);--mdc-icon-size:22px}
        h1{font-size:1.25rem;font-weight:700;letter-spacing:-.01em;margin:0}
        h2{font-size:1.2rem;font-weight:700;margin:0 0 10px}
        main{max-width:68rem;margin:auto;padding:16px}
        fieldset{margin:0;padding:0;border:0;min-width:0;max-width:100%}
        section{padding:18px 20px;margin:14px 0;background:var(--mc-surface);border-radius:20px;
          border:1px solid var(--mc-border);box-shadow:var(--mc-shadow)}
        label,pre,output{display:block;margin:8px 0}
        select,input:not([type=checkbox]):not([type=range]),button,a.button,label.button{
          max-width:100%;min-height:44px;font:inherit;padding:8px 14px;border-radius:12px}
        select,input:not([type=checkbox]):not([type=range]),textarea{
          border:1px solid var(--mc-border-strong);background:var(--mc-soft);color:var(--mc-text);
          transition:border-color .15s ease,box-shadow .15s ease,background .15s ease}
        select:focus,input:not([type=checkbox]):focus,textarea:focus{
          border-color:var(--mc-accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--mc-accent) 22%,transparent);outline:none}
        input:not([type=checkbox]):not([type=range]){width:100%}
        input[type=range]{width:100%;accent-color:var(--mc-accent);min-height:44px}
        button,a.button,label.button{display:inline-flex;align-items:center;justify-content:center;gap:7px;cursor:pointer;margin:3px;
          text-decoration:none;font-weight:500;--mdc-icon-size:18px;color:var(--mc-text);
          border:1px solid var(--mc-border-strong);
          background:color-mix(in srgb,var(--mc-text) 10%,var(--mc-surface));
          transition:background .15s ease,border-color .15s ease,box-shadow .15s ease,transform .15s ease}
        button:disabled{cursor:default;opacity:.5}
        a.button:hover,button:enabled:hover,label.button:hover{background:color-mix(in srgb,var(--mc-text) 18%,var(--mc-surface))}
        #open:enabled,#save:enabled,#privateSave:enabled,.pick:enabled,#find button:enabled,#import button:enabled{
          border:1.5px solid color-mix(in srgb,var(--mc-accent) 65%,var(--mc-text));font-weight:600;
          background:color-mix(in srgb,var(--mc-accent) 34%,var(--mc-surface))}
        #open:enabled:hover,#save:enabled:hover,#privateSave:enabled:hover,.pick:enabled:hover,#find button:enabled:hover,#import button:enabled:hover{
          background:color-mix(in srgb,var(--mc-accent) 48%,var(--mc-surface))}
        #photoTools:has(#privateSave:enabled)~#save:enabled{font-weight:500;
          border:1px solid var(--mc-border-strong);background:color-mix(in srgb,var(--mc-text) 10%,var(--mc-surface))}
        #photoTools:has(#privateSave:enabled)~#save:enabled:hover{
          background:color-mix(in srgb,var(--mc-text) 18%,var(--mc-surface))}
        button.ghost,a.ghost,label.ghost{background:transparent;border-color:var(--mc-border-strong)}
        button.ghost:enabled:hover,a.ghost:hover,label.ghost:hover{background:color-mix(in srgb,var(--mc-text) 9%,var(--mc-surface))}
        button.danger{color:var(--error-color,#c62828);border-color:color-mix(in srgb,var(--error-color,#c62828) 45%,transparent)}
        button.danger:enabled:hover{background:color-mix(in srgb,var(--error-color,#c62828) 12%,var(--mc-surface))}
        label:has(>select){display:grid;gap:4px;justify-items:start;margin-block:8px;font-size:14px;font-weight:600;color:var(--mc-muted)}
        label:has(>select) select{font-size:16px;font-weight:500;color:var(--mc-text)}
        select{appearance:none;padding-inline-end:2.4rem;min-height:44px;
          background-image:linear-gradient(45deg,transparent 50%,currentColor 50%),linear-gradient(135deg,currentColor 50%,transparent 50%);
          background-position:calc(100% - 17px) center,calc(100% - 12px) center;background-size:5px 5px;background-repeat:no-repeat}
        #controls:disabled{cursor:progress}
        button:focus-visible,input:focus-visible,select:focus-visible,a.button:focus-visible,summary:focus-visible,textarea:focus-visible{
          outline:2px solid var(--mc-accent);outline-offset:2px}
        pre{white-space:pre-wrap;font:inherit}
        #preview:not(:empty){padding:14px 16px;border-radius:14px;background:var(--mc-soft);border:1px solid var(--mc-border)}
        [hidden]{display:none!important}
        output{overflow-wrap:anywhere}
        .sr{position:absolute;inline-size:1px;block-size:1px;overflow:hidden;clip-path:inset(50%)}

        /* Segmented pill navigation bar: single row even at 360px phone width. */
        #views{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:4px;align-items:stretch;
          padding:4px;margin:10px 0 14px;border-radius:16px;
          background:color-mix(in srgb,var(--mc-text) 7%,var(--mc-surface));border:1px solid var(--mc-border)}
        #views button{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;
          min-width:0;min-height:44px;margin:0;padding:6px 3px;border-radius:12px;border:1px solid transparent;
          background:transparent;color:var(--mc-muted);font-size:12px;font-weight:500;line-height:1.15;--mdc-icon-size:20px}
        #views button>span{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        #views button:not([aria-current=page]):enabled:hover{color:var(--mc-text);background:color-mix(in srgb,var(--mc-text) 7%,transparent)}
        #views button[aria-current=page]{background:var(--mc-surface);color:var(--mc-text);font-weight:700;
          border-color:color-mix(in srgb,var(--mc-accent) 40%,transparent);box-shadow:0 2px 8px rgb(0 0 0/.10)}
        #views button[aria-current=page] ha-icon{color:var(--mc-accent)}
        #views button[aria-current=page][data-page=lists] ha-icon{color:#e5484d}
        @media(min-width:560px){
          #views button{flex-direction:row;gap:7px;font-size:14px;padding:8px 10px;--mdc-icon-size:19px}
        }

        #content[data-view]:not([data-view="title"]){display:block}
        #content[data-view="title"]>#shoppingPane,#content[data-view="title"]>#planPane,#content[data-view="title"]>#listsPane,
        #content[data-view="title"]>#chatPane,#content[data-view="chat"]>:not(#chatPane),
        #content[data-view="shopping"]>:not(#shoppingPane),#content[data-view="planner"]>:not(#planPane),
        #content[data-view="lists"]>:not(#listsPane){display:none}

        /* Cooking bot tab: compact 1-row bar, non-overlapping flex chat area, pinned composer. */
        #chatPane{display:flex;flex-direction:column;
          height:calc(100dvh - 10.5rem - var(--safe-area-inset-top,env(safe-area-inset-top,0px)) - var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px)));
          min-height:24rem;max-height:58rem;padding:12px 14px;gap:8px;overflow:hidden}
        .chat-bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;flex:none}
        .chat-bar #chatPick{flex:1 1 9rem;min-width:0;min-height:40px;padding:6px 12px;font-size:15px}
        .chat-bar #chatAgentWrap{display:flex;align-items:center;gap:6px;flex:1 1 100%;margin:0;font-size:13px;color:var(--mc-muted)}
        .chat-bar #chatAgentWrap[hidden]{display:none}
        .chat-bar #chatAgent{flex:1;min-width:0;min-height:36px;padding:4px 10px;font-size:14px}
        .chat-bar button{margin:0;min-height:40px;padding:6px 12px;font-size:14px;flex:none}
        #skillBox{margin:0;border:1px solid var(--mc-border);border-radius:12px;background:var(--mc-soft);padding:0 12px;flex:none;max-height:42%;overflow-y:auto}
        #skillBox>summary{display:flex;align-items:center;gap:8px;min-height:38px;padding:4px 0;font-size:13.5px;color:var(--mc-muted)}
        #skillList{display:grid;gap:8px;padding:4px 0 10px}
        .skill-row{display:flex;align-items:start;justify-content:space-between;gap:10px;padding:10px 12px;border-radius:12px;background:var(--mc-soft);border:1px solid var(--mc-border)}
        .skill-row .skill-meta{min-width:0;flex:1}
        .skill-row strong{display:block;font-size:14.5px}
        .skill-row small{display:block;color:var(--mc-muted);font-size:13px;overflow-wrap:anywhere}
        .skill-row .skill-btns{display:flex;gap:6px;flex:none}
        .skill-row button{margin:0;min-height:36px;padding:4px 10px;font-size:13px}
        #skillNew{margin:0 0 12px;width:100%}
        #skillForm{display:grid;gap:8px;padding:0 0 12px}
        #skillForm label{margin:0;font-size:14px;font-weight:600;color:var(--mc-muted)}
        #skillForm input,#skillForm textarea{margin-top:4px;width:100%;font-size:15px;font-weight:400;color:var(--mc-text)}
        #skillForm .skill-actions{display:flex;gap:8px;flex-wrap:wrap}
        #skillForm .skill-actions button{margin:0}
        .plan-bar{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:8px;align-items:end;margin:0 0 14px}
        .plan-bar label{display:flex;flex-direction:column;gap:4px;min-width:0;width:100%;margin:0;font-size:14px;font-weight:600;color:var(--mc-muted)}
        .plan-bar select{width:100%;max-width:100%;min-width:0;font-size:16px;font-weight:500;color:var(--mc-text)}
        .date-wrap{display:flex;align-items:center;width:100%;max-width:100%;min-width:0;min-height:44px;
          padding:8px 14px;border-radius:12px;border:1px solid var(--mc-border-strong);background:var(--mc-soft);
          overflow:hidden;transition:border-color .15s ease,box-shadow .15s ease,background .15s ease}
        .date-wrap:focus-within{border-color:var(--mc-accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--mc-accent) 22%,transparent)}
        .date-wrap input[type=date]{flex:1 1 0%;width:100%;min-width:0;max-width:100%;min-height:0;padding:0;margin:0;
          border:0;border-radius:0;background:transparent;box-shadow:none;outline:none;color:var(--mc-text);
          font:inherit;font-size:16px;font-weight:500;text-align:left;-webkit-appearance:none;appearance:none}
        .date-wrap input[type=date]::-webkit-date-and-time-value{text-align:left}
        .plan-bar button{margin:0}
        @media(max-width:560px){.plan-bar{grid-template-columns:minmax(0,1fr)}}
        .plan-edit{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:8px 0 0}
        .plan-edit .date-wrap{width:auto;flex:1 1 9rem}
        .plan-edit button{margin:0}
        #recipeIngredients{margin:8px 0;padding:0 12px;border-radius:12px;background:color-mix(in srgb,var(--mc-text) 6%,var(--mc-surface))}
        #recipeIngredients summary{min-height:44px;display:flex;align-items:center;cursor:pointer;font-weight:600}
        #recipeIngredients ul{margin:0 0 10px;padding:0;list-style:none;columns:2 14rem;column-gap:18px}
        #recipeIngredients li{padding:3px 0;break-inside:avoid}
        #servingsRow{display:flex;align-items:center;gap:10px;margin:2px 0 10px}
        #servingsRow span{font-weight:600;margin-right:auto}
        #servingsRow button{min-width:44px;min-height:44px;margin:0;padding:0;border-radius:14px;font-size:1.4rem;line-height:1;cursor:pointer;color:inherit;
          background:color-mix(in srgb,var(--mc-text) 8%,var(--mc-surface));border:1px solid var(--mc-border)}
        #servingsRow button:disabled{opacity:.35;cursor:default}
        #servingsNow{min-width:2ch;text-align:center;font-weight:700;font-variant-numeric:tabular-nums}
        #chatLog{flex:1 1 0;min-height:0;display:flex;flex-direction:column;gap:10px;margin:0;overflow-y:auto;overscroll-behavior:contain;
          padding:6px 2px 10px;scrollbar-width:thin}
        #chatLog .bubble{max-width:min(86%,44rem);padding:11px 15px;border-radius:18px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:15px;line-height:1.48;
          box-shadow:0 1px 3px rgb(0 0 0/.08)}
        #chatLog .user{align-self:flex-end;background:color-mix(in srgb,var(--mc-accent) 22%,var(--mc-surface));
          border:1px solid color-mix(in srgb,var(--mc-accent) 32%,transparent);border-bottom-right-radius:6px}
        #chatLog .assistant{align-self:flex-start;background:color-mix(in srgb,var(--mc-text) 6%,var(--mc-surface));
          border:1px solid var(--mc-border);border-bottom-left-radius:6px}
        #chatLog .error{border-color:var(--error-color,#db4437)}
        #chatLog .thinking{opacity:.65;font-style:italic}
        #chatLog p.hint{color:var(--mc-muted);margin:auto 0;padding:24px 8px;text-align:center}
        #chatForm{flex:none;display:flex;gap:8px;align-items:end;padding:6px 6px 6px 12px;border-radius:24px;
          background:var(--mc-soft);border:1px solid var(--mc-border-strong);box-shadow:0 2px 10px rgb(0 0 0/.08)}
        #chatForm:focus-within{border-color:var(--mc-accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--mc-accent) 20%,transparent)}
        #chatForm textarea{flex:1;resize:none;min-height:40px;max-height:28vh;font:inherit;font-size:15px;border:0;background:transparent;color:inherit;padding:8px 4px;box-shadow:none}
        #chatForm textarea:focus{box-shadow:none;border:0}
        #chatForm button{margin:0;width:40px;height:40px;min-height:40px;padding:0;border-radius:50%;border:0;
          background:var(--mc-accent);color:#fff;flex:none}
        #chatForm button:disabled{opacity:.4}
        #chatPhotoBtn{position:relative;overflow:hidden;display:inline-flex;align-items:center;justify-content:center;
          width:40px;height:40px;min-height:40px;padding:0;margin:0;border-radius:50%;border:1px solid var(--mc-border);
          background:var(--mc-surface);color:var(--mc-muted);cursor:pointer;flex:none;--mdc-icon-size:20px}
        #chatPhotoBtn:hover{color:var(--mc-accent);border-color:var(--mc-accent)}
        #chatPhotoBtn input{position:absolute;inset:0;opacity:0;cursor:pointer;font-size:0;width:100%;height:100%}
        #chatPhotoPreview{flex:none;display:flex;align-items:center;gap:10px;padding:6px 10px;border-radius:14px;
          background:var(--mc-soft);border:1px solid var(--mc-border)}
        #chatPhotoPreview[hidden]{display:none}
        #chatPhotoPreview img{width:48px;height:48px;aspect-ratio:1/1;object-fit:cover;border-radius:10px;flex:none}
        #chatPhotoPreview span{flex:1;min-width:0;font-size:13.5px;color:var(--mc-muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        #chatPhotoClear{min-width:32px;min-height:32px;padding:0 10px;margin:0;border-radius:999px;font-size:13px}
        #chatQuick{flex:none;display:flex;flex-wrap:nowrap;gap:6px;overflow-x:auto;padding:2px 0;scrollbar-width:none}
        #chatQuick:empty,#chatQuick[hidden]{display:none}
        #chatQuick .chip{flex:none;white-space:nowrap;min-height:34px;padding:4px 12px;font-size:13px}

        /* Recipes tab: search bar, photo-first recipe cards, inline action drawer. */
        #find,#import{display:flex;align-items:end;gap:10px;flex-wrap:wrap}
        #find label,#import label{flex:1 1 14rem;margin:0;font-size:14px;font-weight:600;color:var(--mc-muted)}
        #find button,#import button{margin:0}
        #query,#url{display:block;margin-top:6px;font-size:16px;font-weight:400;color:var(--mc-text)}
        #count{margin:10px 0 0;font-size:14px;color:var(--mc-muted)}
        #count:empty{display:none}
        img{width:88px;height:auto;aspect-ratio:1560/945}
        #items{display:grid;gap:14px;margin:14px 0;grid-template-columns:repeat(auto-fill,minmax(min(15.5rem,100%),1fr))}
        #items .similar{grid-column:1/-1;display:flex;align-items:center;gap:10px;margin:6px 0 0;font-size:1.05rem;font-weight:700}
        #items .similar::after{content:"";flex:1;height:1px;background:var(--mc-border)}
        #items>button[aria-pressed]{display:flex;flex-direction:column;align-items:stretch;justify-content:flex-start;gap:0;
          padding:0;margin:0;text-align:start;border-radius:18px;overflow:hidden;
          background:var(--mc-surface);border:1px solid var(--mc-border);box-shadow:var(--mc-shadow);
          /* No background fade: selecting a card shows its accent fill at once. */
          transition:transform .15s ease,box-shadow .15s ease,border-color .15s ease}
        #items>button[aria-pressed] .media{position:relative;width:100%;aspect-ratio:1560/945;display:grid;place-items:center;
          overflow:hidden;color:var(--mc-accent);--mdc-icon-size:48px;
          background:linear-gradient(135deg,color-mix(in srgb,var(--mc-accent) 26%,transparent),color-mix(in srgb,var(--mc-accent) 5%,transparent))}
        #items>button[aria-pressed] .media img{position:absolute;inset:0;width:100%;height:100%;aspect-ratio:auto;object-fit:cover;border-radius:0;
          transition:transform .25s ease}
        #items>button[aria-pressed]:enabled:hover .media img{transform:scale(1.03)}
        #items>button[aria-pressed] .card-body{display:flex;flex-direction:column;gap:4px;padding:12px 14px 14px;flex:1}
        #items>button[aria-pressed] strong{display:block;font-size:1rem;font-weight:700;line-height:1.3;overflow-wrap:anywhere}
        #items>button[aria-pressed] small{display:block;color:var(--mc-muted);font-size:14px;line-height:1.35;margin:0}
        #items>button[aria-pressed="false"]:enabled:hover{transform:translateY(-2px);box-shadow:var(--mc-shadow-hover);
          border-color:color-mix(in srgb,var(--mc-accent) 45%,transparent);
          background:color-mix(in srgb,var(--mc-text) 4%,var(--mc-surface))}
        /* Selected card keeps its exact fill under the pointer. */
        #items>button[aria-pressed="true"],#items>button[aria-pressed="true"]:enabled:hover{
          transform:none;border:2px solid var(--mc-accent);
          background:color-mix(in srgb,var(--mc-accent) 16%,var(--mc-surface));
          box-shadow:0 4px 18px color-mix(in srgb,var(--mc-accent) 22%,transparent)}
        #actions{grid-column:1/-1;display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin:0;padding:14px 16px;
          border-radius:16px;background:color-mix(in srgb,var(--mc-accent) 7%,var(--mc-surface));
          border:1px solid color-mix(in srgb,var(--mc-accent) 32%,transparent);box-shadow:0 4px 16px rgb(0 0 0/.07)}
        #actions>*{margin:0}
        #actions output:empty{display:none}
        #status{font-size:14px;font-weight:600;color:var(--mc-text)}
        .pager{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
        label:has(#switch),label:has(#ai),label:has(#copyStaples){display:inline-flex;align-items:center;gap:8px;min-height:44px;cursor:pointer}
        label:has(#switch) input,label:has(#ai) input,label:has(#copyStaples) input{inline-size:20px;block-size:20px;accent-color:var(--mc-accent);margin:0;flex:none}
        textarea{font:inherit;padding:10px 12px;border-radius:12px}
        summary{cursor:pointer;padding:12px 16px;min-height:44px;line-height:1.4;overflow-wrap:anywhere;font-weight:600}

        /* Favourites tab: list tiles with cover collage, recipe cards, list chips. */
        #listsPane h2{margin:0 0 12px;font-size:1.3rem}
        .tiles{display:flex;gap:12px;overflow-x:auto;padding:4px 2px 12px;scroll-snap-type:x proximity;scrollbar-width:thin}
        .tile{flex:0 0 9.5rem;display:flex;flex-direction:column;align-items:stretch;gap:8px;margin:0;padding:8px;border-radius:18px;text-align:start;
          scroll-snap-align:start;border:2px solid transparent;background:var(--mc-soft);
          transition:transform .15s ease,box-shadow .15s ease,border-color .15s ease,background .15s ease}
        .tile:not([aria-pressed=true]):enabled:hover{transform:translateY(-2px);box-shadow:0 8px 20px rgb(0 0 0/.14);
          background:color-mix(in srgb,var(--mc-text) 9%,var(--mc-surface))}
        .tile[aria-pressed=true]{border-color:var(--mc-accent);
          background:color-mix(in srgb,var(--mc-accent) 14%,var(--mc-surface))}
        .tile .art{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:2px;aspect-ratio:1;border-radius:13px;
          overflow:hidden;place-items:center;color:var(--mc-accent);--mdc-icon-size:42px;
          background:linear-gradient(135deg,color-mix(in srgb,var(--mc-accent) 30%,transparent),color-mix(in srgb,var(--mc-accent) 7%,transparent))}
        .tile .art img{width:100%;height:100%;aspect-ratio:auto;object-fit:cover;border-radius:0}
        .tile .art:not([data-count])>*,.tile .art[data-count="1"]>img{grid-area:1/1/3/3}
        .tile .art[data-count="2"]>img{grid-row:1/3}
        .tile .art[data-count="3"]>img:first-child{grid-row:1/3}
        .tile strong{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .tile small{display:block;font-size:13px;color:var(--mc-muted)}
        .tile.add .art{background:none;border:2px dashed color-mix(in srgb,var(--mc-text) 30%,transparent);color:inherit;--mdc-icon-size:34px}
        #listForm{display:flex;align-items:end;gap:8px;flex-wrap:wrap;margin:6px 0 10px;padding:12px 14px;border-radius:14px;
          background:var(--mc-soft);border:1px solid var(--mc-border)}
        #listForm label{flex:1 1 14rem;margin:0}
        .list-bar{display:flex;align-items:center;flex-wrap:wrap;gap:6px 10px;margin:8px 0 6px}
        .list-bar h3{margin:0;font-size:1.2rem}
        .list-bar output{margin:0;padding:2px 10px;border-radius:999px;font-size:13px;font-weight:600;color:var(--mc-muted);background:var(--mc-soft)}
        .list-bar output:empty{display:none}
        .grow{flex:1}
        .rgrid{display:grid;gap:16px;margin:12px 0;grid-template-columns:repeat(auto-fill,minmax(min(16rem,100%),1fr))}
        .rcard{display:flex;flex-direction:column;border-radius:18px;overflow:hidden;background:var(--mc-surface);
          border:1px solid var(--mc-border);box-shadow:var(--mc-shadow);transition:transform .15s ease,box-shadow .15s ease}
        .rcard:hover{transform:translateY(-2px);box-shadow:var(--mc-shadow-hover)}
        .rcard .media{position:relative;aspect-ratio:1560/945;display:grid;place-items:center;overflow:hidden;color:var(--mc-accent);--mdc-icon-size:52px;
          background:linear-gradient(135deg,color-mix(in srgb,var(--mc-accent) 28%,transparent),color-mix(in srgb,var(--mc-accent) 6%,transparent))}
        .rcard .media img{position:absolute;inset:0;width:100%;height:100%;aspect-ratio:auto;object-fit:cover;border-radius:0;transition:transform .25s ease}
        .rcard:hover .media img{transform:scale(1.03)}
        .badge{position:absolute;left:10px;bottom:10px;display:inline-flex;align-items:center;gap:5px;padding:4px 10px;border-radius:999px;
          font-size:13px;font-weight:600;color:#fff;background:rgb(0 0 0/.60);backdrop-filter:blur(6px);--mdc-icon-size:16px}
        .rcard .body{display:flex;flex-direction:column;gap:10px;padding:14px;flex:1}
        .rcard h3{margin:0;font-size:1.05rem;line-height:1.3;overflow-wrap:anywhere}
        .rcard .meta{margin:0;font-size:14px;color:var(--mc-muted)}
        .rcard .actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:auto;align-items:center}
        .rcard .actions>*{margin:0}
        .rcard details{border-radius:12px;background:var(--mc-soft);border:1px solid var(--mc-border)}
        .rcard details>summary{display:flex;align-items:center;gap:8px;padding:8px 12px;min-height:44px;font-size:14px;font-weight:600;--mdc-icon-size:18px}
        .rcard details>.chips{padding:2px 10px 12px}
        .icon-link{display:inline-flex;align-items:center;gap:6px;--mdc-icon-size:18px}
        /* The native file input lies over the button: on iPhone a hidden input clicked by script is unreliable. */
        .file-btn{position:relative;overflow:hidden;cursor:pointer;margin:0}
        .file-btn input{position:absolute;inset:0;opacity:0;cursor:pointer;font-size:0;width:100%;height:100%}
        #photoBox{flex:1 1 100%;display:flex;flex-wrap:wrap;gap:6px}
        .chips{display:flex;flex-wrap:wrap;gap:8px}
        .chip{display:inline-flex;align-items:center;gap:6px;min-height:40px;margin:0;padding:4px 14px;border-radius:999px;font-size:14px;
          --mdc-icon-size:18px;background:transparent;border:1px solid var(--mc-border-strong)}
        .chip[aria-checked=true]{font-weight:600;border-color:var(--mc-accent);
          background:color-mix(in srgb,var(--mc-accent) 20%,var(--mc-surface))}
        .chip[data-list="0"][aria-checked=true] ha-icon{color:#e5484d}
        #filter{flex-wrap:nowrap;overflow-x:auto;margin:12px 0 0;padding:2px;scrollbar-width:none}
        #filter .chip{flex:none;white-space:nowrap}
        #saveBox{flex:1 1 100%}
        .save-label{margin:4px 0 8px;font-size:13px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--mc-muted)}

        /* Empty and skeleton loading states shared across all tabs. */
        .empty{grid-column:1/-1;display:grid;justify-items:center;gap:10px;padding:36px 20px;text-align:center;
          border-radius:18px;background:var(--mc-soft);border:1px dashed var(--mc-border-strong);color:var(--mc-muted);--mdc-icon-size:48px}
        .empty ha-icon{color:var(--mc-accent)}
        .empty p{margin:0;max-width:28rem}
        .skeleton{pointer-events:none}
        .skeleton .media,.skeleton .line{animation:pulse 1.2s ease-in-out infinite}
        .skeleton .line{height:14px;border-radius:7px;background:color-mix(in srgb,var(--mc-text) 12%,transparent)}
        .skeleton .line.short{width:55%}
        @keyframes pulse{50%{opacity:.45}}

        /* Shopping tab: polished toolbar and aisle cards. */
        .shop-top{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;margin:0 0 12px}
        #copyBox{padding:12px 14px;border-radius:16px;background:var(--mc-soft);border:1px solid var(--mc-border);
          display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;margin:0 0 14px}
        #copyBox label:has(>select){margin:0}
        #copyNone{font-size:14px;color:var(--mc-muted);margin:0 0 12px}
        #group{margin:0}
        #groups ul{list-style:none;margin:0;padding:4px 14px 12px}
        #groups li{display:flex;align-items:center;gap:10px;padding:6px 0;overflow-wrap:anywhere;
          border-bottom:1px solid color-mix(in srgb,var(--mc-text) 7%,transparent)}
        #groups li:last-child{border-bottom:0}
        #groups li::before{content:"•";color:var(--mc-accent);font-weight:700;flex:none}
        #groups li.done::before{content:"✓";color:var(--mc-muted)}
        #groups li.done span{text-decoration:line-through;color:var(--mc-muted)}
        #groups li.tickable::before{content:none}
        #groups li.tickable label{display:flex;align-items:center;gap:12px;min-height:44px;width:100%;margin:0;padding:2px 6px;border-radius:10px;cursor:pointer;
          transition:background .15s ease}
        #groups li.tickable label:hover{background:var(--mc-soft)}
        #groups li.tickable input{inline-size:22px;block-size:22px;margin:0;flex:none;accent-color:var(--mc-accent)}
        #groups li.tickable input:checked+span{text-decoration:line-through;color:var(--mc-muted)}
        #groups details{margin:0 0 14px;border-radius:16px;overflow:hidden;background:var(--mc-surface);
          border:1px solid var(--mc-border);box-shadow:0 1px 4px rgb(0 0 0/.04)}
        #groups details>summary{display:flex;align-items:center;gap:9px;padding:12px 14px;font-weight:700;--mdc-icon-size:20px;
          background:var(--mc-soft);transition:background .15s ease}
        #groups details>summary:hover{background:color-mix(in srgb,var(--mc-text) 11%,var(--mc-surface))}
        #groups details>summary ha-icon{color:var(--mc-accent)}
        #groups details>summary .sum-count{margin-inline-start:auto;font-weight:600;font-size:14px;color:var(--mc-muted)}
        #groups details>.remove{margin:0 14px 12px}
        @media(min-width:900px){#groups{columns:2 22rem;column-gap:18px}#groups details{break-inside:avoid}}

        /* Planner tab: summary banner, elevated Today hero card, week grid. */
        #planHead{display:flex;flex-wrap:wrap;gap:4px 14px;margin:0 0 16px;padding:10px 14px;border-radius:14px;
          background:var(--mc-soft);border:1px solid var(--mc-border);font-weight:500;color:var(--mc-text)}
        #planHead:empty{display:none}
        #today:empty{display:none}
        #today{display:grid;grid-template-columns:minmax(0,1fr);gap:16px;margin:0 0 18px;padding:16px;border-radius:20px;
          background:linear-gradient(135deg,color-mix(in srgb,var(--mc-accent) 11%,var(--mc-surface)),var(--mc-surface) 60%);
          border:2px solid color-mix(in srgb,var(--mc-accent) 55%,transparent);
          box-shadow:0 4px 20px rgb(0 0 0/.09)}
        #today img{width:100%;height:auto;aspect-ratio:1560/945;border-radius:14px;object-fit:cover}
        #today h3{font-size:1.35rem;font-weight:700;margin:4px 0 6px;line-height:1.25}
        #today .ready{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;margin:12px 0}
        #today .ready label{display:flex;align-items:center;gap:8px;margin:0;font-weight:600;color:var(--mc-muted)}
        #today select{width:auto;min-height:44px}
        .start-time{display:inline-flex;align-items:center;justify-content:center;padding:8px 14px;border-radius:12px;
          font-weight:700;background:color-mix(in srgb,var(--mc-accent) 18%,var(--mc-surface));
          border:1px solid color-mix(in srgb,var(--mc-accent) 30%,transparent)}
        .day .start-time{margin-top:auto;text-align:center}
        @media(min-width:700px){#today{grid-template-columns:minmax(0,25rem) minmax(0,1fr);align-items:start}}
        main:has(#content[data-view="planner"]){max-width:min(100%,112rem)}
        #days{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(15.5rem,100%),1fr))}
        .day{padding:14px;border-radius:18px;background:var(--mc-surface);border:1px solid var(--mc-border);
          box-shadow:var(--mc-shadow);display:flex;flex-direction:column;gap:8px;transition:transform .15s ease,box-shadow .15s ease}
        .day:not(.empty):hover{transform:translateY(-2px);box-shadow:var(--mc-shadow-hover)}
        .day>div{display:flex;flex-direction:column;flex:1;gap:6px}
        .day .links{margin-top:auto}
        .day .links>*{flex:1 1 100%;justify-content:center;text-align:center}
        .day.today{border:2px solid color-mix(in srgb,var(--mc-accent) 55%,transparent);
          background:color-mix(in srgb,var(--mc-accent) 6%,var(--mc-surface))}
        .day.past{opacity:.65}
        .day.empty{border-style:dashed;box-shadow:none;background:var(--mc-soft)}
        .day img{width:100%;height:auto;aspect-ratio:1560/945;border-radius:12px;object-fit:cover}
        .day span:not(.date-wrap),.day small,#today small{display:block}
        #today small{font-size:15px;color:var(--mc-muted)}
        .day small{color:var(--mc-muted);font-size:14px}
        .links{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
        .links>*{margin:0}

        /* Disclosures inside planner and import section. */
        .day details,#today details,#ownRecipe,#edit{border:1px solid var(--mc-border);border-radius:14px;margin:10px 0;overflow:hidden;
          background:var(--mc-soft)}
        .day details>summary,#today details>summary,#ownRecipe>summary,#edit>summary{
          display:flex;align-items:center;gap:8px;padding:12px 14px;--mdc-icon-size:20px;
          background:color-mix(in srgb,var(--mc-text) 7%,var(--mc-surface));transition:background .15s ease}
        .day details>summary:hover,#today details>summary:hover,#ownRecipe>summary:hover,#edit>summary:hover{
          background:color-mix(in srgb,var(--mc-text) 13%,var(--mc-surface))}
        #ownRecipe>summary{font-size:1.1rem;font-weight:700}
        #ownRecipe>summary ha-icon{color:var(--mc-accent)}
        .day details>ul,#today details>ul{margin:0;padding:8px 14px 12px;padding-inline-start:30px}
        #ownRecipe>:not(summary),#edit>:not(summary){margin-inline:14px}
        #ownRecipe>:last-child,#edit>:last-child{margin-bottom:14px}
        #coverPreview{border-radius:14px;box-shadow:0 4px 14px rgb(0 0 0/.12);margin:8px 0}

        /* Floating snackbar message at bottom. */
        #message:not(:empty){cursor:pointer;position:sticky;bottom:14px;z-index:4;margin:14px 0 0;padding:12px 16px;border-radius:14px;font-weight:500;
          border:1px solid color-mix(in srgb,var(--mc-accent) 45%,transparent);
          background:color-mix(in srgb,var(--mc-surface) 92%,var(--mc-accent));
          box-shadow:0 8px 26px rgb(0 0 0/.18);backdrop-filter:blur(8px)}

        @media(max-width:480px){
          main{padding:12px}
          section{padding:14px;border-radius:16px}
          #today{padding:12px;border-radius:16px}
        }
        @media(prefers-reduced-motion:reduce){
          *{scroll-behavior:auto!important;transition:none!important}
          .tile:hover,.rcard:hover,.day:hover,#items>button:hover,#items>button:hover .media img,.rcard:hover .media img{transform:none!important}
          .skeleton *{animation:none!important}
        }
        /* Look: warm accent, calm header, photo-first two-column grid on phones. */
        :host{--mc-accent:#e4572e;--mc-accent-strong:#c9431d;--primary-color:#e4572e;
          --mc-border:color-mix(in srgb,var(--mc-text) 8%,transparent);
          --mc-shadow:0 1px 2px rgb(0 0 0/.04),0 8px 24px -12px rgb(0 0 0/.18)}
        /* Warm kitchen colours over the theme's own background, so light and dark both keep contrast.
           Fixed sizes keep the glow at the top however long the page gets. */
        :host{min-height:100vh;min-height:100dvh;background:
          radial-gradient(620px 460px at 0% 0%,color-mix(in srgb,#ffa23a 34%,transparent),transparent 72%),
          radial-gradient(560px 520px at 100% 90px,color-mix(in srgb,#e4572e 24%,transparent),transparent 72%),
          radial-gradient(640px 560px at 12% 640px,color-mix(in srgb,#f2c14e 20%,transparent),transparent 72%),
          radial-gradient(620px 560px at 100% 100%,color-mix(in srgb,#4caf7d 20%,transparent),transparent 72%),
          color-mix(in srgb,#f08a3c 6%,var(--mc-bg))}
        header{background:color-mix(in srgb,var(--mc-bg) 55%,transparent);backdrop-filter:blur(14px);color:var(--mc-text);
          box-shadow:none;border-bottom:1px solid var(--mc-border);padding:8px 12px}
        .brand-icon{background:linear-gradient(135deg,#f0663f,#c83a2e);color:#fff;width:32px;height:32px;border-radius:10px;--mdc-icon-size:20px}
        h1{font-size:1.15rem}
        main{padding:8px 12px 24px}
        #views{margin:4px 0 14px;border:0;border-radius:999px;background:color-mix(in srgb,var(--mc-text) 6%,var(--mc-bg))}
        #views button{border-radius:999px}
        #views button[aria-current=page]{border-color:transparent;background:color-mix(in srgb,var(--mc-text) 3%,var(--mc-surface))}
        @media(prefers-color-scheme:dark){#views button[aria-current=page]{background:color-mix(in srgb,var(--mc-text) 14%,var(--mc-surface))}}
        #content section{padding:0;margin:0 0 14px;background:none;border:0;box-shadow:none;border-radius:0}
        #open:enabled,#save:enabled,#privateSave:enabled,.pick:enabled,#find button:enabled,#import button:enabled,#editor .primary:enabled{
          border:1px solid var(--mc-accent);background:var(--mc-accent);color:#fff}
        #open:enabled:hover,#save:enabled:hover,#privateSave:enabled:hover,.pick:enabled:hover,#find button:enabled:hover,#import button:enabled:hover{
          background:var(--mc-accent-strong)}
        #photoTools:has(#privateSave:enabled)~#save:enabled{color:var(--mc-text)}
        /* No colour fade on buttons: hover and selection answer at once. */
        button,a.button,label.button{border-radius:999px;transition:border-color .15s ease,box-shadow .15s ease,transform .15s ease}

        /* One-line search. */
        #find{flex-wrap:nowrap;align-items:center;gap:6px;padding:4px 4px 4px 6px;border-radius:999px;background:var(--mc-surface);
          border:1px solid var(--mc-border);box-shadow:var(--mc-shadow)}
        #find label{flex:1 1 auto;min-width:0;font-size:0}
        #find #query{margin:0;border:0;background:transparent;box-shadow:none;min-height:40px;font-size:16px}
        #find button{flex:none;width:42px;height:42px;min-height:42px;padding:0;font-size:0;--mdc-icon-size:22px}
        #filter{margin:10px 0 0}
        #pantryBox{margin:10px 0 0;border:1px solid var(--mc-border);border-radius:16px;background:var(--mc-surface);box-shadow:var(--mc-shadow);overflow:hidden}
        #pantryBox>summary{display:flex;align-items:center;gap:8px;padding:10px 14px;min-height:42px;font-size:15px;font-weight:600;cursor:pointer;--mdc-icon-size:20px}
        #pantryBox>summary ha-icon{color:var(--mc-accent)}
        #pantryForm{display:flex;flex-wrap:wrap;gap:8px;padding:0 12px 12px}
        #pantryForm input{flex:1 1 12rem;min-width:0;margin:0}
        #pantryForm button{margin:0}
        #remixBox{width:100%;border:1px solid var(--mc-border);border-radius:12px;background:color-mix(in srgb,var(--mc-text) 5%,var(--mc-surface));overflow:hidden}
        #remixBox>summary{display:flex;align-items:center;gap:8px;padding:8px 12px;min-height:40px;font-size:14px;font-weight:600;cursor:pointer;--mdc-icon-size:18px}
        #remixBox>summary ha-icon{color:var(--mc-accent)}
        #remixChips{padding:0 12px 10px}
        #noteBox{width:100%;border:1px solid var(--mc-border);border-radius:12px;background:color-mix(in srgb,var(--mc-text) 5%,var(--mc-surface));overflow:hidden}
        #noteBox>summary{display:flex;align-items:center;gap:8px;padding:8px 12px;min-height:40px;font-size:14px;font-weight:600;cursor:pointer;--mdc-icon-size:18px}
        #noteBox>summary ha-icon{color:var(--mc-accent)}
        #noteBody{display:grid;gap:8px;padding:0 12px 12px}
        #noteStars{display:flex;gap:4px}
        #noteStars button{min-width:36px;min-height:36px;padding:0;margin:0;border-radius:10px;font-size:1.2rem;background:transparent;border:1px solid var(--mc-border);color:var(--mc-muted);cursor:pointer}
        #noteStars button[aria-checked=true]{color:#f59e0b;border-color:#f59e0b;background:color-mix(in srgb,#f59e0b 14%,transparent)}
        #noteBody textarea{width:100%;box-sizing:border-box;resize:vertical}
        #noteBody .pick{justify-self:start;margin:0}
        .chip{min-height:36px;background:var(--mc-surface);border-color:var(--mc-border)}
        .chip[aria-checked=true]{background:var(--mc-text);border-color:var(--mc-text);color:var(--mc-bg)}

        /* Result and list cards: two across on a phone, photo first. */
        #items,.rgrid{grid-template-columns:repeat(auto-fill,minmax(min(10rem,calc(50% - 5px)),1fr));gap:10px;grid-auto-flow:row dense;align-items:stretch}
        #items>button[aria-pressed]{border-radius:16px}
        #items>button[aria-pressed] .media,.rcard .media{aspect-ratio:4/3}
        #items>button[aria-pressed] .card-body{padding:8px 10px 10px;gap:3px}
        #items>button[aria-pressed] strong,.rcard h3{font-size:.95rem;line-height:1.25;display:-webkit-box;-webkit-line-clamp:2;
          -webkit-box-orient:vertical;overflow:hidden;hyphens:auto}
        #items>button[aria-pressed] small{font-size:12.5px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
        .rcard{border-radius:16px}
        .rcard .body{padding:8px 10px 10px;gap:8px}
        .rcard .meta{font-size:12.5px}
        .rcard .actions{gap:6px}
        .rcard .actions .pick{flex:1 1 100%;min-height:40px}
        .rcard .actions>.edit,.rcard .actions>.icon-link,.rcard .actions>.remove{flex:1 1 0;min-width:0;min-height:40px;padding:0;gap:0}
        .rcard .actions .txt{position:absolute;inline-size:1px;block-size:1px;overflow:hidden;clip-path:inset(50%)}
        .rcard .actions>.remove[data-armed]{flex:1 1 100%;padding:6px 10px;font-size:13px}
        .rcard details{background:none;border:0}
        .rcard details>summary{justify-content:center;min-height:36px;padding:4px;font-size:13px;color:var(--mc-muted)}
        .rcard details>.chips{padding:4px 0 0;gap:6px}
        .rcard details .chip{max-width:100%;font-size:13px;padding:4px 10px}
        .badge{left:8px;bottom:8px;font-size:12px;padding:3px 8px}

        /* Favourites: compact list tiles; the first picture only, uncropped. */
        #listsPane h2{position:absolute;inline-size:1px;block-size:1px;overflow:hidden;clip-path:inset(50%)}
        .tiles{gap:10px;padding:2px 2px 8px;scrollbar-width:none}
        .tile{flex-basis:8.4rem;padding:0 0 4px;gap:6px;border:0;border-radius:14px;background:none}
        .tile:not([aria-pressed=true]):enabled:hover{background:none;box-shadow:none}
        .tile[aria-pressed=true]{background:none}
        .tile .art{aspect-ratio:1560/945;border-radius:14px;outline:2px solid transparent;outline-offset:-2px;--mdc-icon-size:30px}
        .tile[aria-pressed=true] .art{outline-color:var(--mc-accent);box-shadow:0 0 0 2px var(--mc-accent)}
        .tile .art[data-count]>img{grid-area:1/1/3/3}
        .tile .art[data-count]>img~img{display:none}
        .tile strong{font-size:13.5px;padding:0 2px}
        .tile small{font-size:12px;padding:0 2px}
        .tile.add .art{border-width:1.5px}
        .list-bar{margin:4px 0}
        .list-bar h3{font-size:1.1rem}
        .list-bar button{min-height:36px;padding:4px 12px;font-size:13px}

        header{padding-top:calc(8px + var(--safe-area-inset-top,env(safe-area-inset-top,0px)))}
        #pickBox{border:1px solid var(--mc-border);border-radius:14px;margin:0 0 12px;padding:0 12px;background:var(--mc-surface)}
        #pickBox>summary{display:flex;align-items:center;gap:8px;min-height:48px;cursor:pointer;font-weight:600;color:var(--mc-accent)}
        #pickFilter{width:100%;min-height:44px}
        #pickItems{max-height:46vh;overflow:auto;margin:8px 0}
        .pickrow{display:flex;align-items:center;gap:10px;min-height:52px;cursor:pointer;border-bottom:1px solid var(--mc-border)}
        .pickrow input{inline-size:22px;block-size:22px;margin:0;flex:none;accent-color:var(--mc-accent)}
        .pickrow img{inline-size:58px;block-size:36px;object-fit:cover;border-radius:8px;flex:none}
        .pickrow .name{flex:1;overflow-wrap:anywhere}
        .pickrow small{color:var(--mc-muted)}
        #pickAdd{width:100%;margin:0 0 12px;min-height:44px}
        .pickto{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 8px}
        .pickto label{display:flex;align-items:center;gap:10px;min-height:44px;margin:0;min-width:0}
        .pickto input{inline-size:22px;block-size:22px;margin:0;flex:none;accent-color:var(--mc-accent)}
        .pickto select{min-width:0}
        .pickto a{color:var(--mc-accent);flex:none}
        :host{box-sizing:border-box;padding:0 var(--safe-area-inset-right,env(safe-area-inset-right,0px)) var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px)) var(--safe-area-inset-left,env(safe-area-inset-left,0px))}
        #message:not(:empty){bottom:calc(14px + var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px)))}
        /* Recipe editor: four steps like the manufacturer's website, then a preview. */
        #newRecipe{width:100%;margin:10px 0 0;min-height:44px;border-style:dashed;color:var(--mc-accent);font-weight:600}
        #editor{display:grid;gap:12px;padding-bottom:8px;max-width:40rem;margin:0 auto}
        #editor h2{margin:0;font-size:1.25rem;position:static;flex:1}
        #editor h3{margin:4px 0 0;font-size:1.15rem}
        #editor p{margin:0}
        #editor .muted,#editor small{font-size:13px;font-weight:400;color:var(--mc-muted)}
        #editor label{display:grid;gap:4px;margin:0;min-width:0;font-size:13px;font-weight:600;color:var(--mc-muted)}
        #editor input:not([type=checkbox]):not([type=file]),#editor textarea,#editor select{width:100%;min-width:0;margin:0;font-size:16px;font-weight:400;color:var(--mc-text);
          background-color:var(--mc-surface);border:1px solid var(--mc-border-strong);border-radius:12px}
        #editor textarea{resize:vertical}
        .wnav{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:4px}
        #editor .wnav button{display:flex;flex-direction:column;align-items:center;gap:4px;margin:0;padding:4px 2px;min-width:0;border:0;
          border-radius:12px;background:none;color:var(--mc-muted);font-size:12px}
        .wnav b{display:grid;place-items:center;width:28px;height:28px;border-radius:50%;border:1.5px solid var(--mc-border-strong);font-size:13px}
        .wnav .done b{border-color:var(--mc-accent);color:var(--mc-accent)}
        #editor .wnav [aria-current=step]{color:var(--mc-text);font-weight:700}
        .wnav [aria-current=step] b{background:var(--mc-accent);border-color:var(--mc-accent);color:#fff}
        .wnav span{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        #editor .two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
        #editor .check{display:flex;align-items:center;gap:10px;min-height:44px;cursor:pointer}
        #editor .check input{inline-size:20px;block-size:20px;margin:0;flex:none;accent-color:var(--mc-accent)}
        #editor .cover{width:100%;height:auto;aspect-ratio:1560/945;object-fit:cover;border-radius:14px}
        #editor .ing{display:grid;grid-template-columns:4rem 5.2rem minmax(0,1fr) 40px;gap:6px;align-items:center}
        #editor .ing input,#editor .ing select{padding:8px}
        #editor .ing select{padding-inline-end:1.7rem;background-position:calc(100% - 13px) center,calc(100% - 8px) center}
        #editor .box{display:grid;gap:8px;padding:12px;margin:0;border-radius:16px;background:var(--mc-surface);border:1px solid var(--mc-border);box-shadow:var(--mc-shadow)}
        #editor details.box{display:block}
        #editor details.box>summary{padding:0;min-height:32px;line-height:32px}
        #editor details.box>.chips{margin-top:8px}
        #editor ul,#editor ol{margin:0;padding-inline-start:20px}
        #editor li small{display:block}
        #editor .missing{padding:10px 12px;border-radius:12px;border:1px solid var(--mc-accent);font-size:14px}
        #editor .head{display:flex;align-items:center;gap:6px}
        #editor .head strong,#editor .head>label:not(.check){flex:1}
        #editor .nums{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px}
        #editor .mini{width:40px;min-width:40px;min-height:40px;height:40px;padding:0;margin:0}
        #editor .head>.mini[data-armed]{width:auto;padding:0 12px}
        #editor .add{justify-self:start;margin:0;min-height:40px}
        #editor .modes{display:flex;flex-wrap:wrap;gap:6px}
        #editor .file-btn{display:inline-flex;justify-self:start}
        #editor .bar{display:flex;gap:8px;align-items:center;position:sticky;bottom:calc(6px + var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px)));z-index:2;padding:8px;border-radius:999px;
          background:color-mix(in srgb,var(--mc-surface) 78%,transparent);backdrop-filter:blur(14px);border:1px solid var(--mc-border)}
        #editor .bar button{margin:0}
      </style>
      <header><ha-menu-button id="menu"></ha-menu-button><span class="brand-icon"><ha-icon icon="mdi:chef-hat"></ha-icon></span><h1>Monsieur Cooking</h1></header>
      <main><fieldset id="controls"><label>${this.t("account")} <select id="account"></select></label>
      <nav id="views" hidden>${["title","lists","shopping","planner","chat"].map(key => `<button type="button" data-page="${key}"><ha-icon icon="mdi:${tabIcons[key]}"></ha-icon><span>${this.t({shopping:"tabShopping", planner:"tabPlanner", chat:"tabChat"}[key] || key)}</span></button>`).join("")}</nav>
      <div id="content" data-view="title" hidden><mc-kitchen-view id="kitchen"></mc-kitchen-view><section><h2 class="sr">${this.t("title")}</h2><label id="deviceLabel">${this.t("device")} <select id="device"></select></label>
      <form id="find"><label>${this.t("query")}<input id="query" maxlength="200" type="search" placeholder="${this.t("hint")}"></label><button><ha-icon icon="mdi:magnify"></ha-icon>${this.t("search")}</button></form>
      <button id="newRecipe" type="button" class="ghost" hidden><ha-icon icon="mdi:plus"></ha-icon>${this.t("newRecipe")}</button>
      <details id="pantryBox"><summary><ha-icon icon="mdi:fridge-outline"></ha-icon>${this.t("pantryTitle")}</summary><form id="pantryForm"><input id="pantryInput" type="search" maxlength="500" aria-label="${this.t("pantryTitle")}" placeholder="${this.t("pantryPlaceholder")}"><button id="pantryGo" class="pick">${this.t("pantryFind")}</button><button id="pantryReset" type="button" class="ghost" hidden>${this.t("pantryClear")}</button></form></details>
      <div id="filter" class="chips" role="radiogroup" aria-label="${this.t("listFilter")}" hidden></div>
      <output id="count" aria-live="polite"></output><div id="items"></div><div class="pager"><button id="back" class="ghost">${this.t("back")}</button><button id="more" class="ghost">${this.t("more")}</button></div>
      <div id="actions" hidden><button id="open"><ha-icon icon="mdi:play-circle-outline"></ha-icon>${this.t("open")}</button><a id="web" class="button ghost icon-link" target="_blank" rel="noopener noreferrer"><ha-icon icon="mdi:open-in-new"></ha-icon>${this.t("web")}</a><output id="status" aria-live="polite"></output>
      <button type="button" id="pantryAddMissing" class="pick" hidden><ha-icon icon="mdi:cart-plus"></ha-icon>${this.t("pantryAddMissing")}</button>
      <details id="remixBox"><summary><ha-icon icon="mdi:auto-fix"></ha-icon>${this.t("remix")}</summary><div id="remixChips" class="chips"></div></details>
      <details id="noteBox"><summary><ha-icon icon="mdi:note-edit-outline"></ha-icon>${this.t("notesTitle")}</summary><div id="noteBody"><div id="noteStars" role="radiogroup" aria-label="${this.t("notesTitle")}"></div><textarea id="noteText" rows="2" maxlength="2000" placeholder="${this.t("notesPlaceholder")}"></textarea><button type="button" id="noteSave" class="pick">${this.t("notesSave")}</button></div></details>
      <details id="recipeIngredients" hidden><summary>${this.t("ingredients")}</summary><div id="servingsRow" hidden><span>${this.t("servings")}</span><button type="button" id="servingsLess" aria-label="${this.t("fewerServings")}">−</button><output id="servingsNow" aria-live="polite"></output><button type="button" id="servingsMore" aria-label="${this.t("moreServings")}">+</button></div><ul id="recipeIngredientList"></ul><button type="button" id="addShopping" class="pick" hidden><ha-icon icon="mdi:cart-plus"></ha-icon>${this.t("addShopping")}</button></details>
      <label id="switchLabel"><input id="switch" type="checkbox"> ${this.t("switch")}</label>
      <div id="photoBox" hidden></div><div id="saveBox" hidden><p class="save-label">${this.t("saveTo")}</p><div id="saveChips"></div></div></div></section>
      <section id="ownSection"><details id="ownRecipe"><summary><ha-icon icon="mdi:link-variant"></ha-icon>${this.t("importLink")}</summary><form id="import"><label>${this.t("link")}<input type="url" required id="url"></label><button>${this.t("preview")}</button></form>
      <details id="edit"><summary>${this.t("editRecipe")}</summary><textarea id="json" aria-label="${this.t("editRecipe")}" rows="8" style="box-sizing:border-box;width:100%"></textarea><button id="recheck">${this.t("recheck")}</button></details>
      <pre id="preview"></pre><div id="photoTools" hidden><label class="button ghost icon-link file-btn"><ha-icon icon="mdi:image-plus-outline"></ha-icon>${this.t("photo")}<input id="photo" type="file" accept="image/*"></label>
      <label>${this.t("crop")}<input id="crop" type="range" min="0" max="100" value="50"></label>
      <img id="coverPreview" alt="" hidden style="width:min(100%,280px);height:auto">
      <label><input id="ai" type="checkbox"> ${this.t("ai")}</label>
      <button id="privateSave" disabled>${this.t("privateSave")}</button></div><button id="save" hidden>${this.t("save")}</button><p id="pending"></p>
      <button id="compare" hidden>${this.t("compare")}</button><button id="reviewed" hidden>${this.t("reviewed")}</button></details></section><section id="shoppingPane"><div id="shopping"><h2 class="sr">${this.t("shopping")}</h2>
      <details id="pickBox" hidden><summary><ha-icon icon="mdi:playlist-plus"></ha-icon>${this.t("addRecipes")}</summary>
      <input id="pickFilter" type="search" maxlength="100" aria-label="${this.t("pickFilter")}" placeholder="${this.t("pickFilter")}">
      <div id="pickItems"></div>
      <div class="pickto"><label><input id="pickLocal" type="checkbox"><select id="pickList" aria-label="${this.t("copyList")}"></select>
      <span id="pickNoLocal">${this.t("noLocal")}</span></label><a id="pickOpen" href="/todo">${this.t("openList")}</a></div>
      <div class="pickto"><label><input id="pickLidl" type="checkbox"> ${this.t("toLidl")}</label></div>
      <button id="pickAdd" type="button" class="pick" disabled>${this.t("pickAdd")}</button></details>
      <div id="copyBox"><label>${this.t("copyList")} <select id="copyTarget"></select></label>
      <label><input id="copyStaples" type="checkbox"> ${this.t("copyStaples")}</label><button id="copy" type="button" class="pick">${this.t("copyTo")}</button></div>
      <p id="copyNone" hidden>${this.t("copyNone")}</p>
      <div class="shop-top"><select id="group" aria-label="${this.t("shopping")}"><option value="categories">${this.t("categories")}</option><option value="recipes">${this.t("recipes")}</option></select>
      <button id="clearList" type="button" class="ghost danger" hidden>${this.t("clearList")}</button></div>
      <div id="groups"></div></div></section><section id="listsPane"><h2>${this.t("lists")}</h2>
      <div id="listTiles" class="tiles"></div>
      <form id="listForm" hidden><label>${this.t("listName")}<input id="listName" maxlength="100" required></label>
      <button class="pick">${this.t("saveList")}</button><button id="listCancel" type="button" class="ghost">${this.t("cancel")}</button></form>
      <div class="list-bar"><h3 id="listTitle"></h3><output id="listCount" aria-live="polite"></output><span class="grow"></span>
      <button id="renameList" type="button" class="ghost">${this.t("renameList")}</button><button id="deleteList" type="button" class="ghost danger">${this.t("deleteList")}</button></div>
      <div id="listItems" class="rgrid"></div>
      <div class="pager"><button id="listBack" type="button" class="ghost" hidden>${this.t("back")}</button><button id="listMore" type="button" class="ghost" hidden>${this.t("more")}</button></div></section><section id="planPane"><h2 class="sr">${this.t("planner")}</h2><form id="planForm" class="plan-bar" hidden><label>${this.t("planRecipe")} <select id="planRecipe"></select></label><label>${this.t("planDate")} <span class="date-wrap"><input id="planDate" type="date" required></span></label><button id="planAdd" class="pick">${this.t("planAdd")}</button></form><p id="planHead"></p><div id="today"></div><div id="days" aria-live="polite"></div></section>
      <section id="chatPane"><h2 class="sr">${this.t("tabChat")}</h2><div class="chat-bar"><select id="chatPick" aria-label="${this.t("chatPick")}"></select>
      <button id="chatNew" type="button" class="ghost"><ha-icon icon="mdi:plus"></ha-icon>${this.t("chatNew")}</button>
      <button id="chatDelete" type="button" class="ghost danger" hidden>${this.t("chatDelete")}</button>
      <label id="chatAgentWrap" hidden>${this.t("chatAgent")} <select id="chatAgent"></select></label></div>
      <details id="skillBox" hidden><summary><ha-icon icon="mdi:book-open-variant"></ha-icon><span id="skillSummary">${this.t("skills")}</span></summary>
      <div id="skillList"></div><button id="skillNew" type="button" class="ghost" hidden><ha-icon icon="mdi:plus"></ha-icon>${this.t("skillNew")}</button>
      <form id="skillForm" hidden><label>${this.t("skillSlug")} <input id="skillSlug" pattern="[a-z0-9][a-z0-9_\\-]{0,49}" maxlength="50" required></label>
      <label>${this.t("skillContent")} <textarea id="skillContent" rows="8" maxlength="32768" required></textarea></label>
      <div class="skill-actions"><button id="skillSave" class="pick">${this.t("skillSave")}</button><button id="skillCancel" type="button" class="ghost">${this.t("skillCancel")}</button></div></form></details>
      <div id="chatLog" aria-live="polite"></div>
      <div id="chatQuick" class="chips" hidden></div>
      <div id="chatPhotoPreview" hidden><img id="chatPhotoImg" alt=""><span id="chatPhotoName"></span><button id="chatPhotoClear" type="button" class="ghost" aria-label="${this.t("chatPhotoRemove")}">×</button></div>
      <form id="chatForm"><label id="chatPhotoBtn" title="${this.t("chatPhoto")}"><ha-icon icon="mdi:camera-plus-outline"></ha-icon><input id="chatPhoto" type="file" accept="image/*" aria-label="${this.t("chatPhoto")}"></label>
      <textarea id="chatText" rows="1" maxlength="4000" aria-label="${this.t("chatPlaceholder")}" placeholder="${this.t("chatPlaceholder")}"></textarea>
      <button id="chatSend"><ha-icon icon="mdi:send"></ha-icon><span class="sr">${this.t("chatSend")}</span></button></form></section></div><form id="editor" hidden novalidate></form></fieldset><output id="message" aria-live="polite"></output></main>`;
    this.el("menu").hass = this.ha;
    this.el("account").onchange = () => this.run(() => this.changeAccount());
    this.el("device").onchange = () => { this.attempt = null;
      try { localStorage.setItem(this.preferenceKey(), this.el("device").value); } catch {}
      this.el("switch").checked = false;
      this.status(); };
    this.el("views").querySelectorAll("[data-page]").forEach(button => {
      button.onclick = () => this.go(button.dataset.page);
    });
    this.el("group").onchange = () => this.updateShopping();
    this.el("chatNew").onclick = () => this.openChat(null);
    this.el("chatPick").onchange = () => this.openChat(this.el("chatPick").value || null);
    this.el("chatAgent").onchange = () => { try { localStorage.setItem("mc-chat-agent", this.el("chatAgent").value); } catch {} };
    this.el("chatDelete").onclick = () => this.deleteChat();
    this.el("skillNew").onclick = () => this.openSkillForm("", "---\nname: \ndescription: \n---\n\n");
    this.el("skillCancel").onclick = () => { this.el("skillForm").hidden = true; };
    this.el("skillForm").onsubmit = e => { e.preventDefault(); this.saveSkillForm(); };
    this.el("planForm").onsubmit = e => { e.preventDefault(); this.addPlanned(); };
    this.el("chatForm").onsubmit = e => { e.preventDefault(); this.sendChat(); };
    this.el("chatPhoto").onchange = async () => {
      const file = this.el("chatPhoto").files?.[0];
      this.el("chatPhoto").value = "";
      if (!file) return;
      try {
        const b64 = await readPhotoBase64(file);
        this.chatPhotoData = b64;
        this.el("chatPhotoImg").src = b64;
        this.el("chatPhotoName").textContent = file.name || this.t("chatPhoto");
        this.el("chatPhotoPreview").hidden = false;
        this.renderChatQuick();
      } catch {
        this.message(this.t("failed"));
      }
    };
    this.el("chatPhotoClear").onclick = () => this.clearChatPhoto();
    this.el("chatText").onkeydown = e => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); this.sendChat(); }
    };
    this.el("chatText").oninput = () => { const box = this.el("chatText"); box.style.height = "auto"; box.style.height = box.scrollHeight + "px"; };
    this.el("listBack").onclick = () => this.run(() => this.loadListRecipes(this.listPage - 1));
    this.el("listMore").onclick = () => this.run(() => this.loadListRecipes(this.listPage + 1));
    this.el("renameList").onclick = () => this.listForm("rename");
    this.el("listCancel").onclick = () => { this.el("listForm").hidden = true; };
    this.el("listForm").onsubmit = e => { e.preventDefault(); this.run(() => this.saveList()); };
    this.el("deleteList").onclick = () => this.confirmTwice(this.el("deleteList"), "deleteList",
      () => this.listWrite({action:"list_delete", list_id:this.listId}));
    this.el("copy").onclick = () => this.run(() => this.copyList());
    this.el("pickBox").addEventListener("toggle", () => { if (this.el("pickBox").open) this.run(() => this.loadPicker()); });
    this.el("pickFilter").oninput = () => this.renderPicker();
    this.el("pickAdd").onclick = () => this.run(() => this.addPicked());
    for (const id of ["pickLocal", "pickLidl"]) this.el(id).onchange = () => {
      try { localStorage.setItem("mc." + id, this.el(id).checked ? "1" : "0"); } catch {}
      this.pickButton();
    };
    this.el("pickList").onchange = () => { try { localStorage.setItem("mc.copyTarget", this.el("pickList").value); } catch {} this.copyTargets(); };
    this.el("clearList").onclick = () => this.confirmTwice(this.el("clearList"), "clearList", () => this.listAction({action:"clear", version:this.listVersion}));
    this.el("copyTarget").onchange = () => { try { localStorage.setItem("mc.copyTarget", this.el("copyTarget").value); } catch {} };
    this.el("find").onsubmit = e => { e.preventDefault(); this.pantryActive = false; this.el("pantryReset").hidden = true; this.run(() => this.search(1)); };
    this.el("pantryForm").onsubmit = e => { e.preventDefault(); this.run(() => this.searchPantry()); };
    this.el("pantryReset").onclick = () => this.run(() => this.resetPantry());
    this.el("pantryAddMissing").onclick = () => this.run(() => this.addMissingIngredients());
    this.el("noteBox").addEventListener("toggle", () => { if (this.el("noteBox").open && this.selected) this.loadRecipeNote(this.selected); });
    this.el("noteSave").onclick = () => this.run(() => this.saveRecipeNote());
    this.el("message").onclick = () => this.message("");
    this.el("newRecipe").onclick = () => this.run(() => this.openEditor());
    this.el("back").onclick = () => this.run(() => this.search(this.page - 1));
    this.el("more").onclick = () => this.run(() => this.search(this.page + 1));
    this.el("open").onclick = () => this.run(() => this.open());
    this.el("json").oninput = () => this.clearPreview();
    this.el("recheck").onclick = () => this.run(() => this.preview(JSON.parse(this.el("json").value)));
    this.el("photo").onchange = this.el("crop").onchange = () => this.run(async () => {
      this.cover = null;
      this.el("coverPreview").hidden = true;
      this.el("privateSave").textContent = this.t("privateSave");
      const file = this.el("photo").files[0];
      if (!file) {
        this.el("privateSave").disabled = !this.previewToken || !!this.pending || !this.account?.write;
        return;
      }
      this.el("privateSave").disabled = true;
      try {
        this.cover = await prepareCover(file, Number(this.el("crop").value) / 100);
        this.el("coverPreview").src = "data:image/jpeg;base64," + this.cover.thumbnail;
        this.el("coverPreview").hidden = false;
        this.el("privateSave").textContent = this.t("privateSaveImage");
        this.el("privateSave").disabled = false;
      } catch (err) {
        this.el("photo").value = "";
        this.el("privateSave").disabled = !this.previewToken || !!this.pending || !this.account?.write;
        throw err;
      }
    });
    this.el("privateSave").onclick = () => this.run(() => this.save(true));
    this.el("url").oninput = () => this.clearPreview();
    this.el("import").onsubmit = e => { e.preventDefault(); this.run(() => this.preview()); };
    this.el("save").onclick = () => this.run(() => this.save());
    this.el("compare").onclick = () => this.run(async () => {
      this.el("query").value = this.pending.title;
      this.filterList = null;
      this.renderFilter();
      await this.search(1, false);
    });
    this.el("reviewed").onclick = () => this.run(async () => {
      this.clearPreview();
      await this.ws("recover", {account:this.account.id, token:this.pending.token});
      await this.search(1);
    });
  }
  // The address selects the view: /mc-recipes, /mc-recipes/shopping, /mc-recipes/planner.
  view() {
    const path = location.pathname;
    if (path !== base && !path.startsWith(base + "/")) return null;
    const page = path.slice(base.length + 1).replace(/\/+$/, "");
    return ["shopping","planner","lists","chat"].includes(page) ? page : "title";
  }
  go(page) {
    const path = page === "title" ? base : base + "/" + page;
    if (location.pathname !== path) {
      history.pushState(null, "", path);
      window.dispatchEvent(new CustomEvent("location-changed", {detail:{replace:false}}));
    }
    this.show(page);
  }
  show(page, reload = false) {
    const content = this.el("content"), previous = content.dataset.view;
    if (previous !== page) this.closeEditor();
    if (previous === page && !reload) return;
    const scroll = this.scrollContainer();
    if (previous !== page) this.positions[previous] = scroll.scrollTop;
    content.dataset.view = page;
    for (const button of this.el("views").querySelectorAll("[data-page]")) {
      if (button.dataset.page === page) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    }
    if (page === "shopping") { this.shoppingSnapshot = null; this.copyTargets(); this.updateShopping(); }
    else clearTimeout(this.shoppingTimer);
    if (page === "planner") this.loadPlanner();
    if (page === "chat") this.loadChats();
    if (page === "lists") this.loadLists().catch(err => this.message(this.t(err.translation_key === "list_write_failed" ? "list_write_failed" : "recipe_list_unavailable")));
    scroll.scrollTop = this.positions[page] || 0;
  }
  scrollContainer() {
    for (let el = this; el; el = el.parentElement || el.getRootNode().host) {
      if (["scroll","auto"].includes(getComputedStyle(el).overflowY)) return el;
    }
    return document.scrollingElement;
  }
  // Cooking bot: the user's chats with a conversation agent, kept on the server.
  agents() {
    return Object.keys(this.ha.states).filter(id => id.startsWith("conversation."))
      .map(id => ({id, name:this.ha.states[id].attributes.friendly_name || id}))
      .sort((a, b) => (a.id === "conversation.home_assistant") - (b.id === "conversation.home_assistant") || a.name.localeCompare(b.name));
  }
  fillAgents(chosen) {
    const agents = this.agents(), select = this.el("chatAgent");
    let saved = null;
    try { saved = localStorage.getItem("mc-chat-agent"); } catch {}
    // An existing chat keeps its agent; a new one starts with the configured agent.
    const pick = [chosen, this.account?.chat_agent, saved, agents[0]?.id].find(id => id && agents.some(a => a.id === id));
    select.replaceChildren(...agents.map(a => new Option(a.name, a.id)));
    if (pick) select.value = pick;
    this.el("chatAgentWrap").hidden = !agents.length;
    return agents.length;
  }
  async loadChats(keep = true) {
    if (!this.account) return;
    const request = this.chatRequest = Symbol();
    try {
      const chats = await this.ws("chats", {account:this.account.id});
      if (request !== this.chatRequest) return;
      this.chats = chats;
      const current = keep && this.chat && chats.some(c => c.id === this.chat.id) ? this.chat.id : chats[0]?.id || null;
      await this.openChat(current);
      this.loadSkills().catch(() => {});
    } catch (err) { this.message(this.errorText(err)); }
  }
  async loadSkills() {
    if (!this.account) return;
    const account = this.account.id;
    const data = await this.ws("skills_list", {account});
    if (this.account?.id !== account) return;
    this.skills = data?.skills || [];
    this.renderSkills();
  }
  renderSkills() {
    const box = this.el("skillBox"), list = this.el("skillList"), add = this.el("skillNew");
    const skills = this.skills || [], admin = !!this.account?.admin;
    box.hidden = !admin && !skills.length;
    add.hidden = !admin;
    this.el("skillSummary").textContent = this.t("skills") + (skills.length ? ` (${skills.length})` : "");
    if (!skills.length) {
      list.replaceChildren(this.node("small", "", this.t("skillEmpty")));
      return;
    }
    list.replaceChildren(...skills.map(skill => {
      const row = this.node("div", "skill-row"), meta = this.node("div", "skill-meta");
      meta.append(this.node("strong", "", skill.name + " (" + skill.slug + ")"));
      if (skill.description) meta.append(this.node("small", "", skill.description));
      row.append(meta);
      if (admin) {
        const btns = this.node("div", "skill-btns");
        const edit = this.node("button", "ghost", this.t("skillEdit"));
        edit.type = "button";
        edit.onclick = () => this.run(async () => {
          const full = await this.ws("skill_get", {account:this.account.id, skill:skill.slug});
          this.openSkillForm(full.slug, full.content || "");
        });
        const del = this.node("button", "ghost danger skill-del", this.t("remove"));
        del.type = "button";
        del.onclick = () => this.confirmTwice(del, "remove", async () => {
          await this.ws("skill_delete", {account:this.account.id, skill:skill.slug});
          this.message(this.t("skillDeleted"), true);
          this.el("skillForm").hidden = true;
          await this.loadSkills();
        });
        btns.append(edit, del);
        row.append(btns);
      }
      return row;
    }));
  }
  openSkillForm(slug, content) {
    const form = this.el("skillForm"), slugInput = this.el("skillSlug"), body = this.el("skillContent");
    slugInput.value = slug; slugInput.readOnly = !!slug;
    body.value = content;
    form.hidden = false;
    (slug ? body : slugInput).focus();
  }
  async saveSkillForm() {
    const slug = this.el("skillSlug").value.trim().toLowerCase();
    const content = this.el("skillContent").value;
    if (!slug || !content.trim()) return;
    await this.run(async () => {
      await this.ws("skill_save", {account:this.account.id, skill:slug, content});
      this.el("skillForm").hidden = true;
      this.message(this.t("skillSaved"), true);
      await this.loadSkills();
    });
  }
  async openChat(id) {
    const pick = this.el("chatPick");
    pick.replaceChildren(new Option(this.t("chatNew"), ""), ...(this.chats || []).map(c => new Option(c.title, c.id)));
    pick.value = id || "";
    this.chat = id ? await this.ws("chat_get", {account:this.account.id, chat_id:id}).catch(() => null) : null;
    const delete_ = this.el("chatDelete");
    delete_.hidden = !this.chat; delete delete_.dataset.armed; clearTimeout(delete_.disarm); delete_.textContent = this.t("chatDelete");
    const hasAgents = this.fillAgents(this.chat?.agent_id);
    this.renderChat(hasAgents);
    this.el("chatText").disabled = this.el("chatSend").disabled = !hasAgents;
  }
  renderChat(hasAgents = true, pending = null) {
    const log = this.el("chatLog");
    const bubbles = [...(this.chat?.messages || []), ...(pending ? [pending] : [])].map(m => {
      const div = document.createElement("div");
      div.className = "bubble " + m.role + (m.error ? " error" : "") + (m.thinking ? " thinking" : "");
      div.textContent = m.text;
      return div;
    });
    if (!bubbles.length) {
      const hint = document.createElement("p");
      hint.className = "hint";
      hint.textContent = this.t(hasAgents ? "chatEmpty" : "chatNoAgent");
      bubbles.push(hint);
    }
    log.replaceChildren(...bubbles);
    log.scrollTop = log.scrollHeight;
    this.renderChatQuick(hasAgents);
  }
  clearChatPhoto() {
    this.chatPhotoData = null;
    this.el("chatPhotoPreview").hidden = true;
    this.el("chatPhotoImg").removeAttribute("src");
    this.el("chatPhotoName").textContent = "";
    this.renderChatQuick();
  }
  renderChatQuick(hasAgents = true) {
    const wrap = this.el("chatQuick");
    if (!wrap) return;
    if (!hasAgents || this.chatBusy) { wrap.hidden = true; wrap.replaceChildren(); return; }
    const de = this.ha?.language?.startsWith("de");
    const hasPhoto = !!this.chatPhotoData;
    const emptyChat = !(this.chat?.messages?.length);
    const items = hasPhoto ? [
      ["chatQuickLeftovers", de ? "Welche meiner Rezepte passen zu den Zutaten auf dem Foto? Nutze find_recipes_by_ingredients und nenne fehlende Zutaten." : "Which of my recipes match the ingredients in this photo? Use find_recipes_by_ingredients and list missing items."],
      ["chatQuickAdapt", de ? "Schlag mir konkrete Rezeptanpassungen anhand dieses Fotos vor." : "Suggest concrete recipe adjustments based on this photo."],
      ["chatQuickImport", de ? "Lies das Rezept auf dem Foto ein und bereite es zum Speichern für den Monsieur Cuisine vor." : "Extract the recipe from this photo and prepare it to save for Monsieur Cuisine."],
    ] : (emptyChat ? [
      ["chatQuickLeftovers", de ? "Hilf mir Reste zu verwerten — frag mich nach Zutaten oder nutze find_recipes_by_ingredients." : "Help me cook with leftovers using find_recipes_by_ingredients."],
      ["chatQuickPlan", de ? "Was steht diese Woche im Wochenplan?" : "What is on my weekly meal plan?"],
      ["chatQuickShop", de ? "Was steht aktuell auf meiner Einkaufsliste?" : "What is currently on my shopping list?"],
    ] : []);
    wrap.hidden = !items.length;
    wrap.replaceChildren(...items.map(([key, prompt]) => {
      const btn = this.node("button", "chip", this.t(key));
      btn.type = "button"; btn.dataset.quick = key;
      btn.onclick = () => { this.el("chatText").value = prompt; this.sendChat(); };
      return btn;
    }));
  }
  async sendChat() {
    const box = this.el("chatText"), text = box.value.trim(), image = this.chatPhotoData || undefined;
    if ((!text && !image) || this.chatBusy || !this.account) return;
    this.chatBusy = true;
    const send = this.el("chatSend");
    send.disabled = true;
    const de = this.ha?.language?.startsWith("de");
    const shownText = image ? (text ? "📷 " + text : (de ? "📷 Foto" : "📷 Photo")) : text;
    const shown = {...(this.chat || {messages:[]})};
    shown.messages = [...shown.messages, {role:"user", text:shownText}];
    this.chat = shown;
    box.value = ""; box.style.height = "auto";
    this.clearChatPhoto();
    this.renderChat(true, {role:"assistant", text:this.t("chatThinking"), thinking:true});
    try {
      const chat = await this.ws("chat_send", {account:this.account.id, chat_id:shown.id || undefined, text,
        ...(image ? {image} : {}),
        agent_id:this.el("chatAgent").value || undefined, language:this.ha.language});
      this.chat = chat;
      const known = (this.chats || []).filter(c => c.id !== chat.id);
      this.chats = [{id:chat.id, title:chat.title, agent_id:chat.agent_id, updated:chat.updated}, ...known];
      const pick = this.el("chatPick");
      pick.replaceChildren(new Option(this.t("chatNew"), ""), ...this.chats.map(c => new Option(c.title, c.id)));
      pick.value = chat.id;
      this.el("chatDelete").hidden = false;
      this.renderChat();
    } catch (err) {
      shown.messages = [...shown.messages, {role:"assistant", text:this.errorText(err), error:true}];
      this.chat = shown;
      this.renderChat();
      if (!shown.id) { box.value = text; box.style.height = "auto"; box.style.height = box.scrollHeight + "px"; }
    } finally {
      this.chatBusy = false; send.disabled = false; this.renderChatQuick(true); box.focus();
    }
  }
  async deleteChat() {
    const button = this.el("chatDelete");
    if (!this.chat) return;
    if (!button.dataset.armed) {
      button.dataset.armed = "1"; button.textContent = this.t("chatConfirm");
      clearTimeout(button.disarm);
      button.disarm = setTimeout(() => { delete button.dataset.armed; button.textContent = this.t("chatDelete"); }, 4000);
      return;
    }
    await this.ws("chat_delete", {account:this.account.id, chat_id:this.chat.id}).catch(() => {});
    this.chat = null;
    await this.loadChats(false);
  }
  renderPlanRecipes(items) {
    const recipePick = this.el("planRecipe");
    const prev = recipePick.value;
    const ownItems = items.filter(item => item.id && (!item.source || item.source === "own"));
    const sourceItems = ownItems.length ? ownItems : items.filter(item => item.id);
    const lang = this.ha?.language;
    const byTitle = (a, b) => (a.title || "").localeCompare(b.title || "", lang, {sensitivity:"base"});
    const byName = (a, b) => this.listTitle(a).localeCompare(this.listTitle(b), lang, {sensitivity:"base"});
    const customLists = (this.lists || []).filter(list => list.id !== 0).sort(byName);
    const groups = [];
    const placed = new Set();
    for (const list of customLists) {
      const members = sourceItems
        .filter(item => item.translation_id != null && this.memberships.get(String(item.translation_id))?.has(list.id))
        .sort(byTitle);
      if (!members.length) continue;
      for (const item of members) placed.add(item.id);
      groups.push([this.listTitle(list), members]);
    }
    const favList = (this.lists || []).find(list => list.id === 0);
    if (favList) {
      const favOnly = sourceItems
        .filter(item => !placed.has(item.id) && item.translation_id != null && this.memberships.get(String(item.translation_id))?.has(0))
        .sort(byTitle);
      if (favOnly.length) {
        for (const item of favOnly) placed.add(item.id);
        groups.push([this.listTitle(favList), favOnly]);
      }
    }
    const rest = sourceItems.filter(item => !placed.has(item.id)).sort(byTitle);
    if (groups.length) {
      if (rest.length) groups.push([this.t("mine"), rest]);
      recipePick.replaceChildren(...groups.map(([label, list]) => {
        const group = document.createElement("optgroup");
        group.label = label;
        group.append(...list.map(item => new Option(item.title, String(item.id))));
        return group;
      }));
    } else {
      recipePick.replaceChildren(...rest.map(item => new Option(item.title, String(item.id))));
    }
    if (prev && Array.from(recipePick.options).some(opt => opt.value === prev)) recipePick.value = prev;
  }
  async addPlanned() {
    const recipeId = Number(this.el("planRecipe").value);
    const day = this.el("planDate").value;
    if (!recipeId || !day) return;
    await this.run(async () => {
      await this.ws("planner_add", {account:this.account.id, recipe_id:recipeId, day});
      await this.loadPlanner();
    });
  }
  async loadPlanner() {
    const account = this.account.id, request = this.planRequest = Symbol();
    const days = this.el("days"), hero = this.el("today"), head = this.el("planHead");
    const form = this.el("planForm"), recipePick = this.el("planRecipe"), datePick = this.el("planDate");
    const iso = date => [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"), String(date.getDate()).padStart(2, "0")].join("-");
    const today = iso(new Date());
    form.hidden = !this.account?.write;
    if (!datePick.value) datePick.value = today;
    hero.replaceChildren(); head.textContent = "";
    days.replaceChildren(...[1, 2, 3].map(() => this.skeleton()));
    try {
      const [rows, shopping, own] = await Promise.all([
        this.ws("planner", {account}),
        this.ws("shopping", {account}).catch(() => null),
        this.account?.write ? this.ws("search", {account, query:""}).catch(() => null) : Promise.resolve(null),
        this.account?.write && !this.lists.length ? this.refreshLists().catch(() => false) : Promise.resolve(true),
      ]);
      if (this.planRequest !== request || this.account?.id !== account) return;
      if (this.account?.write && own?.items) this.renderPlanRecipes(own.items);
      days.replaceChildren();
      if (!rows.length) { days.append(this.emptyBox("calendar-blank-outline", this.t("planEmpty"))); return; }
      const ingredients = new Map((shopping?.recipes || []).map(group => [simplify(group.name), group.items]));
      const minutes = rows.reduce((sum, row) => sum + (Number(row.duration) || 0), 0);
      const open = (shopping?.categories || []).reduce((sum, group) => sum + group.items.filter(item => !item.done).length, 0);
      head.textContent = [rows.length + " " + this.t(rows.length === 1 ? "dish" : "dishes"), minutes ? this.t("cookTime") + " " + this.minutes(minutes) : "",
        shopping ? open + " " + this.t("openItems") : ""].filter(Boolean).join(" · ");
      const planned = Map.groupBy ? Map.groupBy(rows, row => row.day) : rows.reduce((map, row) => map.set(row.day, [...(map.get(row.day) || []), row]), new Map());
      const first = today < rows[0].day ? today : rows[0].day;
      const cursor = new Date(first + "T12:00:00"), last = new Date(rows.at(-1).day + "T12:00:00");
      for (; cursor <= last; cursor.setDate(cursor.getDate() + 1)) {
        const day = iso(cursor), entries = planned.get(day) || [];
        const card = document.createElement("article");
        card.className = "day" + (day === today ? " today" : day < today ? " past" : "") + (entries.length ? "" : " empty");
        const label = document.createElement("strong");
        label.textContent = (day === today ? this.t("today") + " · " : "") +
          cursor.toLocaleDateString(this.ha.language, {weekday:"short", month:"short", day:"numeric"});
        card.append(label);
        if (!entries.length) {
          const none = document.createElement("small");
          none.textContent = this.t("nothing");
          card.append(none);
        }
        // Today's dish stands large above the week; its day card keeps only title and time.
        entries.forEach((recipe, i) => card.append(...this.dish(recipe, ingredients, false, day === today && i === 0)));
        days.append(card);
      }
      const tonight = planned.get(today)?.[0];
      if (tonight) hero.append(...this.dish(tonight, ingredients, true));
    } catch {
      if (this.planRequest === request && this.account?.id === account) {
        days.replaceChildren(this.emptyBox("calendar-alert", this.t("planner_unavailable")));
      }
    }
  }
  // Ready time from the list's choice (15-minute steps), 19:00 by default.
  readyAt() {
    let ready = "19:00";
    try { ready = localStorage.getItem("mc.readyAt") || ready; } catch {}
    return /^(1\d|2[0-3]):(00|15|30|45)$/.test(ready) ? ready : "19:00";
  }
  startText(duration) {
    const [h, m] = this.readyAt().split(":").map(Number);
    const at = ((h * 60 + m - duration) % 1440 + 1440) % 1440;
    return this.t("startAt") + " " + this.clock(Math.floor(at / 60), at % 60);
  }
  // Start time and ready-time choice share one format: HA's 12/24-hour setting, else the HA language default.
  clock(hour, minute) {
    const format = this.ha.locale?.time_format;
    const options = {hour:"numeric", minute:"2-digit", ...(format === "12" ? {hour12:true} : format === "24" ? {hour12:false} : {})};
    return new Date(2000, 0, 1, hour, minute).toLocaleTimeString(this.ha.language, options);
  }
  minutes(total) {
    const hours = Math.floor(total / 60), rest = total % 60;
    return (hours ? hours + " h " : "") + (rest || !hours ? rest + " min" : "").trim();
  }
  // One planned dish: picture, title, time, links and its ingredients from the shopping list.
  dish(recipe, ingredients, large, compact = false) {
    const parts = [];
    if (recipe.image?.startsWith("https://")) {
      const img = document.createElement("img");
      img.loading = "lazy"; img.alt = ""; img.referrerPolicy = "no-referrer"; img.src = recipe.image;
      parts.push(img);
    }
    const body = document.createElement("div");
    const title = document.createElement(large ? "h3" : "span");
    title.textContent = recipe.title;
    if (large) {
      const tag = document.createElement("small");
      tag.textContent = this.t("today");
      body.append(tag);
    }
    body.append(title);
    if (recipe.duration) {
      const time = document.createElement("small");
      time.className = "time";
      time.textContent = this.minutes(Number(recipe.duration));
      body.append(time);
      if (large) {
        // Ready time and start time on one line: the choice beside its label, the start time beside it.
        // Own choice instead of the native time field: its display follows the browser or OS, not HA.
        const row = document.createElement("div"), label = document.createElement("label");
        const input = document.createElement("select"), start = document.createElement("strong");
        row.className = "ready"; start.className = "start-time";
        for (let at = 10 * 60; at < 24 * 60; at += 15) {
          const value = String(Math.floor(at / 60)).padStart(2, "0") + ":" + String(at % 60).padStart(2, "0");
          input.append(new Option(this.clock(Math.floor(at / 60), at % 60), value));
        }
        input.value = this.readyAt();
        label.append(this.t("readyAt"), input);
        start.dataset.duration = recipe.duration;
        input.onchange = () => {
          try { localStorage.setItem("mc.readyAt", input.value); } catch {}
          this.shadowRoot.querySelectorAll(".start-time").forEach(el => { el.textContent = this.startText(Number(el.dataset.duration)); });
        };
        start.textContent = this.startText(Number(recipe.duration));
        row.append(label, start);
        body.append(row);
      } else if (compact) {
        // Today's day card: the actions are in the large card above, so it shows when to start.
        const start = document.createElement("strong");
        start.className = "start-time";
        start.dataset.duration = recipe.duration;
        start.textContent = this.startText(Number(recipe.duration));
        body.append(start);
      }
    }
    const links = document.createElement("div");
    links.className = "links";
    const url = this.recipeUrl(recipe);
    if (url) {
      const link = document.createElement("a");
      link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer"; link.className = "button icon-link";
      link.append(this.icon("open-in-new"), this.t("web"));
      links.append(link);
    }
    if (recipe.id && this.account.devices.length) {
      const pick = document.createElement("button");
      pick.type = "button"; pick.className = "pick"; pick.textContent = this.t("select");
      pick.onclick = async () => { await this.run(() => this.pick(recipe)); this.choose(recipe); };
      links.append(pick);
    }
    if (links.childElementCount && !compact) body.append(links);
    if (!compact && recipe.entry_id && this.account?.write) {
      const edit = document.createElement("div");
      edit.className = "plan-edit";
      const moveWrap = document.createElement("span");
      moveWrap.className = "date-wrap";
      const moveDate = document.createElement("input");
      moveDate.type = "date"; moveDate.className = "plan-move-date"; moveDate.value = recipe.day || "";
      moveDate.setAttribute("aria-label", this.t("planDate"));
      moveWrap.append(moveDate);
      const moveBtn = document.createElement("button");
      moveBtn.type = "button"; moveBtn.className = "ghost plan-move"; moveBtn.textContent = this.t("planMove");
      moveBtn.onclick = () => {
        if (!moveDate.value) return;
        this.run(async () => {
          await this.ws("planner_move", {account:this.account.id, entry_id:recipe.entry_id, day:moveDate.value});
          await this.loadPlanner();
        });
      };
      const removeBtn = document.createElement("button");
      removeBtn.type = "button"; removeBtn.className = "ghost danger plan-remove"; removeBtn.textContent = this.t("remove");
      removeBtn.onclick = () => {
        if (!removeBtn.dataset.armed) {
          removeBtn.dataset.armed = "1"; removeBtn.textContent = this.t("confirmAgain");
          clearTimeout(removeBtn.disarm);
          removeBtn.disarm = setTimeout(() => { delete removeBtn.dataset.armed; removeBtn.textContent = this.t("remove"); }, 4000);
          return;
        }
        clearTimeout(removeBtn.disarm);
        this.run(async () => {
          await this.ws("planner_remove", {account:this.account.id, entry_id:recipe.entry_id});
          await this.loadPlanner();
        });
      };
      edit.append(moveWrap, moveBtn, removeBtn);
      body.append(edit);
    }
    const items = compact ? null : ingredients.get(simplify(recipe.title));
    if (items?.length) {
      const box = document.createElement("details"), summary = document.createElement("summary"), list = document.createElement("ul");
      summary.textContent = this.t("ingredients") + " (" + items.filter(item => !item.done).length + "/" + items.length + ")";
      for (const item of items) {
        const row = document.createElement("li");
        row.textContent = (item.done ? "✓ " : "") + item.text;
        list.append(row);
      }
      box.append(summary, list);
      body.append(box);
    }
    parts.push(body);
    return parts;
  }
  // From the plan to the recipe tab, with the dish selected and ready for the Smart.
  async pick(recipe) {
    this.go("title");
    this.filterList = null;
    this.renderFilter();
    this.el("query").value = recipe.title;
    await this.search(1);
  }
  // Runs after the controls are enabled again, so the click reaches the result.
  // Tapping a dish folds out its ingredients; they are fetched when the list is opened.
  showIngredients(recipe) {
    const box = this.el("recipeIngredients"), list = this.el("recipeIngredientList");
    box.open = false; box.hidden = !recipe.id; box.dataset.loaded = "";
    this.el("servingsRow").hidden = true; this.el("addShopping").hidden = true;
    list.replaceChildren();
    box.ontoggle = async () => {
      if (!box.open || box.dataset.loaded === String(recipe.id)) return;
      box.dataset.loaded = String(recipe.id);
      const line = text => { const row = document.createElement("li"); row.textContent = text; return row; };
      list.replaceChildren(line(this.t("ingredientsLoading")));
      try {
        // Own recipes come in the editor's form; catalogue, favourite and planner recipes as plain lines.
        const own = !recipe.source || recipe.source === "own";
        const data = await this.ws(own ? "recipe_get" : "catalog_get", {account:this.account.id, recipe_id:Number(recipe.id)});
        if (this.selected !== recipe) return;
        const rows = own
          ? (data.groups || []).flatMap(group => group.ingredients || [])
          : data.ingredient_rows || (data.ingredients || []).map(name => ({amount:"", unit:"", name}));
        this.renderIngredients(rows, Number(data.servings) || 0, recipe, own);
      } catch {
        box.dataset.loaded = "";
        if (this.selected === recipe) list.replaceChildren(line(this.t("ingredientsFailed")));
      }
    };
  }
  // Amounts in the ingredient list follow the servings: "2 1/2", "1,5" and "½" are read, others stay as they are.
  parseAmount(text) {
    const value = String(text ?? "").trim().replace(",", ".");
    if (!value) return null;
    const fractions = {"½":.5, "¼":.25, "¾":.75, "⅓":1 / 3, "⅔":2 / 3, "⅛":.125};
    const mixed = value.match(/^(\d+)?\s*([½¼¾⅓⅔⅛])$/);
    if (mixed) return Number(mixed[1] || 0) + fractions[mixed[2]];
    const parts = value.match(/^(?:(\d+)\s+)?(\d+)\/(\d+)$/);
    if (parts) return Number(parts[1] || 0) + Number(parts[2]) / Number(parts[3]);
    return /^\d+(?:\.\d+)?$/.test(value) ? Number(value) : null;
  }
  renderIngredients(rows, base, recipe, own) {
    const list = this.el("recipeIngredientList"), row = this.el("servingsRow");
    const less = this.el("servingsLess"), more = this.el("servingsMore"), now = this.el("servingsNow");
    let servings = base;
    // The shopping list chosen under Configure; without one only catalogue recipes can go to the Lidl list.
    const targets = this.account.shopping_list ? ["local"] : own ? [] : ["lidl"];
    const add = this.el("addShopping");
    add.hidden = !this.account.write || !rows.length || !targets.length;
    add.onclick = () => this.run(async () => {
      const result = await this.ws("shopping_add", {account:this.account.id, recipe_ids:[Number(recipe.id)], targets,
        ...(base && targets[0] === "local" ? {servings} : {})});
      const added = Object.values(result).reduce((sum, part) => sum + (part?.added || 0) + (part?.updated || 0), 0);
      const text = added ? this.t("shoppingAdded") + (base && targets[0] === "local" ? " · " + servings + " " + this.t("forServings") : "")
        : this.t("shoppingAlready");
      this.message(text, true);
    });
    const draw = () => {
      const factor = base ? servings / base : 1;
      list.replaceChildren(...(rows.length ? rows.map(item => {
        const number = this.parseAmount(item.amount), line = document.createElement("li");
        const amount = number === null || !base ? item.amount
          : (number * factor).toLocaleString(this.ha.language, {maximumFractionDigits:2, useGrouping:false});
        line.textContent = [amount, item.unit, item.name].filter(Boolean).join(" ");
        return line;
      }) : [Object.assign(document.createElement("li"), {textContent:this.t("ingredientsNone")})]));
      now.textContent = servings;
      less.disabled = servings <= 1; more.disabled = servings >= 99;
    };
    row.hidden = !base || !rows.length;
    less.onclick = () => { servings = Math.max(1, servings - 1); draw(); };
    more.onclick = () => { servings = Math.min(99, servings + 1); draw(); };
    draw();
  }
  choose(recipe) {
    if (this.el("content").dataset.view !== "title") return;
    const buttons = Array.from(this.el("items").querySelectorAll("button[aria-pressed]"));
    const target = buttons.find(b => b.dataset.id === String(recipe.id)) ||
      buttons.find(b => b.querySelector("strong")?.textContent === recipe.title);
    target?.click();
    target?.scrollIntoView({block:"center"});
  }
  // A Local Kitchen has no Smart and no website: its texts must not promise either.
  get localKitchen() { return this.account?.region === "LOCAL"; }
  publishText() { return this.t(this.localKitchen ? "saveRecipe" : "toSmart"); }
  publishedText() { return this.t(this.localKitchen ? "edited" : "onSmart"); }
  recipeUrl(recipe) {
    const lang = this.account.region === "DE" ? "de" : "en";
    const ownUrl = !this.localKitchen && (recipe.source === "own" || String(recipe.status || "").startsWith("private")) && /^\d+$/.test(String(recipe.id))
      ? `https://www.monsieur-cuisine.com/${lang}/preview-recipe?recipe-id=${recipe.id}` : "";
    const url = ownUrl || recipe.web_url;
    return typeof url === "string" && /^https:\/\/www\.monsieur-cuisine\.com\//.test(url) && !/\/null\/?$/.test(url) ? url : "";
  }
  clearPreview() {
    this.cover = null;
    this.el("photo").value = "";
    this.el("coverPreview").removeAttribute("src");
    this.el("coverPreview").hidden = true;
    this.el("privateSave").textContent = this.t("privateSave");
    this.el("privateSave").disabled = this.el("photoTools").hidden = true;
    this.el("ai").checked = false;
    this.previewToken = null; this.el("preview").textContent = ""; this.el("save").hidden = true;
  }
  preferenceKey() {
    return "mc.preferredSmart." + this.ha.user.id + "." + this.account.id;
  }
  async changeAccount() {
    this.account = this.accounts.find(a => a.id === this.el("account").value);
    this.pending = this.selected = this.attempt = null;
    this.listVersion = undefined;
    const clear = this.el("clearList");
    clearTimeout(clear.disarm); delete clear.dataset.armed; clear.textContent = this.t("clearList");
    this.positions = {};
    this.el("views").hidden = !this.account;
    this.el("days").replaceChildren();
    this.chat = null; this.chats = []; this.el("chatLog").replaceChildren();
    this.shoppingSnapshot = null;
    this.el("groups").replaceChildren();
    this.pickRecipes = this.pickAccount = this.listed = null;
    this.el("pickBox").open = false; this.el("pickBox").hidden = true; this.el("pickItems").replaceChildren();
    this.closeEditor();
    this.lists = []; this.memberships = new Map(); this.listId = 0; this.filterList = null;
    this.renderFilter();
    this.el("listForm").hidden = true;
    this.el("saveBox").hidden = true;
    this.el("listItems").replaceChildren();
    if (this.account) this.refreshLists().catch(() => {});
    if (this.account) this.show(this.view() || "title", true);
    this.clearPreview();
    this.el("items").after(this.el("actions"));
    this.el("actions").hidden = true;
    for (const id of ["items","status","pending"]) this.el(id).replaceChildren();
    this.el("compare").hidden = this.el("reviewed").hidden = true;
    this.el("json").value = this.el("url").value = this.el("query").value = "";
    this.el("edit").hidden = !this.account?.write;
    this.el("switch").checked = false;
    this.el("content").hidden = !this.account;
    this.el("import").hidden = !this.account?.write;
    this.el("newRecipe").hidden = !this.account?.write;
    if (!this.account) return;
    this.options("device", this.account.devices);
    let preferred;
    try { preferred = localStorage.getItem(this.preferenceKey()); } catch {}
    const target = this.account.devices.length === 1 ? this.account.devices[0] :
      this.account.devices.find(d => d.id === preferred);
    if (target) this.el("device").value = target.id;
    this.el("deviceLabel").hidden = this.account.devices.length < 2;
    for (const id of ["open", "switchLabel"]) this.el(id).hidden = this.localKitchen;
    await this.search(1);
  }
  async search(page, catalog = page === 1 || this.catalog) {
    this.catalog = catalog;
    const filtered = this.filterList != null;
    const items = this.el("items");
    const actions = this.el("actions");
    items.after(actions);
    actions.hidden = true;
    items.replaceChildren(...[1, 2, 3].map(() => this.skeleton()));
    let result;
    try {
      result = filtered ? await this.listResults(this.filterList)
        : await this.ws("search", {account:this.account.id, query:this.el("query").value.trim(), include_catalog:catalog, page});
    } catch (err) {
      items.replaceChildren();
      throw err;
    }
    this.page = page;
    this.selected = null;
    this.el("back").hidden = page === 1;
    this.el("more").hidden = !(result.has_more ?? (page * 30 < result.total));
    items.replaceChildren();
    // Catalogue copies with the same title and duration are one dish; prefer the one on the list or plan.
    const household = source => ["shopping","planner","favorite"].includes(source);
    const unique = [], copies = new Map();
    for (const recipe of result.items) {
      const key = simplify(recipe.title) + "|" + (recipe.duration ?? "");
      const prior = filtered || recipe.source === "own" || recipe.status === "draft" ? null : copies.get(key);
      if (!prior) { const entry = {...recipe, versions:1}; copies.set(key, entry); unique.push(entry); continue; }
      prior.versions += 1;
      if (household(recipe.source) && !household(prior.source)) Object.assign(prior, recipe, {versions:prior.versions});
    }
    // Titles containing every search word come first, the rest follows as similar recipes.
    const terms = simplify(this.el("query").value).split(" ").filter(Boolean);
    const hit = recipe => terms.every(term => simplify(recipe.title).includes(term));
    const matches = unique.filter(hit), similar = unique.filter(recipe => !hit(recipe));
    let ordered = terms.length ? [...matches, ...similar] : unique;
    // Without a search word the start view shows this week's plan above the own recipes.
    let planned = [];
    if (!filtered && !terms.length && page === 1) {
      try {
        const now = new Date(), end = new Date(now); end.setDate(end.getDate() + 6);
        const iso = date => [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"), String(date.getDate()).padStart(2, "0")].join("-");
        const rows = await this.ws("planner", {account:this.account.id});
        const seen = new Set();
        planned = rows.filter(row => row.id && row.day >= iso(now) && row.day <= iso(end) && !seen.has(row.id) && seen.add(row.id))
          .map(row => ({...row, source:"planner"}));
      } catch {}
      ordered = [...planned, ...ordered];
    }
    // A refused favourites list is a lasting state: say it once per account, not on every search.
    const notes = (result.incomplete || []).filter(source => source !== "favorite" || !this.favoritesNoted.has(this.account.id)).map(source => source === "favorite"
      ? this.t("favoritesFailed") : this.t("missing") + ": " + this.t(source));
    if (result.incomplete?.includes("favorite")) this.favoritesNoted.add(this.account.id);
    this.el("count").textContent = [...(terms.length ? [this.t("found") + ": " + ordered.length] : []), ...notes].join(" · ");
    if (!ordered.length) items.append(this.emptyBox("magnify-close", this.t("empty")));
    this.pending = result.pending;
    for (const recipe of ordered) {
      const heading = terms.length ? (matches.length && recipe === similar[0] ? "similar" : "")
        : planned.length ? (recipe === planned[0] ? "week" : recipe === unique[0] ? "mine" : "") : "";
      if (heading) {
        const label = document.createElement("p");
        label.className = "similar";
        label.textContent = this.t(heading);
        items.append(label);
      }
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.id = recipe.id;
      const media = this.node("span", "media");
      if (recipe.image?.startsWith("https://")) {
        const img = document.createElement("img");
        img.loading = "lazy"; img.alt = ""; img.referrerPolicy = "no-referrer"; img.src = recipe.image;
        media.append(img);
      } else {
        media.append(this.icon("chef-hat"));
      }
      button.append(media);
      const details = this.node("span", "card-body"), title = document.createElement("strong"), meta = document.createElement("small");
      title.textContent = recipe.title;
      // Under "This week" the weekday replaces the source label.
      const fields = recipe.day && !terms.length ? [] : [this.t(recipe.source || "own")];
      if (recipe.catalog_source && recipe.catalog_source !== recipe.source) fields.push(this.t(recipe.catalog_source));
      if (recipe.favorite && recipe.source !== "favorite") fields.push(this.t("favorite"));
      if (recipe.day) fields.unshift(new Date(recipe.day + "T12:00:00").toLocaleDateString(this.ha.language, {weekday:"long"}));
      if (recipe.duration) fields.push(recipe.duration + " min");
      if (recipe.serving) fields.push([recipe.serving, typeof recipe.unit === "string" ? recipe.unit : ""].join(" ").trim());
      if (recipe.status === "draft") fields.push(this.t("draft"));
      if (recipe.versions > 1) fields.push(recipe.versions + " " + this.t("versions"));
      meta.textContent = fields.join(" · ");
      details.append(title, meta);
      button.append(details);
      button.setAttribute("aria-pressed", "false");
      button.onclick = () => {
        items.querySelector('[aria-pressed=true]')?.setAttribute("aria-pressed", "false");
        button.setAttribute("aria-pressed", "true");
        this.selected = recipe;
        const url = this.recipeUrl(recipe);
        const link = this.el("web");
        link.hidden = !url;
        if (link.hidden) link.removeAttribute("href");
        else link.href = url;
        button.after(actions);
        actions.hidden = false;
        this.renderSaveChips();
        this.renderRemixChips(recipe);
        this.resetNoteBox();
        const addMiss = this.el("pantryAddMissing");
        addMiss.hidden = !(recipe.missing?.length && this.account?.shopping_list);
        this.showIngredients(recipe);
        const photo = this.el("photoBox"), change = this.photoButton(recipe, () => this.search(this.page, false));
        const publish = this.publishButton(recipe, () => this.search(this.page, false));
        const editing = this.editButton(recipe, () => this.search(this.page, false));
        const trash = this.deleteButton(recipe, () => this.search(this.page, false));
        photo.replaceChildren(...[publish, editing, change, trash].filter(Boolean));
        photo.hidden = !change && !publish && !editing && !trash;
        this.status();
      };
      items.append(button);
    }
    this.el("compare").hidden = !this.pending;
    this.el("pending").textContent = this.pending ? this.t("check") + ". " + this.pending.title : "";
    this.el("reviewed").hidden = !this.pending?.token || !this.account.write;
    const canSave = !!this.previewToken && !this.pending && !!this.account.write;
    this.el("photoTools").hidden = !canSave;
    this.el("privateSave").disabled = !canSave;
    this.el("save").hidden = !canSave;
    this.status();
  }
  connectedCallback() {
    if (this.view() === "title" && location.pathname !== base) history.replaceState(history.state, "", base);
    this.located = () => { const page = this.view(); if (page && this.account) this.show(page); };
    window.addEventListener("popstate", this.located);
    window.addEventListener("location-changed", this.located);
  }
  disconnectedCallback() {
    clearTimeout(this.shoppingTimer);
    window.removeEventListener("popstate", this.located);
    window.removeEventListener("location-changed", this.located);
  }
  async updateShopping() {
    clearTimeout(this.shoppingTimer);
    const request = this.shoppingRequest = Symbol();
    const account = this.account?.id;
    if (!account || this.el("content").dataset.view !== "shopping" || !this.isConnected) return;
    const groups = this.el("groups");
    if (!groups.childElementCount) {
      const box = this.node("div", "rcard skeleton"), body = this.node("div", "body");
      body.append(this.node("div", "line"), this.node("div", "line short"), this.node("div", "line"));
      box.append(body);
      groups.replaceChildren(box);
    }
    try {
      const data = await this.ws("shopping", {account});
      if (request !== this.shoppingRequest || account !== this.account?.id) return;
      this.listed = new Set(data.listed || []);
      this.el("pickBox").hidden = !(this.account.write && this.account.list);
      if (this.el("pickBox").open) this.renderPicker();
      const mode = this.el("group").value;
      this.listVersion = data.version;
      const snapshot = JSON.stringify([mode, data[mode]]);
      if (snapshot === this.shoppingSnapshot) return;
      this.shoppingSnapshot = snapshot;
      const previous = new Map(Array.from(groups.children, el => [el.dataset.key, el.open]));
      const focused = this.shadowRoot.activeElement?.closest("#groups details")?.dataset.key;
      // By category: supermarket aisles, staples and bought items folded away at the end.
      let source = data[mode].map(group => ({name:group.name || this.t("other"), id:group.id, items:group.items, open:true, icon:"silverware-variant"}));
      if (mode === "categories") {
        const aisles = new Map(aisleOrder.map(key => [key, []])), done = [];
        for (const group of data[mode]) for (const item of group.items)
          (item.done ? done : aisles.get(aisleOrder.includes(item.aisle) ? item.aisle : "other")).push(item);
        source = [...aisleOrder.filter(key => aisles.get(key).length).map(key => (
          {name:this.t(key), items:aisles.get(key), open:key !== "staples", icon:aisleIcons[key]})),
          ...(done.length ? [{name:this.t("done"), items:done, open:false, icon:aisleIcons.done}] : [])];
      } else {
        source = source.map(group => ({...group, items:[...group.items].sort((a, b) => a.done - b.done)}));
      }
      const repeats = new Map();
      const sections = source.map(group => {
        const section = document.createElement("details");
        const occurrence = repeats.get(group.name) || 0;
        repeats.set(group.name, occurrence + 1);
        const key = JSON.stringify([mode, group.name, occurrence]);
        section.dataset.key = key;
        section.open = previous.get(key) ?? group.open;
        const title = document.createElement("summary");
        title.append(this.icon(group.icon), this.node("span", "", group.name), this.node("span", "sum-count", " (" + group.items.length + ")"));
        section.append(title);
        const list = document.createElement("ul");
        section.append(list);
        const writable = this.account.write && this.account.list;
        for (const item of group.items) {
          const row = document.createElement("li");
          row.classList.toggle("done", item.done);
          const label = document.createElement("span");
          label.textContent = item.text;
          if (writable && item.uid) {
            // Ticking writes back to the manufacturer list through the integration's to-do entity.
            const box = document.createElement("input"), wrap = document.createElement("label");
            box.type = "checkbox"; box.checked = item.done;
            box.onchange = () => this.run(() => this.tick(item.uid, box.checked));
            row.classList.add("tickable");
            wrap.append(box, label);
            row.append(wrap);
          } else {
            const status = document.createElement("small");
            status.className = "sr";
            status.textContent = this.t(item.done ? "bought" : "needed") + " · ";
            row.append(status, label);
          }
          list.append(row);
        }
        if (writable && mode === "recipes" && group.id) {
          const remove = document.createElement("button");
          remove.type = "button"; remove.className = "ghost danger remove"; remove.textContent = this.t("removeRecipe");
          remove.onclick = () => this.confirmTwice(remove, "removeRecipe", () => this.listAction({action:"remove_recipe", recipe_item:group.id}));
          section.append(remove);
        }
        return section;
      });
      groups.replaceChildren(...sections);
      if (!sections.length) groups.append(this.emptyBox("cart-check", this.t("listEmpty")));
      if (focused) sections.find(s => s.dataset.key === focused)?.firstElementChild.focus({preventScroll:true});
    } catch {
      if (request === this.shoppingRequest && account === this.account?.id) {
        this.shoppingSnapshot = null;
        this.listVersion = undefined;
        this.el("groups").replaceChildren(this.emptyBox("cart-off", this.t("shopping_unavailable")));
      }
    } finally {
      if (request === this.shoppingRequest && this.isConnected && this.el("content").dataset.view === "shopping")
        this.shoppingTimer = setTimeout(() => this.updateShopping(), 120000);
    }
  }
  // Choose own recipes and favourites; their ingredients then appear on the list below.
  async loadPicker() {
    const account = this.account.id;
    if (this.pickAccount === account && this.pickRecipes) { this.renderPicker(); return; }
    this.el("pickItems").replaceChildren(this.node("div", "line"), this.node("div", "line short"));
    const found = new Map();
    for (let page = 1, more = true; more && page <= 5; page++) {
      const result = await this.ws("search", {account, page, query:""});
      for (const recipe of result.items) found.set(recipe.id, recipe);
      more = result.has_more;
    }
    const own = [...found.values()].sort((a, b) => String(a.title).localeCompare(String(b.title)));
    const favourites = await this.ws("list_recipes", {account, list_id:0, page:1}).catch(() => ({items:[]}));
    if (this.account?.id !== account) return;
    this.pickAccount = account;
    this.pickRecipes = [...own, ...favourites.items.filter(recipe => recipe.id && !found.has(recipe.id))];
    this.picked = new Set();
    this.renderPicker();
  }
  renderPicker() {
    if (!this.pickRecipes) return;
    const words = simplify(this.el("pickFilter").value).split(" ").filter(Boolean);
    const rows = this.pickRecipes.filter(recipe => words.every(word => simplify(recipe.title).includes(word))).map(recipe => {
      const row = this.node("label", "pickrow"), box = document.createElement("input"), listed = this.listed?.has(recipe.id);
      box.type = "checkbox"; box.checked = this.picked.has(recipe.id);
      box.onchange = () => { box.checked ? this.picked.add(recipe.id) : this.picked.delete(recipe.id); this.pickButton(); };
      row.append(box);
      if (recipe.image) {
        const image = document.createElement("img");
        image.src = recipe.image; image.alt = ""; image.loading = "lazy";
        row.append(image);
      }
      row.append(this.node("span", "name", recipe.title || ""));
      if (listed) row.append(this.node("small", "", this.t("onList")));
      return row;
    });
    this.el("pickItems").replaceChildren(...(rows.length ? rows : [this.node("p", "", this.t("pickNone"))]));
    this.pickButton();
  }
  pickButton() {
    const count = this.picked?.size || 0;
    this.el("pickAdd").disabled = !count || !this.pickTargets().length;
    this.el("pickAdd").textContent = this.t("pickAdd") + (count ? " (" + count + ")" : "");
  }
  pickTargets() {
    return [...(this.el("pickLocal").checked && this.el("pickList").value ? ["local"] : []),
            ...(this.el("pickLidl").checked ? ["lidl"] : [])];
  }
  async addPicked() {
    const account = this.account.id, ids = [...this.picked].slice(0, 30), targets = this.pickTargets();
    if (!ids.length || !targets.length) return;
    const list = this.el("pickList"), name = list.selectedOptions[0]?.textContent || "";
    const result = await this.ws("shopping_add", {account, recipe_ids:ids.map(Number), targets,
      ...(targets.includes("local") ? {target:list.value} : {})});
    if (this.account?.id !== account) return;
    const local = result.local, lidl = result.lidl;
    const failed = (local?.failed || 0) + (lidl?.failed || 0);
    const parts = [
      ...(local ? [name + ": " + (local.added + local.updated) + " " + this.t("localDone")] : []),
      ...(local?.from_steps ? [local.from_steps + " " + this.t("fromSteps")] : []),
      ...(lidl ? [lidl.error ? this.t("lidlRefused") : lidl.added + " " + this.t("lidlDone")] : []),
      ...(failed ? [failed + " " + this.t("pickFailed")] : [])];
    this.picked = new Set();
    this.renderPicker();
    this.message(parts.join(" · "), !failed && !lidl?.error && !local?.from_steps);
    this.el("group").value = "categories";
    this.shoppingSnapshot = null;
    await this.updateShopping();
  }
  async tick(uid, done) {
    try {
      await this.call({type:"call_service", domain:"todo", service:"update_item",
        service_data:{entity_id:this.account.list, item:uid, status:done ? "completed" : "needs_action"}});
    } finally { this.shoppingSnapshot = null; await this.updateShopping(); }
  }
  async listAction(data) {
    try { await this.ws(data.action, {account:this.account.id, ...data}); }
    finally { this.shoppingSnapshot = null; await this.updateShopping(); }
  }
  // Favourites (list 0) and the account's own recipe lists, as in the manufacturer's app.
  listTitle(list) { return list.id === 0 ? this.t("favorites") : list.name; }
  icon(name) { const icon = document.createElement("ha-icon"); icon.setAttribute("icon", "mdi:" + name); return icon; }
  node(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }
  recipeCount(count) { return count + " " + this.t(count === 1 ? "recipeOne" : "recipeMany"); }
  async refreshLists() {
    const account = this.account.id;
    const [lists, memberships] = await Promise.all([this.ws("lists", {account}),
      this.ws("list_memberships", {account}).catch(() => null)]);
    if (this.account?.id !== account) return false;
    this.lists = lists;
    if (memberships) this.memberships = new Map(Object.entries(memberships).map(([tid, ids]) => [String(tid), new Set(ids)]));
    if (!lists.some(list => list.id === this.listId)) this.listId = 0;
    if (this.filterList != null && !lists.some(list => list.id === this.filterList)) this.filterList = null;
    this.renderFilter();
    this.renderTiles();
    this.renderSaveChips();
    return true;
  }
  // "All" searches as before; a list shows only its recipes, narrowed by the search words.
  renderFilter() {
    const box = this.el("filter"), lists = this.lists || [];
    box.hidden = !lists.length;
    box.replaceChildren(...(lists.length ? [null, ...lists] : []).map(list => {
      const id = list ? list.id : null, chip = this.node("button", "chip");
      chip.type = "button"; chip.dataset.list = id ?? ""; chip.setAttribute("role", "radio");
      chip.setAttribute("aria-checked", String((this.filterList ?? null) === id));
      if (id === 0) chip.append(this.icon("heart"));
      chip.append(list ? this.listTitle(list) : this.t("all"));
      chip.onclick = () => this.run(async () => {
        this.filterList = id;
        this.renderFilter();
        await this.search(1);
      });
      return chip;
    }));
  }
  // Every recipe of one list, shaped like a search result (up to ten pages).
  async listResults(listId) {
    const account = this.account.id, items = [];
    for (let page = 1; page <= 10; page++) {
      const result = await this.ws("list_recipes", {account, list_id:listId, page});
      for (const recipe of result.items) items.push({...recipe,
        source:/^(private|draft)/.test(String(recipe.status || "")) ? "own" : "catalog",
        favorite:listId === 0 || !!recipe.lists?.includes(0)});
      if (!result.has_more) break;
    }
    const words = simplify(this.el("query").value).split(" ").filter(Boolean);
    const found = items.filter(recipe => words.every(word => simplify(recipe.title).includes(word)));
    return {items:found, total:found.length, has_more:false, pending:this.pending};
  }
  renderTiles() {
    const write = !!this.account?.write;
    const tiles = this.lists.map(list => {
      const tile = this.node("button", "tile"), art = this.node("span", "art");
      tile.type = "button"; tile.dataset.list = list.id;
      tile.setAttribute("aria-pressed", String(list.id === this.listId));
      const covers = list.covers || [];
      if (covers.length) {
        art.dataset.count = covers.length;
        for (const url of covers) {
          const img = document.createElement("img");
          img.loading = "lazy"; img.alt = ""; img.referrerPolicy = "no-referrer"; img.src = url;
          art.append(img);
        }
      } else art.append(this.icon(list.id === 0 ? "heart" : "bookmark-outline"));
      const label = this.node("span");
      label.append(this.node("strong", "", this.listTitle(list)), this.node("small", "", this.recipeCount(list.count)));
      tile.append(art, label);
      tile.onclick = () => {
        if (this.listId === list.id) return;
        this.listId = list.id;
        this.el("listForm").hidden = true;
        this.renderTiles();
        this.run(() => this.loadListRecipes(1));
      };
      return tile;
    });
    if (write) {
      const add = this.node("button", "tile add"), art = this.node("span", "art"), label = this.node("span");
      add.type = "button"; add.id = "newList";
      art.append(this.icon("plus"));
      label.append(this.node("strong", "", this.t("newList")));
      add.append(art, label);
      add.onclick = () => this.listForm("create");
      tiles.push(add);
    }
    this.el("listTiles").replaceChildren(...tiles);
    const current = this.lists.find(list => list.id === this.listId);
    this.el("listTitle").textContent = current ? this.listTitle(current) : "";
    this.el("listCount").textContent = current ? this.recipeCount(current.count) : "";
    this.el("renameList").hidden = this.el("deleteList").hidden = !write || !this.listId;
  }
  async loadLists() {
    if (await this.refreshLists()) await this.loadListRecipes(1);
  }
  async loadListRecipes(page) {
    const account = this.account.id, list_id = this.listId || 0, request = this.listRequest = Symbol();
    const box = this.el("listItems");
    if (box.dataset.list !== String(list_id) || page !== this.listPage) box.replaceChildren(...[1, 2, 3].map(() => this.skeleton()));
    const result = await this.ws("list_recipes", {account, list_id, page});
    if (this.listRequest !== request || this.account?.id !== account) return;
    this.listPage = page;
    box.dataset.list = list_id;
    for (const recipe of result.items) {
      if (recipe.translation_id != null && recipe.lists?.length) {
        const known = this.memberships.get(String(recipe.translation_id)) || new Set();
        for (const id of recipe.lists) known.add(id);
        if (list_id === 0) known.add(0);
        this.memberships.set(String(recipe.translation_id), known);
      }
    }
    box.replaceChildren(...result.items.map(recipe => this.listEntry(recipe, list_id)));
    if (!result.items.length) {
      box.append(this.emptyBox(list_id === 0 ? "heart-outline" : "bookmark-outline",
        this.t(list_id === 0 ? "favEmpty" : "listNoRecipes")));
    }
    this.el("listBack").hidden = page === 1;
    this.el("listMore").hidden = !result.has_more;
  }
  skeleton() {
    const card = this.node("div", "rcard skeleton"), body = this.node("div", "body");
    body.append(this.node("div", "line"), this.node("div", "line short"));
    card.append(this.node("div", "media"), body);
    return card;
  }
  emptyBox(iconName, text) {
    const box = this.node("div", "empty");
    box.append(this.icon(iconName), this.node("p", "", text));
    return box;
  }
  listEntry(recipe, listId) {
    const card = this.node("article", "rcard"), media = this.node("div", "media"), body = this.node("div", "body");
    if (recipe.image?.startsWith("https://")) {
      const img = document.createElement("img");
      img.loading = "lazy"; img.alt = ""; img.referrerPolicy = "no-referrer"; img.src = recipe.image;
      media.append(img);
    } else media.append(this.icon("chef-hat"));
    if (recipe.duration) {
      const badge = this.node("span", "badge");
      badge.append(this.icon("timer-outline"), recipe.duration + " min");
      media.append(badge);
    }
    body.append(this.node("h3", "", recipe.title || ""));
    const meta = [recipe.serving ? [recipe.serving, typeof recipe.unit === "string" ? recipe.unit : ""].join(" ").trim() : "",
      typeof recipe.complexity === "string" ? recipe.complexity : "", recipe.status?.startsWith("private") ? this.t("own") : ""].filter(Boolean);
    if (meta.length) body.append(this.node("p", "meta", meta.join(" · ")));
    const actions = this.node("div", "actions");
    if (recipe.id && this.account.devices.length) {
      const pick = this.node("button", "pick", this.t("cook"));
      pick.type = "button";
      pick.onclick = async () => { await this.run(() => this.pick(recipe)); this.choose(recipe); };
      actions.append(pick);
    }
    const url = this.recipeUrl(recipe);
    if (url) {
      const link = this.node("a", "button ghost icon-link");
      link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer";
      link.title = this.t("web");
      link.append(this.icon("open-in-new"), this.node("span", "txt", this.t("web")));
      actions.append(link);
    }
    const photo = this.photoButton(recipe, () => this.loadListRecipes(this.listPage));
    const publish = this.publishButton(recipe, () => this.loadListRecipes(this.listPage));
    const editing = this.editButton(recipe, () => this.loadListRecipes(this.listPage));
    // A draft cannot be cooked yet: its main button puts it on the Smart.
    if (publish) { actions.querySelector(".pick")?.remove(); actions.prepend(publish); }
    if (editing) actions.append(editing);
    if (photo) actions.append(photo);
    if (this.account.write && recipe.translation_id != null) {
      const remove = this.node("button", "ghost danger remove");
      remove.type = "button"; remove.title = this.t("remove");
      remove.append(this.icon("trash-can-outline"), this.node("span", "txt", this.t("remove")));
      remove.onclick = () => this.confirmTwice(remove, "remove",
        () => this.listWrite({action:"list_remove", list_id:listId, translation_id:recipe.translation_id}));
      actions.append(remove);
    }
    body.append(actions);
    if (this.account.write && this.lists.length) {
      const box = this.node("details"), summary = this.node("summary");
      summary.append(this.icon("bookmark-multiple-outline"), this.t("inLists"));
      box.append(summary, this.membershipChips(recipe, () => this.loadListRecipes(this.listPage)));
      body.append(box);
    }
    card.append(media, body);
    return card;
  }
  // One chip per list; a pressed chip means the recipe is in that list. Tapping adds or removes it.
  membershipChips(recipe, changed) {
    const wrap = this.node("div", "chips");
    const known = recipe.translation_id != null ? this.memberships.get(String(recipe.translation_id)) : null;
    const member = known || new Set(recipe.favorite ? [0] : []);
    for (const list of this.lists) {
      const on = member.has(list.id), chip = this.node("button", "chip");
      // Not aria-pressed: result rows use that, and the chips sit between them.
      chip.type = "button"; chip.dataset.list = list.id; chip.setAttribute("role", "checkbox");
      chip.setAttribute("aria-checked", String(on));
      chip.append(this.icon(list.id === 0 ? (on ? "heart" : "heart-outline") : (on ? "check" : "plus")), this.listTitle(list));
      chip.onclick = () => this.run(async () => {
        const add = chip.getAttribute("aria-checked") !== "true";
        const result = await this.ws(add ? "list_add" : "list_remove", {account:this.account.id, list_id:list.id,
          ...(recipe.translation_id != null ? {translation_id:recipe.translation_id} : {recipe_id:Number(recipe.id)})});
        if (result?.translation_id != null) recipe.translation_id = result.translation_id;
        const key = String(recipe.translation_id), set = this.memberships.get(key) || new Set(member);
        if (add) set.add(list.id); else set.delete(list.id);
        this.memberships.set(key, set);
        if (list.id === 0) recipe.favorite = add;
        this.message(this.t(add ? "addedToList" : "removedFromList") + " " + this.listTitle(list) + ": " + (recipe.title || ""), true);
        await this.refreshLists();
        if (changed) await changed();
      });
      wrap.append(chip);
    }
    return wrap;
  }
  // Own recipes only: the photo comes from the gallery (or camera), cropped like a new cover.
  photoButton(recipe, done) {
    const own = recipe.source === "own" || /^(private|draft)/.test(String(recipe.status || ""));
    if (!own || !this.account?.write || !/^\d+$/.test(String(recipe.id ?? ""))) return null;
    const label = this.node("label", "button ghost icon-link file-btn"), input = document.createElement("input");
    input.type = "file"; input.accept = "image/*"; input.setAttribute("aria-label", this.t("changePhoto"));
    label.title = this.t("changePhoto");
    label.append(this.icon("image-edit-outline"), this.node("span", "txt", this.t("changePhoto")), input);
    input.onchange = () => this.run(async () => {
      const file = input.files[0];
      input.value = "";
      if (!file) return;
      const cover = await prepareCover(file, 0.5);
      const result = await this.ws("cover", {account:this.account.id, recipe_id:Number(recipe.id),
        private_cover:{...cover, ai_generated:false}});
      if (result?.image) recipe.image = result.image;
      this.message(this.t("photoChanged") + ": " + (recipe.title || ""), true);
      await this.refreshLists();
      if (done) await done();
    });
    return label;
  }
  // Drafts do not appear on the Smart; this saves one as private, keeping its picture.
  publishButton(recipe, done) {
    if (recipe.status !== "draft" || !this.account?.write || !/^\d+$/.test(String(recipe.id ?? ""))) return null;
    const button = this.node("button", "pick", this.publishText());
    button.type = "button";
    button.onclick = () => this.run(async () => {
      const result = await this.ws("cover", {account:this.account.id, recipe_id:Number(recipe.id), private:true});
      if (result?.status) recipe.status = result.status;
      this.message(this.publishedText() + ": " + (recipe.title || ""), true);
      if (done) await done();
    });
    return button;
  }
  editButton(recipe, done) {
    const own = recipe.source === "own" || /^(private|draft)/.test(String(recipe.status || ""));
    if (!own || !this.account?.write || !/^\d+$/.test(String(recipe.id ?? ""))) return null;
    const button = this.node("button", "ghost icon-link edit");
    button.type = "button"; button.title = this.t("editOwn");
    button.append(this.icon("pencil-outline"), this.node("span", "txt", this.t("editOwn")));
    button.onclick = () => this.run(() => this.openEditor(recipe, done));
    return button;
  }
  deleteButton(recipe, done) {
    const own = recipe.source === "own" || /^(private|draft)/.test(String(recipe.status || ""));
    if (!own || !this.account?.write || !/^\d+$/.test(String(recipe.id ?? ""))) return null;
    const button = this.node("button", "ghost danger delete");
    button.type = "button"; button.title = this.t("deleteRecipe");
    button.append(this.icon("trash-can-outline"), this.node("span", "txt", this.t("deleteRecipe")));
    button.onclick = () => this.confirmTwice(button, "deleteRecipe", async () => {
      await this.ws("recipe_delete", {account:this.account.id, recipe_id:Number(recipe.id)});
      this.message(this.t("recipeDeleted") + ": " + (recipe.title || ""), true);
      await this.refreshLists();
      await done();
    });
    return button;
  }
  // The four steps of the manufacturer's website, then a preview. Without a recipe a new one starts.
  async openEditor(recipe = null, done) {
    let data, options, status = null;
    if (recipe) {
      data = await this.ws("recipe_get", {account:this.account.id, recipe_id:Number(recipe.id)});
      if (!data.editable) { this.message(this.t("edit_would_lose_data")); return; }
      ({options, status} = data);
    } else {
      const info = await this.ws("recipe_new", {account:this.account.id});
      options = info.options;
      data = {title:"", description:"", servings:2, serving_unit:info.serving_unit, preparation_min:"", ready_in_min:"",
        complexity_id:options.difficulties[1]?.id, category_ids:[], groups:[], steps:[]};
    }
    data.category_ids = [...(data.category_ids || [])];
    if (!data.groups.length) data.groups = [{name:"", ingredients:[{amount:"", unit:"", name:""}]}];
    if (!data.steps.length) data.steps = [{title:"", description:"", setting:null}];
    this.editing = {id:recipe ? Number(recipe.id) : null, data, options, status, done, image:recipe?.image, page:0,
      newCover:false, cover:null, dirty:false, scroll:this.scrollContainer().scrollTop};
    this.renderEditor();
    this.el("content").hidden = this.el("views").hidden = true;
    this.el("editor").hidden = false;
    this.scrollContainer().scrollTop = 0;
  }
  closeEditor() {
    if (!this.editing) return;
    const {scroll} = this.editing;
    this.editing = null;
    this.el("editor").hidden = true;
    this.el("editor").replaceChildren();
    this.el("content").hidden = this.el("views").hidden = !this.account;
    this.scrollContainer().scrollTop = scroll;
  }
  // One labelled input bound to a property; numbers stay numbers.
  field(label, target, key, {type = "text", rows = 0, max, hint, placeholder} = {}) {
    const wrap = this.node("label", "", label), input = document.createElement(rows ? "textarea" : "input");
    if (rows) input.rows = rows; else input.type = type;
    if (type === "number") { input.min = "0"; input.inputMode = "numeric"; }
    if (max) input.maxLength = max;
    if (placeholder) input.placeholder = placeholder;
    input.value = target[key] ?? "";
    input.dataset.key = key;
    input.oninput = () => { target[key] = type === "number" ? Number(input.value || 0) : input.value; this.editing.dirty = true; };
    wrap.append(input);
    if (hint) wrap.append(this.node("small", "", hint));
    return wrap;
  }
  smallButton(icon, label, action) {
    const button = this.node("button", "ghost mini");
    button.type = "button"; button.title = label; button.setAttribute("aria-label", label);
    button.append(this.icon(icon));
    button.onclick = action;
    return button;
  }
  addButton(label, action) {
    const button = this.node("button", "ghost add");
    button.type = "button";
    button.append(this.icon("plus"), label);
    button.onclick = () => { action(); this.editing.dirty = true; this.renderEditor(); };
    return button;
  }
  editorRow(...children) {
    const box = this.node("div", "two");
    box.append(...children);
    return box;
  }
  // What a recipe still lacks before the Smart accepts it, as [step, text].
  missingParts() {
    const {data} = this.editing, missing = [];
    if (!data.title.trim()) missing.push([0, this.t("needName")]);
    if (!(Number(data.preparation_min) >= 1 && Number(data.ready_in_min) >= 1)) missing.push([1, this.t("needTimes")]);
    if (!data.groups.some(group => group.ingredients.some(item => item.name.trim()))) missing.push([2, this.t("needIngredient")]);
    if (!data.steps.some(step => step.title.trim() || step.description.trim() || step.setting)) missing.push([3, this.t("needStep")]);
    return missing;
  }
  goStep(page) {
    this.editing.page = page;
    this.renderEditor();
    this.scrollContainer().scrollTop = 0;
  }
  renderEditor() {
    const form = this.el("editor"), {id, page, status} = this.editing;
    const head = this.node("div", "head"), close = this.smallButton("close", this.t("cancel"), () => {
      if (this.editing.dirty) this.confirmTwice(close, "cancel", async () => this.closeEditor());
      else this.closeEditor();
    });
    close.id = "editCancel";
    head.append(this.node("h2", "", this.t(id ? "editTitle" : "newRecipe")), close);
    const names = ["recipeDetails", "timeStep", "ingredients", "steps"], missing = this.missingParts().map(part => part[0]);
    const nav = this.node("div", "wnav");
    names.forEach((name, index) => {
      const button = this.node("button", "");
      button.type = "button"; button.dataset.step = index;
      if (index === page) button.setAttribute("aria-current", "step");
      const done = !missing.includes(index);
      button.classList.toggle("done", done);
      const mark = this.node("b", "", done && index !== page ? "✓" : String(index + 1));
      button.append(mark, this.node("span", "", this.t(name)));
      button.onclick = () => this.goStep(index);
      nav.append(button);
    });
    const parts = [() => this.detailsPage(), () => this.timePage(), () => this.ingredientsPage(), () => this.stepsPage(), () => this.previewPage()];
    const bar = this.node("div", "bar");
    const button = (buttonId, className, label, action) => {
      const item = this.node("button", className, label);
      item.type = "button"; item.id = buttonId; item.onclick = action;
      return item;
    };
    const back = button("editBack", "ghost", this.t("back"), () => this.goStep(page - 1));
    back.hidden = page === 0;
    bar.append(back, this.node("span", "grow"),
      button("editSave", page === 4 && status === "private-publish" ? "primary" : "ghost", this.t(id ? "saveList" : "saveDraft"), () => this.run(() => this.saveEditor())));
    if (page < 4) bar.append(button("editNext", "primary", this.t(page === 3 ? "preview" : "more"), () => this.goStep(page + 1)));
    else if (status !== "private-publish") bar.append(button("editPublish", "primary", this.publishText(), () => this.run(() => this.saveEditor(true))));
    form.onsubmit = event => event.preventDefault();
    form.replaceChildren(head, nav, ...parts[page](), bar);
  }
  detailsPage() {
    const {data, options, id} = this.editing;
    const photo = this.node("div", "box"), pick = this.node("label", "button ghost icon-link file-btn"), input = document.createElement("input");
    input.type = "file"; input.accept = "image/*"; input.id = "editPhoto"; input.setAttribute("aria-label", this.t("choosePhoto"));
    pick.append(this.icon("image-plus-outline"), this.node("span", "", this.t("choosePhoto")), input);
    input.onchange = () => this.run(async () => {
      const file = input.files[0];
      input.value = "";
      if (!file) return;
      this.editing.cover = await prepareCover(file, 0.5);
      this.editing.newCover = false; this.editing.dirty = true;
      this.renderEditor();
    });
    const shown = this.editing.cover ? "data:image/jpeg;base64," + this.editing.cover.thumbnail : this.editing.image;
    if (shown) { const image = this.node("img", "cover"); image.src = shown; image.alt = ""; photo.append(image); }
    photo.append(pick);
    if (!id) {
      const scanPick = this.node("label", "button ghost icon-link file-btn"), scanInput = document.createElement("input");
      scanInput.type = "file"; scanInput.accept = "image/*"; scanInput.id = "scanPhotoInput";
      scanInput.setAttribute("aria-label", this.t("scanPhoto"));
      scanPick.append(this.icon("camera-outline"), this.node("span", "", this.t("scanPhoto")), scanInput);
      scanInput.onchange = () => this.run(async () => {
        const file = scanInput.files[0];
        scanInput.value = "";
        if (!file) return;
        this.message(this.t("scanningPhoto"));
        const image = await readPhotoBase64(file);
        const res = await this.ws("recipe_from_photo", {account:this.account.id, image, language:this.ha.language});
        const scanned = res.recipe || {};
        this.editing.data = {
          ...this.editing.data,
          ...scanned,
          groups: scanned.groups?.length ? scanned.groups : this.editing.data.groups,
          steps: scanned.steps?.length ? scanned.steps : this.editing.data.steps,
        };
        this.editing.dirty = true;
        this.renderEditor();
        this.message(this.t("photoScanned"), true);
      });
      photo.append(scanPick, this.node("small", "", this.t("autoCover")));
    }
    else if (!this.editing.cover) {
      const wrap = this.node("label", "check"), check = document.createElement("input");
      check.type = "checkbox"; check.id = "newCover"; check.checked = this.editing.newCover;
      check.onchange = () => { this.editing.newCover = check.checked; this.editing.dirty = true; };
      wrap.append(check, this.t("newCover"));
      photo.append(wrap);
    }
    const level = this.node("label", "", this.t("difficulty")), select = document.createElement("select");
    select.dataset.key = "complexity_id";
    select.append(...options.difficulties.map(row => new Option(row.name, row.id)));
    if (!options.difficulties.some(row => row.id === data.complexity_id)) select.append(new Option("–", data.complexity_id));
    select.value = String(data.complexity_id);
    select.onchange = () => { data.complexity_id = Number(select.value); this.editing.dirty = true; };
    level.append(select);
    const chips = this.node("div", "chips");
    for (const row of options.categories) {
      const chip = this.node("button", "chip", row.name);
      chip.type = "button"; chip.setAttribute("role", "checkbox");
      chip.setAttribute("aria-checked", String(data.category_ids.includes(row.id)));
      chip.onclick = () => {
        const index = data.category_ids.indexOf(row.id);
        if (index < 0) data.category_ids.push(row.id); else data.category_ids.splice(index, 1);
        chip.setAttribute("aria-checked", String(index < 0));
        this.editing.dirty = true;
      };
      chips.append(chip);
    }
    const categories = this.node("details", "box"), summary = this.node("summary", "", this.t("category"));
    categories.open = !!data.category_ids.length;
    categories.append(summary, chips);
    return [this.field(this.t("recipeName"), data, "title", {max:80, placeholder:this.t("namePlaceholder")}),
      this.field(this.t("shortText"), data, "description", {rows:3, max:240}), photo,
      this.editorRow(this.field(this.t("portions"), data, "servings", {type:"number"}), this.field(this.t("unitName"), data, "serving_unit")),
      level, categories];
  }
  timePage() {
    const {data} = this.editing;
    return [this.field(this.t("prepMin"), data, "preparation_min", {type:"number", hint:this.t("prepHint")}),
      this.field(this.t("totalMin"), data, "ready_in_min", {type:"number", hint:this.t("totalHint")})];
  }
  ingredientsPage() {
    const {data, options} = this.editing, nodes = [];
    data.groups.forEach((group, groupIndex) => {
      const box = this.node("div", "box");
      if (data.groups.length > 1) {
        const head = this.node("div", "head");
        head.append(this.field(this.t("groupName"), group, "name"), this.smallButton("trash-can-outline", this.t("remove"), () => {
          data.groups.splice(groupIndex, 1); this.editing.dirty = true; this.renderEditor();
        }));
        box.append(head);
      }
      group.ingredients.forEach((item, index) => {
        const line = this.node("div", "ing");
        const amount = document.createElement("input"), unit = document.createElement("select"), name = document.createElement("input");
        amount.value = item.amount ?? ""; amount.inputMode = "decimal"; amount.placeholder = this.t("amount");
        unit.append(new Option("–", ""), ...options.units.map(value => new Option(value, value)));
        if (item.unit && !options.units.includes(item.unit)) unit.append(new Option(item.unit, item.unit));
        unit.value = item.unit || "";
        name.value = item.name ?? ""; name.placeholder = this.t("ingredient");
        for (const [input, key, label] of [[amount, "amount", "amount"], [unit, "unit", "unitName"], [name, "name", "ingredient"]]) {
          input.dataset.key = key; input.setAttribute("aria-label", this.t(label));
          input.oninput = () => { item[key] = input.value; this.editing.dirty = true; };
          line.append(input);
        }
        line.append(this.smallButton("close", this.t("remove"), () => { group.ingredients.splice(index, 1); this.editing.dirty = true; this.renderEditor(); }));
        box.append(line);
      });
      box.append(this.addButton(this.t("addIngredient"), () => group.ingredients.push({amount:"", unit:"", name:""})));
      nodes.push(box);
    });
    nodes.push(this.addButton(this.t("addGroup"), () => data.groups.push({name:"", ingredients:[{amount:"", unit:"", name:""}]})));
    return nodes;
  }
  stepsPage() {
    const {data} = this.editing, nodes = [];
    data.steps.forEach((step, index) => {
      const box = this.node("div", "box step"), head = this.node("div", "head");
      head.append(this.node("strong", "", this.t("step") + " " + (index + 1)));
      if (index) head.append(this.smallButton("arrow-up", this.t("moveUp"), () => {
        data.steps.splice(index - 1, 0, data.steps.splice(index, 1)[0]); this.editing.dirty = true; this.renderEditor();
      }));
      head.append(this.smallButton("trash-can-outline", this.t("remove"), () => { data.steps.splice(index, 1); this.editing.dirty = true; this.renderEditor(); }));
      box.append(head, this.field(this.t("stepTitle"), step, "title"), this.field(this.t("instruction"), step, "description", {rows:3}));
      if (step.setting) box.append(...this.settingFields(step));
      else {
        const modes = this.node("div", "modes");
        for (const mode of ["customized", "scale", "roasting"]) {
          const add = this.addButton(this.t("mode_" + mode), () => {
            step.setting = {mode, time_s:mode === "scale" ? 0 : 60, temperature:mode === "roasting" ? 130 : 0,
              speed:mode === "customized" ? 1 : 0, clockwise:true, weight:mode === "scale" ? 100 : 0};
          });
          add.dataset.mode = mode;
          modes.append(add);
        }
        box.append(this.node("small", "", this.t("addSetting")), modes);
      }
      nodes.push(box);
    });
    nodes.push(this.addButton(this.t("addStep"), () => data.steps.push({title:"", description:"", setting:null})));
    return nodes;
  }
  settingText(setting) {
    const name = words["mode_" + setting.mode] ? this.t("mode_" + setting.mode) : setting.mode;
    if (setting.mode === "scale") return name + " " + setting.weight + " g";
    const minutes = Math.floor(setting.time_s / 60), seconds = setting.time_s % 60;
    const parts = [name];
    if (minutes) parts.push(minutes + " " + this.t("minutes"));
    if (seconds) parts.push(seconds + " " + this.t("seconds"));
    if (setting.temperature) parts.push(setting.temperature + " °C");
    if (setting.mode !== "roasting") parts.push(this.t("speed") + " " + setting.speed);
    if (!setting.clockwise) parts.push(this.t("reverse"));
    return parts.join(" · ");
  }
  previewPage() {
    const {data, options} = this.editing, nodes = [];
    const shown = this.editing.cover ? "data:image/jpeg;base64," + this.editing.cover.thumbnail : this.editing.image;
    if (shown && !this.editing.newCover) { const image = this.node("img", "cover"); image.src = shown; image.alt = ""; nodes.push(image); }
    nodes.push(this.node("h3", "", data.title || "–"));
    if (data.description) nodes.push(this.node("p", "", data.description));
    const level = options.difficulties.find(row => row.id === data.complexity_id)?.name;
    const categories = options.categories.filter(row => data.category_ids.includes(row.id)).map(row => row.name);
    nodes.push(this.node("p", "muted", [data.servings + " " + data.serving_unit, this.t("prepMin") + ": " + (data.preparation_min || "–"),
      this.t("totalMin") + ": " + (data.ready_in_min || "–"), level, ...categories].filter(Boolean).join(" · ")));
    const ingredients = this.node("div", "box"), list = this.node("ul", "");
    for (const group of data.groups) for (const item of group.ingredients) {
      if (item.name.trim()) list.append(this.node("li", "", [item.amount, item.unit, item.name].filter(Boolean).join(" ")));
    }
    ingredients.append(this.node("strong", "", this.t("ingredients")), list);
    const steps = this.node("div", "box"), ordered = this.node("ol", "");
    for (const step of data.steps) {
      if (!(step.title.trim() || step.description.trim() || step.setting)) continue;
      const item = this.node("li", "", step.description || step.title);
      if (step.setting) item.append(this.node("small", "", this.settingText(step.setting)));
      ordered.append(item);
    }
    steps.append(this.node("strong", "", this.t("steps")), ordered);
    nodes.push(ingredients, steps);
    const missing = this.missingParts();
    if (missing.length) nodes.push(this.node("p", "missing", this.t("stillMissing") + " " + missing.map(part => part[1]).join(", ")));
    return nodes;
  }
  settingFields(step) {
    const setting = step.setting, nums = this.node("div", "nums");
    const name = words["mode_" + setting.mode] ? this.t("mode_" + setting.mode) : setting.mode;
    if (setting.mode === "scale") {
      nums.append(this.field(this.t("grams"), setting, "weight", {type:"number"}));
    } else {
      const time = {min:Math.floor(setting.time_s / 60), sec:setting.time_s % 60};
      const minutes = this.field(this.t("minutes"), time, "min", {type:"number"}), seconds = this.field(this.t("seconds"), time, "sec", {type:"number"});
      for (const wrap of [minutes, seconds]) wrap.addEventListener("input", () => { setting.time_s = time.min * 60 + time.sec; });
      nums.append(minutes, seconds, this.field("°C", setting, "temperature", {type:"number"}));
      if (setting.mode !== "roasting") nums.append(this.field(this.t("speed"), setting, "speed", {type:"number"}));
    }
    const head = this.node("div", "head");
    head.append(this.node("strong", "", name));
    if (setting.mode === "customized") {
      const wrap = this.node("label", "check"), input = document.createElement("input");
      input.type = "checkbox"; input.checked = !setting.clockwise;
      input.onchange = () => { setting.clockwise = !input.checked; this.editing.dirty = true; };
      wrap.append(input, this.t("reverse"));
      head.append(wrap);
    }
    head.append(this.smallButton("close", this.t("dropSetting"), () => { step.setting = null; this.editing.dirty = true; this.renderEditor(); }));
    return [head, nums];
  }
  async saveEditor(publish = false) {
    const {id, data, done, newCover, cover, status} = this.editing;
    const missing = this.missingParts().filter(part => publish || status === "private-publish" || part[0] === 0);
    if (missing.length) {
      this.goStep(missing[0][0]);
      this.message(this.t("stillMissing") + " " + missing.map(part => part[1]).join(", "));
      return;
    }
    const recipe = {title:data.title.trim(), description:data.description || "", servings:Math.max(1, Number(data.servings) || 1),
      serving_unit:data.serving_unit, preparation_min:Number(data.preparation_min) || 0, ready_in_min:Number(data.ready_in_min) || 0,
      category_ids:data.category_ids,
      groups:data.groups.map(group => ({name:group.name, ingredients:group.ingredients.filter(item => item.name.trim())
        .map(item => ({amount:String(item.amount ?? ""), unit:item.unit || "", name:item.name.trim()}))}))
        .filter((group, index) => index === 0 || group.ingredients.length),
      steps:data.steps.map(step => ({title:step.title.trim() || (step.description.trim() ? "" : step.setting ? this.t("mode_" + step.setting.mode) : ""),
        description:step.description.trim(), setting:step.setting}))
        .filter(step => step.title || step.description || step.setting)};
    if (data.complexity_id) recipe.complexity_id = data.complexity_id;
    const extra = {private:publish};
    if (cover) extra.private_cover = {...cover, ai_generated:false};
    if (id) {
      await this.ws("recipe_save", {account:this.account.id, recipe_id:id, recipe, new_cover:newCover, ...extra});
      this.closeEditor();
      if (done) await done();
      this.message((publish ? this.publishedText() : this.t("edited")) + ": " + recipe.title, true);
      return;
    }
    const result = await this.ws("recipe_create", {account:this.account.id, recipe, ...extra});
    this.closeEditor();
    // Show the new recipe; its pencil opens it again.
    this.el("query").value = recipe.title;
    this.filterList = null;
    this.renderFilter();
    await this.search(1, false);
    if (result.complete === false) this.message(this.t("createdIncomplete"));
    else this.message((publish ? this.publishedText() : this.t("saved")) + ": " + recipe.title, true);
  }
  renderSaveChips() {
    const recipe = this.selected, box = this.el("saveBox");
    const show = !!(recipe && this.account?.write && this.lists?.length && /^\d+$/.test(String(recipe.id ?? "")));
    box.hidden = !show;
    if (show) this.el("saveChips").replaceChildren(this.membershipChips(recipe));
  }
  async listWrite(data) {
    try { return await this.ws(data.action, {account:this.account.id, ...data}); }
    finally { await this.loadLists(); }
  }
  listForm(mode) {
    const form = this.el("listForm"), name = this.el("listName");
    form.dataset.mode = mode;
    name.value = mode === "rename" ? (this.lists.find(list => list.id === this.listId)?.name || "") : "";
    form.hidden = false;
    name.focus();
  }
  async saveList() {
    const name = this.el("listName").value.trim();
    if (!name) return;
    if (this.el("listForm").dataset.mode === "rename") {
      await this.listWrite({action:"list_rename", list_id:this.listId, name});
    } else {
      const created = await this.ws("list_create", {account:this.account.id, name});
      if (created?.id != null) this.listId = created.id;
      await this.loadLists();
    }
    this.el("listForm").hidden = true;
  }
  // Destructive list actions need a second tap within five seconds; no browser dialog.
  confirmTwice(button, label, action) {
    const restore = () => { delete button.dataset.armed; button.replaceChildren(...button.original); };
    if (button.dataset.armed === this.account?.id) {
      clearTimeout(button.disarm); restore();
      this.run(action);
      return;
    }
    if (!button.dataset.armed) button.original = [...button.childNodes];
    // Armed for this account only: an account switch disarms it.
    button.dataset.armed = this.account.id; button.textContent = this.t("confirmAgain");
    button.disarm = setTimeout(restore, 5000);
  }
  // To-do lists that can take a copy: create, update and descriptions (Local To-do can, our own list cannot).
  copyTargets() {
    const lists = Object.entries(this.ha.states).filter(([id, state]) => id.startsWith("todo.") &&
      ((state.attributes?.supported_features || 0) & 69) === 69).map(([id, state]) => ({...state, entity_id:id}));
    let remembered = "";
    try { remembered = localStorage.getItem("mc.copyTarget") || ""; } catch {}
    const select = this.el("copyTarget");
    select.replaceChildren(...lists.map(state => new Option(state.attributes.friendly_name || state.entity_id, state.entity_id)));
    if (lists.some(state => state.entity_id === remembered)) select.value = remembered;
    const pickList = this.el("pickList");
    pickList.replaceChildren(...lists.map(state => new Option(state.attributes.friendly_name || state.entity_id, state.entity_id)));
    pickList.value = select.value;
    let local = "1", lidl = "1";
    try { local = localStorage.getItem("mc.pickLocal") || "1"; lidl = localStorage.getItem("mc.pickLidl") || "1"; } catch {}
    this.el("pickLocal").checked = !!lists.length && local === "1";
    this.el("pickLidl").checked = lidl === "1";
    this.el("pickLocal").disabled = !lists.length;
    pickList.hidden = !lists.length;
    this.el("pickNoLocal").hidden = !!lists.length;
    this.el("pickOpen").hidden = !lists.length;
    this.el("pickOpen").href = "/todo?entity_id=" + encodeURIComponent(pickList.value);
    this.pickButton();
    this.el("copyBox").hidden = !lists.length;
    this.el("clearList").hidden = !(this.account.write && this.account.list);
    this.el("copyNone").hidden = !!lists.length;
  }
  async copyList() {
    const reply = await this.call({type:"call_service", domain:"monsieur_cuisine_cloud", service:"copy_shopping_list", return_response:true,
      service_data:{config_entry_id:this.account.id, target:this.el("copyTarget").value, include_staples:this.el("copyStaples").checked}});
    const r = reply.response;
    this.message([r.added + " " + this.t("added"), r.updated + " " + this.t("updated"), r.unchanged + " " + this.t("unchangedItems"),
      ...(r.problems.length ? [r.problems.length + " " + this.t("problems") + ": " + r.problems.map(p => p.text).join(", ")] : [])].join(" · "));
  }
  device() { return this.account?.devices.find(d => d.id === this.el("device").value); }
  async open() {
    const d = this.device(), r = this.selected;
    const state = this.ha.states[d.sensor];
    const attempt = this.attempt = {device:d.id, id:r.id, previous:state?.attributes.started, waiting:true};
    this.status();
    try {
      const reply = await this.call({type:"call_service",domain:"monsieur_cuisine_cloud",service:"open_recipe_on_smart",
        return_response:true,service_data:{config_entry_id:this.account.id,device_id:d.id,
          recipe_id:r.id,connect_if_needed:this.el("switch").checked}});
      attempt.started = reply.response.started;
      attempt.result = reply.response.status;
    } finally { attempt.waiting = false; }
  }
  status() {
    const d = this.device(), r = this.selected, state = d && this.ha.states[d.sensor];
    this.el("kitchen").view = {hass:this.ha, entity:d?.kitchen, diagnostic:d?.diagnostic};
    const s = state?.attributes || {}, a = this.attempt;
    const pending = ["awaiting_confirmation","delivery_unknown"].includes(state?.state);
    let msg = "";
    if (d && r) {
      const same = String(r.id) === String(s.recipe_id);
      const active = a && a.device === d.id && a.id === r.id;
      if (active && same && s.started && a.started === s.started) msg = this.t(words[state.state] ? state.state : "unknown");
      else if (active && a.waiting) msg = this.t(this.account.wake && this.el("switch").checked ? "connectingWake" : "connecting");
      else if (active && a.started && (!s.started || s.started === a.previous)) msg = this.t(a.result);
      else if (pending || (same && s.started)) msg = this.t(pending ? "current" : "stale") + ": " + s.title + " · " + this.t(words[state.state] ? state.state : "unknown");
    }
    this.el("status").textContent = d?.paired === false ? this.t("pair") : msg;
    this.el("open").disabled = !d || d.control === false || d.paired === false || !r || r.status === "draft" || !state || ["unknown","unavailable"].includes(state.state) || pending ||
      (a?.device === d.id && a.started && s.started === a.previous && a.result === "awaiting_confirmation");
  }
  async preview(recipe) {
    this.clearPreview();
    const result = await this.ws("preview", {account:this.account.id, ...(recipe ? {recipe} : {url:this.el("url").value})});
    this.el("json").value = JSON.stringify(result.recipe, null, 2) || "";
    const canSave = this.account.write && !this.pending;
    this.el("photoTools").hidden = !canSave;
    this.el("privateSave").disabled = !canSave;
    this.previewToken = result.token;
    this.el("preview").textContent = result.preview;
    this.el("save").hidden = !canSave;
  }
  async searchPantry() {
    if (!this.account) return;
    const have = this.el("pantryInput").value.trim();
    if (!have) { await this.resetPantry(); return; }
    this.pantryActive = true;
    this.el("pantryReset").hidden = false;
    const actions = this.el("actions"), items = this.el("items");
    actions.hidden = true; this.el("content").append(actions);
    this.selected = null;
    items.replaceChildren(...[1, 2, 3].map(() => this.skeleton()));
    const res = await this.ws("pantry_match", {account:this.account.id, have, max_missing:10});
    const matches = res.matches || [];
    this.el("back").disabled = true; this.el("more").disabled = true;
    this.el("count").textContent = this.t("found") + ": " + matches.length;
    items.replaceChildren();
    if (!matches.length) { items.append(this.emptyBox("fridge-outline", this.t("pantryEmpty"))); return; }
    for (const recipe of matches) {
      const button = document.createElement("button");
      button.type = "button"; button.dataset.id = recipe.id;
      const media = this.node("span", "media");
      if (recipe.image?.startsWith("https://")) {
        const img = document.createElement("img");
        img.loading = "lazy"; img.alt = ""; img.referrerPolicy = "no-referrer"; img.src = recipe.image;
        media.append(img);
      } else { media.append(this.icon("chef-hat")); }
      button.append(media);
      const details = this.node("span", "card-body"), title = document.createElement("strong"), meta = document.createElement("small");
      title.textContent = recipe.title;
      const missNames = (recipe.missing || []).map(m => m.name).filter(Boolean);
      const summary = `${recipe.matched_count}/${recipe.total_count} · ` + (missNames.length
        ? `${this.t("pantryMissing")}: ${missNames.slice(0, 3).join(", ")}${missNames.length > 3 ? "…" : ""}`
        : this.t("pantryAllHere"));
      meta.textContent = summary;
      details.append(title, meta);
      button.append(details);
      button.setAttribute("aria-pressed", "false");
      button.onclick = () => {
        items.querySelector('[aria-pressed=true]')?.setAttribute("aria-pressed", "false");
        button.setAttribute("aria-pressed", "true");
        this.selected = recipe;
        const url = this.recipeUrl(recipe), link = this.el("web");
        link.hidden = !url;
        if (link.hidden) link.removeAttribute("href"); else link.href = url;
        button.after(actions); actions.hidden = false;
        this.renderSaveChips();
        this.renderRemixChips(recipe);
        this.resetNoteBox();
        this.el("pantryAddMissing").hidden = !(recipe.missing?.length && this.account?.shopping_list);
        this.showIngredients(recipe);
        const photo = this.el("photoBox");
        const editing = this.editButton(recipe, () => this.searchPantry());
        photo.replaceChildren(...[editing].filter(Boolean));
        photo.hidden = !editing;
        this.status();
      };
      items.append(button);
    }
  }
  async resetPantry() {
    this.pantryActive = false;
    this.el("pantryInput").value = "";
    this.el("pantryReset").hidden = true;
    await this.search(1);
  }
  async addMissingIngredients() {
    const r = this.selected;
    if (!r?.missing?.length || !this.account?.shopping_list) return;
    await this.ws("pantry_add_missing", {
      account:this.account.id, recipe_id:Number(r.id), recipe_title:r.title || "",
      missing:r.missing.map(m => ({name:m.name, amount:m.amount || "", unit:m.unit || ""})),
      target:this.account.shopping_list,
    });
    this.message(this.t("pantryMissingAdded") + " (" + r.missing.length + ")", true);
  }
  renderRemixChips(recipe) {
    const box = this.el("remixBox"), chips = this.el("remixChips");
    box.open = false;
    const have = this.el("pantryInput")?.value.trim() || "";
    const presets = [
      ["veg", "remixVeg"], ["quick", "remixQuick"],
      ...(have ? [["fridge", "remixFridge"]] : []),
      ["custom", "remixCustom"],
    ];
    chips.replaceChildren(...presets.map(([mode, key]) => {
      const btn = this.node("button", "chip", this.t(key));
      btn.type = "button"; btn.dataset.remix = mode;
      btn.onclick = () => this.startRemix(recipe, mode);
      return btn;
    }));
  }
  async startRemix(recipe, mode) {
    const de = this.ha.language?.startsWith("de");
    const have = this.el("pantryInput")?.value.trim() || "";
    const ref = `"${recipe.title}" (ID ${recipe.id})`;
    const prompts = {
      veg: de ? `Bitte passe das Rezept ${ref} vegetarisch an und schlage mir die angepassten Zutaten und Schritte vor.`
              : `Please adapt the recipe ${ref} to be vegetarian and suggest the updated ingredients and steps.`,
      quick: de ? `Bitte mache eine schnellere Version von ${ref} (unter 25 Minuten) für den Monsieur Cuisine.`
                : `Please create a faster version of ${ref} (under 25 minutes) for the Monsieur Cuisine.`,
      fridge: de ? `Bitte passe ${ref} so an, dass es meine vorhandenen Zutaten (${have}) nutzt und fehlende Zutaten ersetzt.`
                 : `Please adapt ${ref} to use the ingredients I have on hand (${have}) and replace missing ones.`,
      custom: de ? `Bitte passe das Rezept ${ref} wie folgt an: ` : `Please adapt the recipe ${ref} as follows: `,
    };
    this.go("chat");
    await this.openChat(null);
    const box = this.el("chatText");
    box.value = prompts[mode] || prompts.custom;
    box.style.height = "auto"; box.style.height = box.scrollHeight + "px";
    if (mode === "custom") { box.focus(); return; }
    if (!this.el("chatSend").disabled) await this.sendChat();
  }
  resetNoteBox() {
    this.el("noteBox").open = false;
    this.el("noteText").value = "";
    this.noteRating = 0;
    this.renderStars();
  }
  renderStars() {
    const wrap = this.el("noteStars");
    wrap.replaceChildren(...[1, 2, 3, 4, 5].map(n => {
      const b = document.createElement("button");
      // Not aria-pressed: result rows use that, and #actions sits between them.
      b.type = "button"; b.textContent = "★"; b.dataset.star = String(n);
      b.setAttribute("role", "radio");
      b.setAttribute("aria-checked", String(n <= (this.noteRating || 0)));
      b.setAttribute("aria-label", `${n} / 5`);
      b.onclick = () => { this.noteRating = this.noteRating === n ? 0 : n; this.renderStars(); };
      return b;
    }));
  }
  async loadRecipeNote(recipe) {
    if (!this.account || !recipe?.id) return;
    try {
      const data = await this.ws("recipe_note_get", {account:this.account.id, recipe_id:Number(recipe.id)});
      if (this.selected?.id !== recipe.id) return;
      this.el("noteText").value = data?.note || "";
      this.noteRating = Number(data?.rating || 0);
      this.renderStars();
    } catch {}
  }
  async saveRecipeNote() {
    if (!this.account || !this.selected?.id) return;
    await this.ws("recipe_note_set", {
      account:this.account.id, recipe_id:Number(this.selected.id),
      note:this.el("noteText").value, rating:this.noteRating || 0,
    });
    this.message(this.t("notesSaved"), true);
  }
  async save(privately = false) {
    const extra = privately
      ? (this.cover ? {private:true, private_cover:{...this.cover, ai_generated:this.el("ai").checked}} : {private:true})
      : {};
    const generation = this.generation;
    const token = this.previewToken;
    this.clearPreview();
    try {
      const result = await this.ws("save", {account:this.account.id, token,...extra});
      if (privately) this.message(this.t("privateDone"));
      else this.message(this.t("saved") + ". " + this.t("editor"));
    } finally { if (generation === this.generation) await this.search(1); }
  }
}
function readPhotoBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("cover_image_invalid"));
    reader.readAsDataURL(file);
  });
}
if (!customElements.get("mc-recipe-panel")) customElements.define("mc-recipe-panel", McRecipePanel);
