// End-to-end UI Playwright tests across all 5 panel tabs (Recipes, Favourites, Shopping, Planner,
// Cooking bot + Skills), including mobile viewport overflow checks on Chromium and WebKit (iOS engine).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { test } = require("node:test");
const { chromium, webkit } = require("playwright");

const hasWebKit = (() => {
  try { return fs.existsSync(webkit.executablePath()); } catch { return false; }
})();

const engines = [
  ["chromium", chromium, process.env.CHROME_FOR_TESTING ? {executablePath: process.env.CHROME_FOR_TESTING} : {}],
  ...(hasWebKit ? [["webkit", webkit, {}]] : []),
];

async function mountPanel(page, {language = "de", admin = true} = {}) {
  const errors = [];
  page.on("pageerror", err => errors.push("pageerror: " + err.message));
  page.on("console", msg => { if (msg.type() === "error") errors.push("console.error: " + msg.text()); });

  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.host !== "panel.test") return route.abort();
    if (["/recipes.js", "/kitchen.js", "/cover.js"].includes(url.pathname)) {
      return route.fulfill({
        path: path.join(__dirname, "../custom_components/monsieur_cuisine_cloud/www", url.pathname),
        contentType: "text/javascript",
      });
    }
    return route.fulfill({
      contentType: "text/html",
      body: '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">' +
            '<style>body{margin:0;background:#121212;color:#eee;font-family:-apple-system,sans-serif}</style>' +
            '<mc-recipe-panel></mc-recipe-panel><script type="module" src="/recipes.js"></script>',
    });
  });

  await page.goto("https://panel.test/mc-recipes/title");
  await page.evaluate(() => customElements.whenDefined("mc-recipe-panel"));

  await page.evaluate(({lang, isAdmin}) => {
    const d1 = new Date(Date.now() + 86400000);
    const d2 = new Date(Date.now() + 2 * 86400000);
    const fmt = d => [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join("-");
    window.day1 = fmt(d1);
    window.day2 = fmt(d2);
    window.calls = [];
    window.planned = [];
    window.lists = [
      {id: 0, name: "default", count: 2, covers: []},
      {id: 20, name: "Schnelles Mittagessen", count: 2, covers: []},
      {id: 10, name: "Abends & Mitnehmen", count: 1, covers: []},
    ];
    window.memberships = {"101": [20], "102": [20], "103": [10], "104": [0]};
    window.recipes = [
      {id: 42, title: "Tomatensuppe", translation_id: 101, source: "own", duration: 25, status: "private-publish"},
      {id: 43, title: "Bolognese", translation_id: 102, source: "own", duration: 40, status: "private-publish"},
      {id: 44, title: "Curry", translation_id: 103, source: "own", duration: 30, status: "private-publish"},
      {id: 45, title: "Apfelkuchen", translation_id: 104, source: "own", duration: 50, status: "private-publish"},
      {id: 46, title: "Zwiebelsuppe", translation_id: 105, source: "own", duration: 35, status: "private-publish"},
    ];
    window.skills = [
      {slug: "resteverwertung", name: "Resteverwertung", description: "Findet Rezepte aus Vorräten.", content: "---\nname: Resteverwertung\ndescription: Findet Rezepte aus Vorräten.\n---\nSuche erst eigene Rezepte."},
    ];
    window.shoppingDone = false;
    window.ha = {
      language: lang,
      user: {id: "user1"},
      states: {
        "conversation.koch": {entity_id: "conversation.koch", state: "", attributes: {friendly_name: "Koch"}},
      },
      callWS: async req => {
        window.calls.push(req);
        if (req.type === "call_service" && req.domain === "todo" && req.service === "update_item") {
          window.shoppingDone = req.service_data.status === "completed";
          return {};
        }
        const a = req.action;
        if (a === "accounts") {
          return [{id: "A", name: "DE", write: true, admin: isAdmin, list: "todo.mc_list", devices: [{id: "D1", name: "Smart"}], chat_agent: "conversation.koch"}];
        }
        if (a === "search") return {items: [...window.recipes], total: window.recipes.length};
        if (a === "lists") return [...window.lists];
        if (a === "list_memberships") return {...window.memberships};
        if (a === "list_recipes") {
          const lid = req.list_id;
          const items = window.recipes.filter(r => (window.memberships[String(r.translation_id)] || []).includes(lid))
            .map(r => ({...r, lists: window.memberships[String(r.translation_id)] || []}));
          return {items, has_more: false};
        }
        if (a === "list_create") {
          const created = {id: 30, name: req.name, count: 0, covers: []};
          window.lists.push(created);
          return created;
        }
        if (a === "list_add") {
          const key = String(req.translation_id);
          window.memberships[key] = Array.from(new Set([...(window.memberships[key] || []), req.list_id]));
          return {translation_id: req.translation_id};
        }
        if (a === "list_remove") {
          const key = String(req.translation_id);
          window.memberships[key] = (window.memberships[key] || []).filter(x => x !== req.list_id);
          return {translation_id: req.translation_id};
        }
        if (a === "shopping") {
          return {
            version: "v1",
            listed: [42],
            categories: [{name: "Gemüse", items: [{text: "500 g Tomaten", done: window.shoppingDone, uid: "u1", aisle: "produce"}]}],
            recipes: [{name: "Tomatensuppe", id: 42, items: [{text: "500 g Tomaten", done: window.shoppingDone, uid: "u1"}]}],
          };
        }
        if (a === "planner") return [...window.planned];
        if (a === "planner_add") {
          const rec = window.recipes.find(r => r.id === req.recipe_id) || window.recipes[0];
          window.planned.push({entry_id: 91, id: rec.id, title: rec.title, day: req.day, duration: rec.duration});
          return {done: true};
        }
        if (a === "planner_move") {
          window.planned = window.planned.map(e => e.entry_id === req.entry_id ? {...e, day: req.day} : e);
          return {done: true};
        }
        if (a === "planner_remove") {
          window.planned = window.planned.filter(e => e.entry_id !== req.entry_id);
          return {done: true};
        }
        if (a === "chats") return [];
        if (a === "skills_list") return {skills: window.skills.map(({slug, name, description}) => ({slug, name, description}))};
        if (a === "skill_get") return window.skills.find(s => s.slug === req.skill);
        if (a === "skill_save") {
          const meta = {slug: req.skill, name: req.skill === "wochenplan" ? "Wochenplan" : "Resteverwertung", description: "Gespeichert", content: req.content};
          window.skills = [...window.skills.filter(s => s.slug !== req.skill), meta];
          return {slug: meta.slug, name: meta.name, description: meta.description};
        }
        if (a === "skill_delete") {
          window.skills = window.skills.filter(s => s.slug !== req.skill);
          return {deleted: true};
        }
        return {};
      },
    };
    document.querySelector("mc-recipe-panel").hass = window.ha;
  }, {lang: language, isAdmin: admin});

  return errors;
}

