import "./jsQR-1.4.0.js";

const copy = {
  en: {
    title: "Pair your Monsieur Cuisine Smart",
    help: "On the Smart, open Settings → Connections. Centre the whole QR code in the photo, including its white border, and tap Use Photo.",
    live: "Scan live", stop: "Stop camera", denied: "Camera unavailable. Take a photo instead.", camera: "Scan a photo", working: "Reading the photo…", region: "Searching photo region", pairing: "QR code read. Waiting for the Smart to confirm pairing…", waiting: "Still waiting for the pairing response. Keep this page open.",
    success: "Your Smart is paired with Home Assistant.",
    bad: "No QR code was found in the photo. Move closer and keep the whole white border in view.",
    format: "The QR code was read, but Home Assistant could not recognise its pairing format.",
    textFormat: "Text format", fields: "Expected fields present",
    paste: "Enter QR text", textLabel: "Current QR code text", pair: "Pair with this code",
    rejected: "The Smart did not accept this code. Check the account and take a photo of a fresh code.",
    uncertain: "Home Assistant could not confirm pairing. Check the device before trying again.",
    unavailable: "Open Monsieur Cuisine in Settings → Devices & services and select Configure.",
    back: "Back to the integration",
  },
  de: {
    title: "Monsieur Cuisine Smart koppeln",
    help: "Öffne am Smart Einstellungen → Verbindungen. Fotografiere den ganzen QR-Code mittig mit seinem weißen Rand und tippe auf Foto verwenden.",
    live: "Live scannen", stop: "Kamera schließen", denied: "Kamera nicht verfügbar. Verwende die Fotofunktion.", camera: "Foto scannen", working: "Foto wird gelesen…", region: "Bildbereich wird durchsucht", pairing: "QR-Code gelesen. Warte auf die Bestätigung der Kopplung…", waiting: "Die Kopplungsantwort steht noch aus. Lass diese Seite offen.",
    success: "Dein Smart ist mit Home Assistant gekoppelt.",
    bad: "Im Foto wurde kein QR-Code erkannt. Gehe näher heran und lass den ganzen weißen Rand im Bild.",
    format: "Der QR-Code wurde gelesen. Home Assistant konnte sein Kopplungsformat nicht erkennen.",
    textFormat: "Textformat", fields: "Erkannte Kopplungsfelder",
    paste: "QR-Text eingeben", textLabel: "Text des aktuellen QR-Codes", pair: "Mit diesem Code koppeln",
    rejected: "Der Smart hat den Code abgelehnt. Prüfe das Konto und fotografiere einen frischen Code.",
    uncertain: "Home Assistant konnte die Kopplung nicht bestätigen. Prüfe das Gerät vor einem neuen Versuch.",
    unavailable: "Öffne Monsieur Cuisine unter Einstellungen → Geräte & Dienste und wähle Konfigurieren.",
    back: "Zur Integration",
  },
};

function formatHint(value, text) {
  try {
    const data = JSON.parse(value);
    const count = ["deviceID", "aesKey", "iv", "cipherText"].filter(
      (key) => data && typeof data[key] === "string" && data[key].length
    ).length;
    return text.fields + " " + count + "/4.";
  } catch {
    return text.textFormat + ".";
  }
}

