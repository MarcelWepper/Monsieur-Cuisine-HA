const states = {
  prepare: ["Preparing", "Vorbereiten"], start: ["Started", "Gestartet"],
  running: ["Running", "Läuft"], pause: ["Paused", "Pausiert"],
  weighing: ["Weighing", "Wiegen"], preheating: ["Preheating", "Vorheizen"],
  step_done: ["Step finished", "Schritt fertig"], step_stop: ["Step stopped", "Schritt gestoppt"],
  stop: ["Stopped", "Gestoppt"], recipe_stop: ["Recipe stopped", "Rezept gestoppt"],
  finished: ["Cooking finished", "Kochvorgang beendet"],
};

const stateIcons = {
  prepare: "mdi:knife", start: "mdi:play-circle-outline",
  running: "mdi:pot-steam", pause: "mdi:pause-circle-outline",
  weighing: "mdi:scale", preheating: "mdi:thermometer-chevron-up",
  step_done: "mdi:check-circle-outline", step_stop: "mdi:stop-circle-outline",
  stop: "mdi:stop-circle-outline", recipe_stop: "mdi:stop-circle-outline",
  finished: "mdi:silverware-fork-knife",
};

function formatDuration(seconds) {
  const value = Math.floor(seconds);
  return Math.floor(value / 60) + ":" + String(value % 60).padStart(2, "0");
}

class McKitchenView extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: "open"});
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;overflow-wrap:anywhere}
        section{position:relative;overflow:hidden;border-radius:18px;margin:12px 0;padding:16px 18px;
          background:linear-gradient(135deg,color-mix(in srgb,var(--primary-color,Highlight) 14%,var(--card-background-color,Canvas)),var(--card-background-color,Canvas) 68%);
          border:1px solid color-mix(in srgb,var(--primary-color,Highlight) 32%,transparent);
          box-shadow:0 2px 6px rgb(0 0 0/.06),0 8px 22px rgb(0 0 0/.07)}
        .top{display:flex;align-items:center;flex-wrap:wrap;gap:8px 10px;margin:0 0 8px}
        .badge-icon{display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:12px;flex:none;
          color:var(--primary-color,Highlight);--mdc-icon-size:22px;
          background:color-mix(in srgb,var(--primary-color,Highlight) 16%,var(--card-background-color,Canvas))}
        .dot{width:8px;height:8px;border-radius:50%;flex:none;background:var(--primary-color,Highlight);
          box-shadow:0 0 0 4px color-mix(in srgb,var(--primary-color,Highlight) 24%,transparent);animation:mc-pulse 2s ease-in-out infinite}
        h2{font-size:.82rem;font-weight:600;letter-spacing:.04em;text-transform:uppercase;margin:0;
          color:var(--secondary-text-color,color-mix(in srgb,var(--primary-text-color,CanvasText) 68%,transparent))}
        strong{display:inline-flex;align-items:center;gap:6px;margin:0;padding:3px 10px;border-radius:999px;font-size:.9rem;font-weight:600;
          background:color-mix(in srgb,var(--primary-color,Highlight) 20%,var(--card-background-color,Canvas));
          color:var(--primary-text-color,CanvasText)}
        p{display:block;margin:6px 0}
        #recipe{font-size:1.15rem;font-weight:700;margin:4px 0 6px;line-height:1.3}
        #step{display:inline-block;margin:2px 8px 6px 0;padding:3px 10px;border-radius:999px;font-size:.88rem;font-weight:600;
          background:color-mix(in srgb,var(--primary-text-color,CanvasText) 8%,var(--card-background-color,Canvas))}
        #instruction{margin:6px 0;line-height:1.45;color:color-mix(in srgb,var(--primary-text-color,CanvasText) 90%,transparent)}
        #timer{display:inline-flex;align-items:center;margin:8px 0 4px;padding:6px 14px;border-radius:12px;font-size:1.05rem;font-weight:700;
          font-variant-numeric:tabular-nums;
          background:color-mix(in srgb,var(--primary-color,Highlight) 18%,var(--card-background-color,Canvas));
          border:1px solid color-mix(in srgb,var(--primary-color,Highlight) 34%,transparent)}
        small{display:block;margin-top:8px;color:var(--secondary-text-color,color-mix(in srgb,var(--primary-text-color,CanvasText) 65%,transparent));font-size:14px}
        nav{display:flex;flex-wrap:wrap;gap:4px 20px}
        a{display:inline-flex;align-items:center;min-height:44px;color:var(--primary-text-color)}
        [hidden]{display:none!important}
        section.idle{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;padding:12px 16px;
          background:var(--card-background-color,Canvas);
          border-color:color-mix(in srgb,var(--primary-text-color,CanvasText) 12%,transparent);
          box-shadow:0 1px 3px rgb(0 0 0/.05)}
        section.idle .top{margin:0;flex:1 1 auto}
        section.idle .badge-icon{width:30px;height:30px;border-radius:10px;--mdc-icon-size:18px;
          color:var(--secondary-text-color,color-mix(in srgb,var(--primary-text-color,CanvasText) 65%,transparent));
          background:color-mix(in srgb,var(--primary-text-color,CanvasText) 7%,var(--card-background-color,Canvas))}
        section.idle .dot{display:none}
        section.idle h2,section.idle strong{margin:0;font-size:16px;text-transform:none;letter-spacing:0}
        section.idle h2{font-weight:600;color:var(--primary-text-color,CanvasText)}
        section.idle strong{padding:0;background:none;font-weight:400;
          color:var(--secondary-text-color,color-mix(in srgb,var(--primary-text-color,CanvasText) 70%,transparent))}
        section.idle small{margin:0;font-size:13px}
        @keyframes mc-pulse{50%{opacity:.45;transform:scale(.85)}}
        @media(prefers-reduced-motion:reduce){.dot{animation:none}}
      </style>
      <section hidden>
        <div class="top"><span class="badge-icon"><ha-icon id="icon" icon="mdi:pot-steam-outline"></ha-icon></span><span class="dot"></span><h2></h2><strong></strong></div>
        <p id="recipe"></p><p id="step"></p><p id="instruction"></p><p id="timer"></p><small id="last"></small>
      </section>