async function assertNoOverflow(page, label) {
  const problems = await page.evaluate(() => {
    const vw = window.innerWidth;
    const issues = [];
    if (document.documentElement.scrollWidth > vw + 1) {
      issues.push(`document scrollWidth ${document.documentElement.scrollWidth} > vw ${vw}`);
    }
    const root = document.querySelector("mc-recipe-panel").shadowRoot;
    // Check 5-tab bar stays on a single row and inside viewport.
    const tabs = Array.from(root.querySelectorAll("#views button"));
    if (tabs.length === 5) {
      const top0 = tabs[0].getBoundingClientRect().top;
      for (const tab of tabs) {
        const r = tab.getBoundingClientRect();
        if (Math.abs(r.top - top0) > 2) issues.push(`tab ${tab.dataset.page} wrapped to second row`);
        if (r.right > vw + 1 || r.left < -1) issues.push(`tab ${tab.dataset.page} outside viewport (${r.left}..${r.right})`);
      }
    }
    // Check every visible interactive control fits strictly inside the viewport and is non-collapsed.
    const controls = root.querySelectorAll("button, select, input:not([type=checkbox]):not([type=file]), textarea, .date-wrap");
    for (const el of controls) {
      if (el.closest("[hidden]")) continue;
      const style = getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden") continue;
      const r = el.getBoundingClientRect();
      if (r.width === 0 && r.height === 0) continue; // inside collapsed <details> or inactive tab
      // Elements inside an intentionally horizontally scrollable strip (e.g. #filter chips, .tiles)
      // are checked via their scroll container instead of their own right edge.
      let scroller = el.parentElement;
      while (scroller && scroller !== root) {
        const ox = getComputedStyle(scroller).overflowX;
        if (ox === "auto" || ox === "scroll") break;
        scroller = scroller.parentElement;
      }
      const target = (scroller && scroller !== root) ? scroller : el;
      const tr = target.getBoundingClientRect();
      const name = (target === el ? (el.id || el.className || el.tagName) : (target.id || target.className));
      if (tr.right > vw + 1) issues.push(`control ${name} overflows right (${tr.right.toFixed(1)} > ${vw})`);
      if (tr.left < -1) issues.push(`control ${name} overflows left (${tr.left.toFixed(1)} < 0)`);
      if (r.height < 20 && !el.closest(".date-wrap")) issues.push(`control ${name} collapsed height (${r.height.toFixed(1)}px)`);
    }
    return issues;
  });
  assert.deepEqual(problems, [], `${label} UI bugs: ${problems.join(" | ")}`);
}