async function readCode(file, progress) {
  const url = URL.createObjectURL(file);
  const canvas = document.createElement("canvas");
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    if (typeof globalThis.BarcodeDetector === "function") {
      try {
        const detector = new globalThis.BarcodeDetector({ formats: ["qr_code"] });
        const [code] = await detector.detect(image);
        if (code?.rawValue) return code.rawValue;
      } catch {
        // Some browsers expose the detector without supporting QR.
      }
    }
    const width = image.naturalWidth, height = image.naturalHeight;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    const drawRegion = (x, y, w, h, limit) => {
      const ratio = Math.min(1, limit / Math.max(w, h));
      canvas.width = Math.max(1, Math.round(w * ratio));
      canvas.height = Math.max(1, Math.round(h * ratio));
      context.imageSmoothingEnabled = true;
      context.imageSmoothingQuality = "high";
      context.drawImage(image, x, y, w, h, 0, 0, canvas.width, canvas.height);
      return context.getImageData(0, 0, canvas.width, canvas.height);
    };
    const tryModes = (pixels, invert = false) => {
      const opts = { inversionAttempts: invert ? "attemptBoth" : "dontInvert" };
      // 1. Dark-red QR on grey-white LCD (Monsieur Cuisine Smart): min(G, B) gives maximum contrast.
      const redBoost = enhanceRedQr(pixels);
      const fromRed = globalThis.jsQR(redBoost.data, redBoost.width, redBoost.height, opts)?.data;
      if (fromRed) return fromRed;
      // 2. Box-blurred min(G, B) removes LCD pixel-grid moire.
      const smooth = boxBlurGray(redBoost);
      const fromSmooth = globalThis.jsQR(smooth.data, smooth.width, smooth.height, opts)?.data;
      if (fromSmooth) return fromSmooth;
      // 3. Original RGB fallback (for black/blue/printed QR codes).
      return globalThis.jsQR(pixels.data, pixels.width, pixels.height, opts)?.data;
    };

    // Multi-scale full frame first: lower resolutions average out LCD moire while keeping the whole QR intact.
    const scales = [1000, 1400, 750, 1800, 2200];
    for (const [i, limit] of scales.entries()) {
      progress(i + 1, scales.length + 5);
      await new Promise(resolve => setTimeout(resolve, 0));
      const code = tryModes(drawRegion(0, 0, width, height, limit));
      if (code) return code;
    }

    // Percentage-based centre & overlapping 65% crops for photos taken from further away.
    const cropW = Math.round(width * 0.65), cropH = Math.round(height * 0.65);
    const regions = [
      [Math.round((width - cropW) / 2), Math.round((height - cropH) / 2), cropW, cropH],
      [0, 0, cropW, cropH],
      [width - cropW, 0, cropW, cropH],
      [0, height - cropH, cropW, cropH],
      [width - cropW, height - cropH, cropW, cropH],
    ];
    for (const [i, [x, y, w, h]] of regions.entries()) {
      progress(scales.length + i + 1, scales.length + regions.length);
      await new Promise(resolve => setTimeout(resolve, 0));
      const code = tryModes(drawRegion(x, y, w, h, 1200), i === 0);
      if (code) return code;
    }
  } finally {
    canvas.width = canvas.height = 1;
    URL.revokeObjectURL(url);
  }
}

function enhanceRedQr(pixels) {
  const { width, height, data } = pixels;
  const out = new Uint8ClampedArray(data.length);
  let lo = 255, hi = 0;
  for (let i = 0; i < data.length; i += 4) {
    const v = data[i + 1] < data[i + 2] ? data[i + 1] : data[i + 2];
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  }
  const span = Math.max(1, hi - lo);
  for (let i = 0; i < data.length; i += 4) {
    const v = data[i + 1] < data[i + 2] ? data[i + 1] : data[i + 2];
    const norm = ((v - lo) * 255) / span;
    out[i] = out[i + 1] = out[i + 2] = norm;
    out[i + 3] = 255;
  }
  return new ImageData(out, width, height);
}

function boxBlurGray(pixels) {
  const { width, height, data } = pixels;
  const out = new Uint8ClampedArray(data.length);
  for (let y = 0; y < height; y++) {
    const y0 = y > 0 ? y - 1 : 0;
    const y2 = y + 1 < height ? y + 1 : height - 1;
    for (let x = 0; x < width; x++) {
      const x0 = x > 0 ? x - 1 : 0;
      const x2 = x + 1 < width ? x + 1 : width - 1;
      const sum =
        data[(y0 * width + x0) * 4] + data[(y0 * width + x) * 4] + data[(y0 * width + x2) * 4] +
        data[(y * width + x0) * 4] + data[(y * width + x) * 4] + data[(y * width + x2) * 4] +
        data[(y2 * width + x0) * 4] + data[(y2 * width + x) * 4] + data[(y2 * width + x2) * 4];
      const v = (sum / 9) | 0;
      const idx = (y * width + x) * 4;
      out[idx] = out[idx + 1] = out[idx + 2] = v;
      out[idx + 3] = 255;
    }
  }
  return new ImageData(out, width, height);
}

function decodeCanvas(context) {
  const {width, height} = context.canvas;
  const pixels = context.getImageData(0, 0, width, height);
  const red = enhanceRedQr(pixels);
  return globalThis.jsQR(red.data, width, height, { inversionAttempts: "dontInvert" })?.data ||
    globalThis.jsQR(pixels.data, width, height)?.data;
}