`;
  }

  set view({hass, entity, diagnostic}) {
    const state = hass.states[entity];
    const lastDeviceUpdate = state?.attributes?.last_usable_at || hass.states[diagnostic]?.attributes?.last_usable_at;
    const language = hass.language || "en";
    const timeZone = hass.config?.time_zone;
    if (this.previous && this.previous.state === state && this.previous.entity === entity &&
        this.previous.language === language && this.previous.timeZone === timeZone &&
        this.previous.lastDeviceUpdate === lastDeviceUpdate) return;
    this.previous = {state, entity, language, timeZone, lastDeviceUpdate};
    const de = language.startsWith("de");
    const root = this.shadowRoot;
    const section = root.querySelector("section");
    section.hidden = !entity;
    if (!entity) return;

    root.querySelector("h2").textContent = de ? "Küchenstatus" : "Kitchen status";
    const available = state && state.state !== "unavailable";
    const attrs = available ? state.attributes || {} : {};
    const stateKey = available ? state.state : null;
    root.querySelector("strong").textContent = states[stateKey]?.[de ? 1 : 0] ||
      (de ? "Kein aktueller Kochstatus" : "No current cooking status");
    root.getElementById("icon").setAttribute("icon", stateIcons[stateKey] || "mdi:pot-steam-outline");
    const show = (id, value) => {
      const element = root.getElementById(id);
      element.hidden = !value;
      element.textContent = value || "";
    };
    show("recipe", attrs.recipe);
    const total = attrs.steps != null ? (de ? " von " : " of ") + attrs.steps : "";
    show("step", attrs.step != null ? (de ? "Schritt " : "Step ") + attrs.step + total : "");
    show("instruction", attrs.instruction);
    let timer = "";
    if (Number.isFinite(attrs.remaining_seconds) && attrs.remaining_seconds >= 0) {
      timer = (de ? "Restzeit " : "Remaining ") + formatDuration(attrs.remaining_seconds);
    } else if (Number.isFinite(attrs.elapsed_seconds) && attrs.elapsed_seconds >= 0) {
      timer = (de ? "Verstrichen " : "Elapsed ") + formatDuration(attrs.elapsed_seconds);
    }
    show("timer", timer);
    const timestamp = Date.parse(lastDeviceUpdate);
    const last = Number.isFinite(timestamp) ? new Intl.DateTimeFormat(language, {
      dateStyle:"short", timeStyle:"medium", timeZone,
    }).format(timestamp) : "";
    show("last", last && (de ? "Letzte Gerätemeldung " : "Last device update ") + last);
    // Without a cooking state the status stays one compact line above the recipes.
    const idle = !states[stateKey] && !attrs.recipe && !timer;
    section.classList.toggle("idle", idle);
    // Nothing is cooking: keep the screen for the recipes.
    this.hidden = idle;
  }
}

if (!customElements.get("mc-kitchen-view")) customElements.define("mc-kitchen-view", McKitchenView);
