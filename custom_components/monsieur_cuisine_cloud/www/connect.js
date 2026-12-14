// Page /mc-connect/<token>: confirm once, then Home Assistant talks to that IHateCooking household.
const copy = {
  en: {
    title: "Connect IHateCooking",
    warn: "Only confirm if you just tapped “Connect” in your own IHateCooking app. The connected household can read recipes, meal plan and shopping list and chat with your assistant. An existing connection is replaced.",
    paste: "Connector token from the app",
    connect: "Connect",
    working: "Connecting…",
    done: "Connected. You can go back to IHateCooking.",
    invalid_token: "That is not a connector token.",
    rejected: "The cloud rejected the token. Create a new one in the app.",
    unreachable: "The IHateCooking cloud cannot be reached right now.",
    no_account: "Set up Monsieur Cuisine in Home Assistant first.",
    failed: "That did not work.",
  },
  de: {
    title: "IHateCooking verbinden",
    warn: "Nur bestätigen, wenn du gerade selbst in deiner IHateCooking-App auf „Verbinden“ getippt hast. Der verbundene Haushalt kann Rezepte, Wochenplan und Einkaufsliste lesen und mit deinem Assistenten chatten. Eine bisherige Verbindung wird ersetzt.",
    paste: "Verbindungs-Token aus der App",
    connect: "Verbinden",
    working: "Verbinde…",
    done: "Verbunden. Du kannst zurück zu IHateCooking.",
    invalid_token: "Das ist kein Verbindungs-Token.",
    rejected: "Die Cloud lehnt das Token ab. Erzeuge in der App ein neues.",
    unreachable: "Die IHateCooking-Cloud ist gerade nicht erreichbar.",
    no_account: "Richte zuerst Monsieur Cuisine in Home Assistant ein.",
    failed: "Das hat nicht geklappt.",
  },
};

class McConnectPanel extends HTMLElement {
  set hass(hass) {
    this._hass = hass;
    if (!this.shadowRoot) this._render();
  }

  set route(route) {
    const token = decodeURIComponent((route?.path || "").replace(/^\//, ""));
    if (!token) return;
    this._token = token;
    // Keep the token out of the address bar and the history.
    history.replaceState(history.state, "", "/mc-connect");
    const field = this.shadowRoot?.querySelector("input");
    if (field) {
      field.value = token;
      this._status("");
    }
  }

  _text() {
    return copy[(this._hass?.language || "en").startsWith("de") ? "de" : "en"];
  }

  _render() {
    const text = this._text();
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host { display: block; padding: calc(24px + env(safe-area-inset-top)) 16px; color: var(--primary-text-color); }
        div { max-width: 420px; margin: auto; display: grid; gap: 16px; }
        h1 { font-size: 22px; margin: 0; }
        p { margin: 0; line-height: 1.45; }
        input, button { font: inherit; padding: 12px; border-radius: 12px; }
        input { border: 1px solid var(--divider-color); background: var(--card-background-color); color: inherit; }
        button { border: 0; background: var(--primary-color); color: var(--text-primary-color); font-weight: 700; }
        button:disabled { opacity: .5; }
      </style>
      <div>
        <h1></h1><p class="warn"></p>
        <input type="password" autocomplete="off">
        <button></button>
        <p class="status" role="status"></p>
      </div>`;
    root.querySelector("h1").textContent = text.title;
    root.querySelector(".warn").textContent = text.warn;
    const field = root.querySelector("input");
    field.placeholder = text.paste;
    field.setAttribute("aria-label", text.paste);
    field.value = this._token || "";
    const button = root.querySelector("button");
    button.textContent = text.connect;
    button.addEventListener("click", () => this._connect());
  }

  _status(message) {
    const status = this.shadowRoot?.querySelector(".status");
    if (status) status.textContent = message;
  }

  async _connect() {
    const text = this._text();
    const button = this.shadowRoot.querySelector("button");
    const token = this.shadowRoot.querySelector("input").value.trim();
    if (!token) return this._status(text.invalid_token);
    button.disabled = true;
    this._status(text.working);
    try {
      await this._hass.callWS({ type: "monsieur_cuisine_cloud/connect", token });
      this.shadowRoot.querySelector("input").value = "";
      this._token = "";
      this._status(text.done);
    } catch (error) {
      button.disabled = false;
      this._status(text[error?.code] || text.failed);
    }
  }
}

customElements.define("mc-connect-panel", McConnectPanel);
