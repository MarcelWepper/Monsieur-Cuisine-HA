// The "Kochen" page: live step, settings, timer and all ingredients. The integration puts it in the
// sidebar only while a Smart is cooking.
import "./kitchen.js";

const words = {
  title: ["Cooking", "Kochen"],
  idle: ["Nothing is cooking right now.", "Gerade wird nichts gekocht."],
  back: ["Open recipes", "Rezepte öffnen"],
};

class McCookingPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: "open"});
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;min-height:100%;background:var(--primary-background-color,Canvas);color:var(--primary-text-color,CanvasText)}
        header{display:flex;align-items:center;gap:8px;padding:8px 12px;min-height:56px;background:var(--app-header-background-color,var(--card-background-color,Canvas))}
        h1{font-size:1.2rem;margin:0}
        main{max-width:56rem;margin:0 auto;padding:8px 14px 40px;font-size:1.12rem;
          padding-bottom:calc(40px + var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px)))}
        #idle{text-align:center;margin:32px 0}
        #idle a{display:inline-flex;align-items:center;min-height:44px;color:var(--primary-color,Highlight)}
        [hidden]{display:none!important}
      </style>
      <header><ha-menu-button id="menu"></ha-menu-button><h1 id="title"></h1></header>
      <main><mc-kitchen-view id="kitchen"></mc-kitchen-view>
        <div id="idle" hidden><p id="idleText"></p><a href="/mc-recipes" id="back"></a></div></main>`;
  }
  set hass(value) {
    this.ha = value;
    const de = (value.language || "en").startsWith("de");
    const t = key => words[key][de ? 1 : 0];
    const root = this.shadowRoot;
    root.getElementById("title").textContent = t("title");
    root.getElementById("idleText").textContent = t("idle");
    root.getElementById("back").textContent = t("back");
    root.getElementById("menu").hass = value;
    if (this.narrowed !== undefined) root.getElementById("menu").narrow = this.narrowed;
    if (!this.devices) this.devices = this.load();
    this.update();
  }
  set narrow(value) {
    this.narrowed = value;
    this.shadowRoot.getElementById("menu").narrow = value;
  }
  async load() {
    try {
      const accounts = await this.ha.callWS({type: "monsieur_cuisine_cloud/recipes", action: "accounts"});
      this.list = accounts.flatMap(account => account.devices || []);
    } catch { this.list = []; }
    this.update();
    return this.list;
  }
  update() {
    if (!this.ha || !this.list) return;
    const states = this.ha.states;
    // The device that is cooking; otherwise the first one with a state.
    const cooking = this.list.find(d => d.kitchen && !["unavailable", "unknown", undefined].includes(states[d.kitchen]?.state));
    const device = cooking || this.list[0];
    const kitchen = this.shadowRoot.getElementById("kitchen");
    kitchen.view = {hass: this.ha, entity: device?.kitchen, diagnostic: device?.diagnostic};
    this.shadowRoot.getElementById("idle").hidden = !!cooking;
  }
}
customElements.define("mc-cooking-panel", McCookingPanel);
