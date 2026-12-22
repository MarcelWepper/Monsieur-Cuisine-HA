// The recipe panel's Cooking bot tab: separate chats, sending, the agent choice, deleting.
// Run with Playwright available to Node (see tools/browser_tests.sh); CHROME_FOR_TESTING is optional.
const assert = require("node:assert/strict");
const path = require("node:path");
const { test } = require("node:test");
const { chromium } = require("playwright");

for (const language of ["en", "de"]) {
  test("cooking bot chats: " + language, async t => {
    const de = language === "de";
    const browser = await chromium.launch({executablePath: process.env.CHROME_FOR_TESTING});
    t.after(() => browser.close());
    const page = await browser.newPage({viewport: {width: 390, height: 800}});
    page.setDefaultTimeout(15000);
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.host !== "panel.test") return route.abort();
      if (["/recipes.js", "/kitchen.js", "/cover.js"].includes(url.pathname)) {
        return route.fulfill({path: path.join(__dirname, "../custom_components/monsieur_cuisine_cloud/www", url.pathname),
          contentType: "text/javascript"});
      }
      return route.fulfill({contentType: "text/html",
        body: '<mc-recipe-panel></mc-recipe-panel><script type="module" src="/recipes.js"></script>'});
    });
    await page.goto("https://panel.test/mc-recipes/chat");
    await page.evaluate(() => customElements.whenDefined("mc-recipe-panel"));
    await page.evaluate(lang => {
      // Two chats on the server; the agent answers with what it was asked.
      const chats = {
        c1: {id: "c1", title: "Lauchsuppe", agent_id: "conversation.koch", updated: 2,
             messages: [{role: "user", text: "Zutaten Lauchsuppe?"}, {role: "assistant", text: "Lauch, Hack, Brühe."}]},
        c2: {id: "c2", title: "Einkauf", agent_id: "conversation.koch", updated: 1,
             messages: [{role: "user", text: "Feta?"}, {role: "assistant", text: "Ja, 200 g."}]},
      };
      window.calls = [];
      window.skills = [];
      window.ha = {language: lang, user: {id: "user1"}, states: {
        "conversation.home_assistant": {state: "", attributes: {friendly_name: "Home Assistant"}},
        "conversation.koch": {state: "", attributes: {friendly_name: "Koch"}},
        "conversation.lokal": {state: "", attributes: {friendly_name: "Lokal"}}},
        callWS: async req => {
          calls.push(req);
          if (req.action === "accounts") return [{id: "A", name: "CY", write: true, admin: true, devices: [], chat_agent: "conversation.koch"}];
          if (req.action === "skills_list") return {skills: [...window.skills]};
          if (req.action === "skill_save") {
            window.skills = [...window.skills.filter(s => s.slug !== req.skill), {slug: req.skill, name: "Wochenplan", description: "Plant die Woche"}];
            return {slug: req.skill, name: "Wochenplan", description: "Plant die Woche"};
          }
          if (req.action === "skill_delete") {
            window.skills = window.skills.filter(s => s.slug !== req.skill);
            return {deleted: true};
          }
          if (req.action === "chats") return Object.values(chats).sort((a, b) => b.updated - a.updated)
            .map(({messages, ...rest}) => ({...rest, count: messages.length}));
          if (req.action === "chat_get") return chats[req.chat_id];
          if (req.action === "chat_delete") { delete chats[req.chat_id]; return {done: true}; }
          if (req.action === "chat_send") {
            await new Promise((resolve, reject) => { window.answer = resolve; window.fail = reject; });
            const chat = chats[req.chat_id] || {id: "c3", title: req.text, agent_id: req.agent_id, messages: []};
            chat.messages = [...chat.messages, {role: "user", text: req.text}, {role: "assistant", text: "Echo: " + req.text}];
            chat.updated = 3; chat.agent_id = req.agent_id;
            chats[chat.id] = chat;
            return chat;
          }
          if (req.action === "search") return {items: [], total: 0};
          if (req.action === "lists") return [];
          if (req.action === "list_memberships") return {};
          return {};
        }};
      document.querySelector("mc-recipe-panel").hass = ha;
    }, language);
    const el = id => page.locator("#" + id);
    const bubbles = () => el("chatLog").locator(".bubble").allTextContents();

    // The tab opens the newest chat, and shows which agent answers.
    await page.locator("[data-page=chat][aria-current=page]").waitFor();
    assert.equal(await page.locator("[data-page=chat]").textContent(), "Bot");
    await el("chatLog").getByText("Lauch, Hack, Brühe.").waitFor();
    assert.deepEqual(await bubbles(), ["Zutaten Lauchsuppe?", "Lauch, Hack, Brühe."]);
    assert.equal(await el("chatAgent").inputValue(), "conversation.koch");
    assert.equal(await el("chatAgentWrap").isVisible(), true);
    assert.equal(await el("find").isVisible(), false);

    // Switching shows the other chat; sending shows a pending answer, then the reply.
    await el("chatPick").selectOption("c2");
    await el("chatLog").getByText("Ja, 200 g.").waitFor();
    await el("chatText").fill("Und Lauch?");
    await el("chatText").press("Enter");
    await el("chatLog").locator(".thinking").waitFor();
    await page.evaluate(() => window.answer());
    await el("chatLog").getByText("Echo: Und Lauch?").waitFor();
    assert.deepEqual(await bubbles(), ["Feta?", "Ja, 200 g.", "Und Lauch?", "Echo: Und Lauch?"]);
    const sent = await page.evaluate(() => calls.filter(c => c.action === "chat_send"));
    assert.equal(sent[0].chat_id, "c2");
    assert.equal(sent[0].agent_id, "conversation.koch");
    assert.equal(sent[0].account, "A");

    // The agent can be changed within a chat. A new chat starts with the configured agent again, even
    // though this device remembers the other one; the old chat keeps its new agent.
    await el("chatAgent").selectOption("conversation.lokal");
    await el("chatText").fill("Noch da?");
    await el("chatText").press("Enter");
    await page.evaluate(() => window.answer());
    await el("chatLog").getByText("Echo: Noch da?").waitFor();
    const switched = await page.evaluate(() => calls.filter(c => c.action === "chat_send").at(-1));
    assert.deepEqual([switched.chat_id, switched.agent_id], ["c2", "conversation.lokal"]);
    await el("chatNew").click();
    await page.waitForFunction(() => document.querySelector("mc-recipe-panel").shadowRoot
      .getElementById("chatAgent").value === "conversation.koch");
    await el("chatPick").selectOption("c2");
    await el("chatLog").getByText("Echo: Noch da?").waitFor();
    assert.equal(await el("chatAgent").inputValue(), "conversation.lokal");

    // A lost connection is named, in both forms Home Assistant's frontend uses; other errors keep their text.
    const lost = de ? /^Die Verbindung zu Home Assistant war unterbrochen/ : /^The connection to Home Assistant was interrupted/;
    for (const [error, shown] of [
      [3, lost],
      [{type: "result", success: false, error: {code: 3, message: "Connection lost"}}, lost],
      [{code: "home_assistant_error", message: "Broken"}, de ? /^Aktion fehlgeschlagen\. Broken$/ : /^Action failed\. Broken$/],
    ]) {
      await el("chatText").fill("Hallo?");
      await el("chatText").press("Enter");
      await el("chatLog").locator(".thinking").waitFor();
      await page.evaluate(err => window.fail(err), error);
      await el("chatLog").locator(".thinking").waitFor({state: "detached"});
      assert.match((await bubbles()).at(-1), shown);
    }
    await el("chatPick").selectOption("c1");
    await el("chatLog").getByText("Lauch, Hack, Brühe.").waitFor();

    // A long chat scrolls inside its own box; the page itself does not grow with it.
    await page.evaluate(() => {
      const log = document.querySelector("mc-recipe-panel").shadowRoot.getElementById("chatLog");
      for (let i = 0; i < 40; i++) {
        const bubble = document.createElement("div");
        bubble.className = "bubble assistant";
        bubble.textContent = "Zeile " + i + " " + "Text ".repeat(20);
        log.append(bubble);
      }
      log.scrollTop = log.scrollHeight;
    });
    const box = await page.evaluate(() => {
      const root = document.querySelector("mc-recipe-panel").shadowRoot;
      const log = root.getElementById("chatLog");
      const form = root.getElementById("chatForm");
      return {
        scrolls: log.scrollHeight > log.clientHeight + 200,
        height: log.clientHeight,
        atEnd: log.scrollTop + log.clientHeight >= log.scrollHeight - 2,
        page: document.documentElement.scrollHeight <= window.innerHeight + 400,
        noOverlap: log.getBoundingClientRect().bottom <= form.getBoundingClientRect().top + 1,
      };
    });
    assert.equal(box.scrolls, true);
    assert.equal(box.atEnd, true);
    assert.equal(box.noOverlap, true, "chat messages must never bleed behind #chatForm");
    assert.ok(box.height < 800, "the chat box is shorter than the screen");
    await el("chatNew").click();
    // A new chat starts empty and becomes its own entry; Shift+Enter writes a new line.
    await el("chatNew").click();
    assert.equal(await el("chatLog").locator(".hint").count(), 1);
    await el("chatText").fill("Was kochen");
    await el("chatText").press("Shift+Enter");
    assert.equal(await el("chatText").inputValue(), "Was kochen\n");
    await el("chatText").press("Enter");
    await page.evaluate(() => window.answer());
    await el("chatLog").getByText(/Echo: Was kochen/).waitFor();
    assert.equal(await el("chatPick").inputValue(), "c3");
    assert.equal(await el("chatPick").locator("option").count(), 4);

    // Deleting needs a second tap.
    await el("chatDelete").click();
    assert.equal(await el("chatDelete").textContent(), de ? "Zum Löschen nochmal tippen" : "Tap again to delete");
    await el("chatDelete").click();
    await page.waitForFunction(() => document.querySelector("mc-recipe-panel").shadowRoot
      .querySelectorAll("#chatPick option").length === 3);

    // Attach a photo and trigger a 1-tap quick action chip ("Match leftovers" / "Reste finden").
    const png1x1 = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg==",
      "base64",
    );
    await el("chatPhoto").setInputFiles({name: "fridge.png", mimeType: "image/png", buffer: png1x1});
    await el("chatPhotoPreview").waitFor({state: "visible"});
    const quickBtn = el("chatQuick").locator('[data-quick="chatQuickLeftovers"]');
    await quickBtn.waitFor({state: "visible"});
    await quickBtn.click();
    await page.evaluate(() => window.answer());
    const lastSend = await page.evaluate(() => calls.filter(c => c.action === "chat_send").at(-1));
    assert.ok(lastSend.image && lastSend.image.startsWith("data:image/png;base64,"), "chat_send carries attached photo");
    assert.match(lastSend.text, /find_recipes_by_ingredients/);
    assert.equal(await el("chatPhotoPreview").isVisible(), false);

    // Skills drawer: create a Markdown skill and remove it with two-tap confirmation.
    await el("skillBox").locator("summary").click();
    await el("skillNew").click();
    await el("skillSlug").fill("wochenplan");
    await el("skillContent").fill("---\nname: Wochenplan\ndescription: Plant die Woche\n---\n5 Gerichte vorschlagen.");
    await el("skillSave").click();
    await el("skillList").getByText("Wochenplan (wochenplan)").waitFor();
    const saved = await page.evaluate(() => calls.filter(c => c.action === "skill_save"));
    assert.equal(saved.length, 1);
    assert.equal(saved[0].skill, "wochenplan");
    const delSkill = el("skillList").locator(".skill-del").first();
    await delSkill.click();
    assert.equal(await page.evaluate(() => calls.filter(c => c.action === "skill_delete").length), 0);
    await delSkill.click();
    await page.waitForFunction(() => window.calls.filter(c => c.action === "skill_delete").length === 1);

    await page.screenshot({path: path.join(process.env.SCREENSHOT_DIR || require("node:os").tmpdir(),
      `chat-tab-${language}.png`), fullPage: true});
  });

  test("planner tab add and remove dish: " + language, async t => {
    const de = language === "de";
    const browser = await chromium.launch({executablePath: process.env.CHROME_FOR_TESTING});
    t.after(() => browser.close());
    const page = await browser.newPage({viewport: {width: 390, height: 800}});
    page.setDefaultTimeout(15000);
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.host !== "panel.test") return route.abort();
      if (["/recipes.js", "/kitchen.js", "/cover.js"].includes(url.pathname)) {
        return route.fulfill({path: path.join(__dirname, "../custom_components/monsieur_cuisine_cloud/www", url.pathname),
          contentType: "text/javascript"});
      }
      return route.fulfill({contentType: "text/html",
        body: '<mc-recipe-panel></mc-recipe-panel><script type="module" src="/recipes.js"></script>'});
    });
    await page.goto("https://panel.test/mc-recipes/planner");
    await page.evaluate(() => customElements.whenDefined("mc-recipe-panel"));
    await page.evaluate(lang => {
      const tomorrow = new Date(Date.now() + 86400000);
      const dayStr = [tomorrow.getFullYear(), String(tomorrow.getMonth() + 1).padStart(2, "0"), String(tomorrow.getDate()).padStart(2, "0")].join("-");
      window.planDay = dayStr;
      window.planned = [];
      window.calls = [];
      window.ha = {language: lang, user: {id: "user1"}, states: {},
        callWS: async req => {
          calls.push(req);
          if (req.action === "accounts") return [{id: "A", name: "DE", write: true, devices: []}];
          if (req.action === "lists") return [
            {id: 0, name: "default", count: 2, covers: []},
            {id: 20, name: "Schnelles Mittagessen", count: 2, covers: []},
            {id: 10, name: "Abends & Mitnehmen", count: 1, covers: []},
          ];
          if (req.action === "list_memberships") return {
            "101": [20], "102": [20], "103": [10], "104": [0],
          };
          if (req.action === "search") return {items: [
            {id: 42, title: "Tomatensuppe", translation_id: 101, source: "own"},
            {id: 43, title: "Bolognese", translation_id: 102, source: "own"},
            {id: 44, title: "Curry", translation_id: 103, source: "own"},
            {id: 45, title: "Apfelkuchen", translation_id: 104, source: "own"},
            {id: 46, title: "Zwiebelsuppe", translation_id: 105, source: "own"},
          ], total: 5};
          if (req.action === "shopping") return {categories: [], recipes: [], version: "v1"};
          if (req.action === "planner") return [...window.planned];
          if (req.action === "planner_add") {
            const titles = {42: "Tomatensuppe", 43: "Bolognese", 44: "Curry", 45: "Apfelkuchen", 46: "Zwiebelsuppe"};
            window.planned.push({entry_id: 91, id: req.recipe_id, title: titles[req.recipe_id] || "Tomatensuppe", day: req.day, duration: 25});
            return {done: true};
          }
          if (req.action === "planner_remove") {
            window.planned = window.planned.filter(e => e.entry_id !== req.entry_id);
            return {done: true};
          }
          return {};
        }};
      document.querySelector("mc-recipe-panel").hass = ha;
    }, language);
    const el = id => page.locator("#" + id);

    // Form is visible even when planner is empty, with recipe list groups sorted alphabetically.
    await el("planForm").waitFor();
    const groups = await el("planRecipe").evaluate(sel =>
      Array.from(sel.querySelectorAll("optgroup"), g => ({
        label: g.label,
        items: Array.from(g.querySelectorAll("option"), o => o.textContent),
      }))
    );
    assert.deepEqual(groups, [
      {label: "Abends & Mitnehmen", items: ["Curry"]},
      {label: "Schnelles Mittagessen", items: ["Bolognese", "Tomatensuppe"]},
      {label: de ? "Favoriten" : "Favourites", items: ["Apfelkuchen"]},
      {label: de ? "Meine Rezepte" : "My recipes", items: ["Zwiebelsuppe"]},
    ]);
    // Mobile viewport check: recipe select, date wrapper and add button must align and fit within 390px.
    const overflow = await page.evaluate(() => {
      const root = document.querySelector("mc-recipe-panel").shadowRoot;
      const vw = window.innerWidth;
      const nodes = [
        ["planRecipe", root.getElementById("planRecipe")],
        ["planDateWrap", root.getElementById("planDate").closest(".date-wrap")],
        ["planDate", root.getElementById("planDate")],
        ["planAdd", root.getElementById("planAdd")],
      ];
      const boxes = Object.fromEntries(nodes.map(([id, el]) => {
        const r = el.getBoundingClientRect();
        return [id, {left: r.left, right: r.right, width: r.width, vw}];
      }));
      return {scrollWidth: document.documentElement.scrollWidth, vw, boxes};
    });
    assert.ok(overflow.scrollWidth <= overflow.vw, `Page overflows viewport: ${JSON.stringify(overflow)}`);
    for (const [id, box] of Object.entries(overflow.boxes)) {
      assert.ok(box.right <= box.vw + 1, `Control ${id} overflows viewport: ${JSON.stringify(box)}`);
    }
    assert.ok(Math.abs(overflow.boxes.planDateWrap.right - overflow.boxes.planRecipe.right) <= 1,
      `Date box right edge does not match recipe select: ${JSON.stringify(overflow.boxes)}`);
    await el("planRecipe").selectOption("42");
    assert.equal(await el("planRecipe").inputValue(), "42");
    const targetDay = await page.evaluate(() => window.planDay);
    await el("planDate").fill(targetDay);
    await el("planAdd").click();
    await el("days").getByText("Tomatensuppe").waitFor();
    const adds = await page.evaluate(() => calls.filter(c => c.action === "planner_add"));
    assert.equal(adds.length, 1);
    assert.equal(adds[0].recipe_id, 42);
    assert.equal(adds[0].day, targetDay);

    // Remove requires a second tap (armed confirmation).
    const removeBtn = el("days").locator(".plan-remove").first();
    await removeBtn.click();
    assert.equal(await removeBtn.textContent(), de ? "Zum Bestätigen erneut tippen" : "Tap again to confirm");
    assert.equal(await page.evaluate(() => calls.filter(c => c.action === "planner_remove").length), 0);
    await removeBtn.click();
    await page.waitForFunction(() => window.calls.filter(c => c.action === "planner_remove").length === 1);
    const removes = await page.evaluate(() => calls.filter(c => c.action === "planner_remove"));
    assert.equal(removes[0].entry_id, 91);
  });
}