class SmartPairingPanel extends HTMLElement {
  set hass(hass) {
    this._hass = hass;
    if (this.shadowRoot || !this.isConnected) return;
    this.render();
  }

  connectedCallback() {
    if (this._hass && !this.shadowRoot) this.render();
  }

  render() {
    const lang = (this._hass.language || "").split("-")[0];
    this.text = copy[lang] || copy.en;
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host { display:block; min-height:100%; color:var(--primary-text-color); }
        main { margin:auto; max-width:32rem; padding:32px 20px; font:inherit; }
        h1 { font-size:1.5rem; } p { line-height:1.5; }
        button, .camera-btn { font:inherit; padding:12px 20px; border:0; border-radius:8px;
                 background:var(--primary-color); color:var(--text-primary-color, white); cursor:pointer;
                 display:inline-flex; align-items:center; justify-content:center; vertical-align:middle; }
        .camera-btn { position:relative; overflow:hidden; margin:0; }
        .camera-btn.disabled { opacity:.6; pointer-events:none; }
        video { width:100%; max-height:48vh; margin:.6rem 0; } [hidden] { display:none !important; }
        /* Overlay the native file input directly on the button so iOS Safari and the HA companion app
           handle the tap natively without programmatic input.click() inside Shadow DOM. */
        .file { position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:pointer; font-size:100px; }
        button:disabled { opacity:.6; } a { color:var(--primary-color); }
        details { margin-top:1rem; } summary { cursor:pointer; }
        details label { display:block; margin:1rem 0 .35rem; }
        input[type=password] { box-sizing:border-box; width:100%; padding:.5rem; font:inherit; }
        details button { margin-top:.6rem; }
      </style>
      <main><h1></h1><p class="help"></p>
      <video hidden muted playsinline></video>
      <button type="button" class="live" hidden disabled></button>
      <label class="camera-btn disabled"><span class="camera-text"></span><input class="file" type="file" accept="image/*" disabled></label>
      <details><summary></summary><form autocomplete="off">
      <label for="qr-text"></label><input id="qr-text" type="password" autocomplete="off"
        autocapitalize="off" spellcheck="false" maxlength="8192" required>
      <button type="submit" disabled></button></form></details>
      <p role="status" aria-live="polite"></p>
      <a href="/config/integrations/integration/monsieur_cuisine_cloud"></a></main>`;
    root.querySelector("h1").textContent = this.text.title;
    root.querySelector(".help").textContent = this.text.help;
    root.querySelector("a").textContent = this.text.back;
    this.message = root.querySelector("[role=status]");
    this.button = root.querySelector(".camera-btn");
    this.fileInput = root.querySelector("input[type=file]");
    this.submit = root.querySelector("[type=submit]");
    this.submit.textContent = this.text.pair;
    root.querySelector("summary").textContent = this.text.paste;
    root.querySelector("details label").textContent = this.text.textLabel;
    const field = root.querySelector("#qr-text");
    root.querySelector("form").onsubmit = async (event) => {
      event.preventDefault();
      if (this.submit.disabled || !field.value.trim()) return;
      const code = field.value.trim();
      field.value = "";
      await this.scan(code);
    };
    root.querySelector(".camera-text").textContent = this.text.camera;
    this.fileInput.onchange = async () => {
      const file = this.fileInput.files[0];
      this.fileInput.value = "";
      if (file) await this.scan(file);
    };
    this.live = root.querySelector(".live");
    this.video = root.querySelector("video");
    // The Home Assistant companion app's web view crashed when opening the camera directly:
    // it gets the system photo picker only (no capture attribute, no live stream).
    const companionApp = /Home ?Assistant\//i.test(navigator.userAgent);
    this.live.hidden = companionApp || !(globalThis.isSecureContext && navigator.mediaDevices?.getUserMedia);
    this.live.textContent = this.text.live;
    this.live.onclick = () => this.liveSession ? this.stopLive() : this.startLive();
    this.prepare();
  }

  setControlsDisabled(disabled) {
    this.live.disabled = disabled;
    this.fileInput.disabled = disabled;
    this.submit.disabled = disabled;
    this.button.classList.toggle("disabled", disabled);
  }

  async prepare() {
    try {
      const entries = await this._hass.callWS({ type: "config_entries/get", domain: "monsieur_cuisine_cloud" });
      const id = new URLSearchParams(location.search).get("flow_id");
      let flow;
      if (id && /^[a-z0-9-]{20,64}$/i.test(id)) {
        try {
          flow = await this._hass.callApi("GET", "config/config_entries/options/flow/" + id);
        } catch {
          // Navigating away from the Configure dialog closes its flow_id; open a fresh one below.
          flow = null;
        }
      }
      if (!flow && entries.length === 1) {
        flow = await this._hass.callApi("POST", "config/config_entries/options/flow", { handler: entries[0].entry_id });
      }
      if (flow?.type === "menu") {
        flow = await this._hass.callApi("POST", "config/config_entries/options/flow/" + flow.flow_id, { next_step_id: "pair" });
      }
      if (flow?.type !== "form" || flow.step_id !== "pair" ||
          !entries.some((entry) => entry.entry_id === flow.handler) ||
          !flow.data_schema?.some((field) => field.name === "smart_pairing_qr")) {
        throw new Error("No matching pairing dialog");
      }
      this.resource = "config/config_entries/options/flow/" + flow.flow_id;
      this.setControlsDisabled(false);
    } catch {
      this.message.textContent = this.text.unavailable;
    }
  }

  disconnectedCallback() { this.stopLive(); }

  stopLive() {
    const session = this.liveSession;
    this.liveSession = null;
    if (!session) return;
    document.removeEventListener("visibilitychange", session.visibility);
    session.stream?.getTracks().forEach(track => track.stop());
    this.video.srcObject = null;
    this.video.hidden = true;
    this.live.textContent = this.text.live;
  }

  async startLive() {
    const session = {};
    this.liveSession = session;
    this.live.textContent = this.text.stop;
    session.visibility = () => { if (document.hidden) this.stopLive(); };
    document.addEventListener("visibilitychange", session.visibility);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({audio:false,
        video:{facingMode:{ideal:"environment"}, width:{ideal:1920}, height:{ideal:1080}}});
      if (this.liveSession !== session) { stream.getTracks().forEach(track => track.stop()); return; }
      session.stream = stream;
      this.video.srcObject = stream;
      this.video.hidden = false;
      await this.video.play();
      const canvas = document.createElement("canvas");
      const ctx = canvas.getContext("2d", {willReadFrequently:true});
      while (this.liveSession === session) {
        if (this.video.readyState >= 2 && this.video.videoWidth) {
          const ratio = Math.min(1, 1440 / Math.max(this.video.videoWidth, this.video.videoHeight));
          canvas.width = Math.round(this.video.videoWidth * ratio);
          canvas.height = Math.round(this.video.videoHeight * ratio);
          ctx.drawImage(this.video, 0, 0, canvas.width, canvas.height);
          const code = decodeCanvas(ctx);
          if (code) { this.stopLive(); await this.scan(code); return; }
        }
        await new Promise(resolve => setTimeout(resolve, 300));
      }
    } catch {
      if (this.liveSession === session) { this.stopLive(); this.message.textContent = this.text.denied; }
    }
  }

  async scan(source) {
    if (this.fileInput.disabled) return;
    this.stopLive();
    this.setControlsDisabled(true);
    this.message.textContent = this.text.working;
    let sent = false;
    let reminder;
    try {
      const code = typeof source === "string" ? source : await readCode(source, (i, total) => {
        this.message.textContent = this.text.region + " " + i + "/" + total + "…";
      });
      if (!code) throw new Error("Unreadable QR code");
      sent = true;
      this.message.textContent = this.text.pairing;
      reminder = setTimeout(() => { this.message.textContent = this.text.waiting; }, 15000);
      const result = await this._hass.callApi("POST", this.resource, { smart_pairing_qr: code });
      if (result.type === "create_entry") {
        this.message.textContent = this.text.success;
        return;
      }
      const error = result.errors?.base;
      this.message.textContent = error === "invalid_qr" ? this.text.format + " " + formatHint(code, this.text) :
        error === "pair_rejected" ? this.text.rejected : this.text.uncertain;
    } catch {
      this.message.textContent = sent ? this.text.uncertain : this.text.bad;
    } finally {
      clearTimeout(reminder);
    }
    this.setControlsDisabled(false);
  }
}

customElements.define("mc-smart-pairing", SmartPairingPanel);