for (const [engineName, engine, launchOpts] of engines) {
  test(`full UI journey across all 5 tabs (${engineName}, 390px mobile)`, async t => {
    const browser = await engine.launch(launchOpts);
    t.after(() => browser.close());
    const page = await browser.newPage({viewport: {width: 390, height: 844}});
    page.setDefaultTimeout(15000);
    const errors = await mountPanel(page, {language: "de", admin: true});
    const el = id => page.locator("#" + id);

    // 1. Recipes tab: cards rendered, filter chips visible, no overflow.
    await el("items").getByText("Tomatensuppe").waitFor();
    await assertNoOverflow(page, `${engineName} recipes`);

    // 2. Favourites / Lists tab: switch list, create new list.
    await page.locator('[data-page="lists"]').click();
    await el("listTiles").getByText("Schnelles Mittagessen").waitFor();
    await el("listTiles").getByText("Schnelles Mittagessen").click();
    await el("listItems").getByText("Tomatensuppe").waitFor();
    await el("newList").click();
    await el("listName").fill("Wochenende");
    await el("listForm").locator("button.pick").click();
    await el("listTiles").getByText("Wochenende").waitFor();
    await assertNoOverflow(page, `${engineName} lists`);

    // 3. Shopping tab: categories rendered, tick item, switch to recipes view.
    await page.locator('[data-page="shopping"]').click();
    await el("groups").getByText("500 g Tomaten").waitFor();
    await el("groups").locator('input[type="checkbox"]').first().check();
    await page.waitForFunction(() => window.shoppingDone === true);
    await el("group").selectOption("recipes");
    await el("groups").getByText("Tomatensuppe").waitFor();
    await assertNoOverflow(page, `${engineName} shopping`);

    // 4. Planner tab: alphabetical groups, iOS date box alignment, add -> move -> remove.
    await page.locator('[data-page="planner"]').click();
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
      {label: "Favoriten", items: ["Apfelkuchen"]},
      {label: "Meine Rezepte", items: ["Zwiebelsuppe"]},
    ]);

    const dateGeometry = await page.evaluate(() => {
      const root = document.querySelector("mc-recipe-panel").shadowRoot;
      const vw = window.innerWidth;
      const recipe = root.getElementById("planRecipe").getBoundingClientRect();
      const wrap = root.getElementById("planDate").closest(".date-wrap").getBoundingClientRect();
      const input = root.getElementById("planDate").getBoundingClientRect();
      const add = root.getElementById("planAdd").getBoundingClientRect();
      return {vw, recipe, wrap, input, add};
    });
    assert.ok(dateGeometry.wrap.right <= dateGeometry.vw + 1, `${engineName} date wrap overflow: ${JSON.stringify(dateGeometry)}`);
    assert.ok(dateGeometry.input.right <= dateGeometry.wrap.right + 1, `${engineName} date input outside wrap: ${JSON.stringify(dateGeometry)}`);
    assert.ok(Math.abs(dateGeometry.wrap.right - dateGeometry.recipe.right) <= 1.5,
      `${engineName} date wrap right (${dateGeometry.wrap.right}) != recipe right (${dateGeometry.recipe.right})`);
    assert.ok(Math.abs(dateGeometry.add.right - dateGeometry.recipe.right) <= 1.5,
      `${engineName} add button right (${dateGeometry.add.right}) != recipe right (${dateGeometry.recipe.right})`);

    // Add dish on day1
    await el("planRecipe").selectOption("42");
    const day1 = await page.evaluate(() => window.day1);
    const day2 = await page.evaluate(() => window.day2);
    await el("planDate").fill(day1);
    await el("planAdd").click();
    await el("days").getByText("Tomatensuppe").waitFor();

    // Check move date box inside card has no overflow either
    const moveOverflow = await page.evaluate(() => {
      const root = document.querySelector("mc-recipe-panel").shadowRoot;
      const card = root.querySelector("#days article.day:not(.empty)");
      const wrap = card.querySelector(".plan-edit .date-wrap").getBoundingClientRect();
      return {cardRight: card.getBoundingClientRect().right, wrapRight: wrap.right, vw: window.innerWidth};
    });
    assert.ok(moveOverflow.wrapRight <= moveOverflow.cardRight + 1 && moveOverflow.wrapRight <= moveOverflow.vw + 1,
      `${engineName} move date overflows card: ${JSON.stringify(moveOverflow)}`);
    await assertNoOverflow(page, `${engineName} planner with dish`);

    if (process.env.SCREENSHOT_DIR) {
      await page.screenshot({path: path.join(process.env.SCREENSHOT_DIR, `planner-${engineName}.png`), fullPage: true});
    }

    // Move dish to day2
    await el("days").locator(".plan-move-date").first().fill(day2);
    await el("days").locator(".plan-move").first().click();
    await page.waitForFunction(d => window.calls.some(c => c.action === "planner_move" && c.day === d), day2);

    // Remove dish with two-tap confirmation
    const removeBtn = el("days").locator(".plan-remove").first();
    await removeBtn.click();
    await removeBtn.click();
    await page.waitForFunction(() => window.calls.some(c => c.action === "planner_remove"));

    // 5. Cooking bot tab + Skills: view, edit existing, create new, delete with two-tap.
    await page.locator('[data-page="chat"]').click();
    await el("skillBox").waitFor();
    await el("skillBox").locator("summary").click();
    await el("skillList").getByText("Resteverwertung (resteverwertung)").waitFor();

    // Edit existing skill
    await el("skillList").locator("button", {hasText: "Bearbeiten"}).first().click();
    await el("skillForm").waitFor();
    assert.equal(await el("skillSlug").inputValue(), "resteverwertung");
    await el("skillContent").fill("---\nname: Resteverwertung\ndescription: Aktualisiert\n---\nNeu.");
    await assertNoOverflow(page, `${engineName} skill editor open`);
    await el("skillSave").click();
    await page.waitForFunction(() => window.calls.some(c => c.action === "skill_save" && c.skill === "resteverwertung"));

    // Create new skill
    await el("skillNew").click();
    await el("skillSlug").fill("wochenplan");
    await el("skillContent").fill("---\nname: Wochenplan\ndescription: Plant 5 Gerichte\n---\nVorschlag machen.");
    await el("skillSave").click();
    await el("skillList").getByText("Wochenplan (wochenplan)").waitFor();

    if (process.env.SCREENSHOT_DIR) {
      await page.screenshot({path: path.join(process.env.SCREENSHOT_DIR, `chat-skills-${engineName}.png`), fullPage: true});
    }

    // Delete skill (two-tap)
    const delBtn = el("skillList").locator(".skill-del").last();
    await delBtn.click();
    await delBtn.click();
    await page.waitForFunction(() => window.calls.some(c => c.action === "skill_delete"));

    // 6. Hot-reload guard: loading recipes.js again must not throw CustomElementRegistry error.
    await page.evaluate(async () => { await import("/recipes.js?reload=1"); });

    assert.deepEqual(errors, [], `${engineName} had console/page errors: ${errors.join("; ")}`);
  });
}

test("skills drawer is read-only for non-admin users", async t => {
  const browser = await chromium.launch(process.env.CHROME_FOR_TESTING ? {executablePath: process.env.CHROME_FOR_TESTING} : {});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport: {width: 390, height: 844}});
  const errors = await mountPanel(page, {language: "de", admin: false});
  const el = id => page.locator("#" + id);

  await page.locator('[data-page="chat"]').click();
  await el("skillBox").waitFor();
  await el("skillBox").locator("summary").click();
  await el("skillList").getByText("Resteverwertung (resteverwertung)").waitFor();
  assert.equal(await el("skillNew").isVisible(), false);
  assert.equal(await el("skillList").locator("button").count(), 0);
  assert.deepEqual(errors, []);
});
