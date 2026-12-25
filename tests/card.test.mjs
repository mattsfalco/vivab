// Run with: node --test tests/card.test.mjs
//
// The cards run in a small fake of the browser, on what the integration
// shows for the address in the fixtures: tests/fixtures/card_<language>.json,
// which tests/test_frontend.py checks against the integration.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const CARD = new URL(
  "../custom_components/vivab_waste_pickups/frontend/vivab-waste-pickups-card.js",
  import.meta.url
);
// The card adds its version to the address of every picture.
const { version: VERSION } = JSON.parse(
  readFileSync(
    new URL("../custom_components/vivab_waste_pickups/manifest.json", import.meta.url),
    "utf8"
  )
);
const fixture = (language) =>
  JSON.parse(readFileSync(new URL(`./fixtures/card_${language}.json`, import.meta.url), "utf8"));

// Just enough of the DOM for the cards to render into.
class FakeElement {
  constructor() {
    this.children = new Map();
    this.listeners = {};
    this.events = [];
    this.renders = 0;
  }
  attachShadow() {
    this.shadowRoot = new FakeElement();
  }
  // Like in a browser, new markup replaces the elements inside.
  get innerHTML() {
    return this.html ?? "";
  }
  set innerHTML(html) {
    this.html = html;
    this.renders += 1;
    this.children = new Map();
  }
  getElementById(id) {
    if (!this.children.has(id)) this.children.set(id, new FakeElement());
    return this.children.get(id);
  }
  addEventListener(type, listener) {
    (this.listeners[type] ??= []).push(listener);
  }
  dispatchEvent(event) {
    this.events.push(event);
  }
  fire(type, event = {}) {
    for (const listener of this.listeners[type] ?? []) {
      listener({ type, preventDefault() {}, ...event });
    }
  }
}

function makeRegistry() {
  const elements = new Map();
  return {
    elements,
    define: (name, cls) => elements.set(name, cls),
    get: (name) => elements.get(name),
  };
}

// Runs the card on a page where the app has not started. startApp() then does
// what the Home Assistant frontend does: it puts a new registry and a new
// HTMLElement in place of the first ones, and defines <home-assistant>.
function open({ now = "2026-12-22T17:30:00+01:00", pageLanguage } = {}) {
  const fixed = Date.parse(now);
  class FixedDate extends Date {
    constructor(...args) {
      super(...(args.length ? args : [fixed]));
    }
    static now() {
      return fixed;
    }
  }
  const first = makeRegistry();
  const second = makeRegistry();
  const app = Promise.withResolvers();
  const whenDefined = (name) => {
    assert.equal(name, "home-assistant");
    return app.promise;
  };
  const context = vm.createContext({
    HTMLElement: class {},
    Date: FixedDate,
    console: { info() {} },
    customElements: { ...first, whenDefined },
    window: {},
    CustomEvent: class {
      constructor(type, init) {
        this.type = type;
        Object.assign(this, init);
      }
    },
    ...(pageLanguage !== undefined ? { document: { documentElement: { lang: pageLanguage } } } : {}),
  });
  // The browser runs the card as a module, where await works at the top level.
  // Here it runs inside an async function instead.
  const done = vm.runInContext(`(async () => {\n${readFileSync(CARD, "utf8")}\n})()`, context);
  const startApp = async () => {
    context.HTMLElement = FakeElement;
    context.customElements = { ...second, whenDefined };
    app.resolve();
    await done;
  };
  return { first: first.elements, registry: second.elements, context, startApp };
}

async function load(options) {
  const { registry, context, startApp } = open(options);
  await startApp();
  return { registry, context };
}

function makeHass(language = "sv", { timeZone = "Europe/Stockholm", firstWeekday = "language", change } = {}) {
  const data = fixture(language);
  if (change) change(data);
  return {
    ...data,
    language,
    locale: { language, time_zone: "server", first_weekday: firstWeekday },
    config: { time_zone: timeZone },
  };
}

async function render({ type = "vivab-waste-pickups-card", config = {}, language = "sv", now, hass, ...options } = {}) {
  const { registry, context } = await load({ now });
  const card = new (registry.get(type))();
  card.setConfig(config);
  card.hass = hass ?? makeHass(language, options);
  return { card, registry, context, root: card.shadowRoot, html: () => card.shadowRoot.innerHTML };
}

// The text of the markup, without tags, on one line.
const textOf = (html) => html.replace(/<style>[\s\S]*?<\/style>/g, "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
const tiles = (html) => [...html.matchAll(/class="tile"[^>]*data-entity="([^"]+)"/g)].map((match) => match[1]);
const click = (root, ...datasets) =>
  root.fire("click", { composedPath: () => datasets.map((dataset) => ({ dataset })) });

const SV = {
  first: "sensor.exempelvagen_12_a_fyrfackskarl_1",
  second: "sensor.exempelvagen_12_a_fyrfackskarl_2",
  food: "sensor.exempelvagen_12_a_matavfall",
  residual: "sensor.exempelvagen_12_a_restavfall",
  garden: "sensor.exempelvagen_12_a_tradgardsavfall",
  tank: "sensor.exempelvagen_12_a_slamtomning_sluten_tank_4_kbm",
  septic: "sensor.exempelvagen_12_a_slamtomning_slamavskiljare_2_kbm",
};
const EN = {
  tank: "sensor.exempelvagen_12_a_sludge_emptying_sluten_tank_4_kbm",
};

test("registers the cards, described in the language of the page", async () => {
  const { registry, context } = await load({ pageLanguage: "sv-SE" });
  assert.deepEqual([...registry.keys()], ["vivab-waste-pickups-card", "vivab-waste-pickups-bin-card"]);
  const cards = context.window.customCards;
  assert.deepEqual(
    JSON.parse(JSON.stringify(cards.map((card) => card.type))),
    ["vivab-waste-pickups-card", "vivab-waste-pickups-bin-card"]
  );
  assert.match(cards[0].description, /påminnelse dagen innan/);
  assert.ok(cards.every((card) => card.preview));
});

test("waits for the app before it defines anything", async () => {
  const { first, registry, context, startApp } = open();
  await new Promise((resolve) => setTimeout(resolve));
  assert.equal(first.size, 0);
  assert.equal(context.window.customCards, undefined);

  await startApp();
  // In the registry and on the HTMLElement of the app, not those before it.
  assert.equal(first.size, 0);
  assert.equal(registry.size, 2);
  for (const element of registry.values()) assert.ok(element.prototype instanceof FakeElement);
  assert.equal(context.window.customCards.length, 2);
});

test("shows a tile per container, the soonest first, with its picture", async () => {
  const { html } = await render();
  assert.deepEqual(tiles(html()), [SV.first, SV.food, SV.residual, SV.second, SV.tank, SV.garden, SV.septic]);
  const text = textOf(html());
  assert.match(text, /Exempelvägen 12 A/);
  assert.match(text, /Exempelby, Varbergs kommun · Vivab Waste Pickups/);
  // The address is not repeated in every name, and the container moves below it.
  assert.match(text, /Slamtömning Sluten tank 4 kbm 15–21 mars 2027 · v\. 11 Om 3 månader/);
  assert.match(text, /Matavfall Kärl 140 liter Ons 23 dec\. Imorgon/);
  // What goes in a four-compartment bin is told below it.
  assert.match(text, /Fyrfackskärl 1 Kärl 370 liter Matavfall, Restavfall, Tidningar, Färgat glas Ons 23 dec\. Imorgon/);
  assert.ok(html().includes(`src="/vivab_waste_pickups/images/bin-brown.svg?v=${VERSION}"`));
  assert.ok(html().includes(`src="/vivab_waste_pickups/images/closed-tank.svg?v=${VERSION}"`));
});

test("reminds the evening before to put the bins out", async () => {
  const text = textOf((await render()).html());
  assert.match(text, /Imorgon: Fyrfackskärl 1, Matavfall och Restavfall/);
  assert.match(text, /Ställ ut kärlen ikväll, med hjulen mot vägen: de ska stå framme senast kl\. 06\.00\./);
  assert.doesNotMatch(text, /locket/);
});

test("reminds on the day, with advice until six in the morning", async () => {
  const early = textOf((await render({ now: "2026-12-23T05:30:00+01:00" })).html());
  assert.match(early, /Idag: Fyrfackskärl 1, Matavfall och Restavfall Ställ ut kärlen nu/);
  const late = textOf((await render({ now: "2026-12-23T07:00:00+01:00" })).html());
  assert.match(late, /Idag: Fyrfackskärl 1, Matavfall och Restavfall/);
  assert.doesNotMatch(late, /Ställ ut/);
  assert.doesNotMatch(late, /Imorgon:/);
});

test("asks for a free lid before a tank is emptied", async () => {
  const text = textOf((await render({ language: "en", now: "2027-03-14T18:00:00+01:00" })).html());
  assert.match(text, /Tomorrow: Sludge emptying Make sure the lid is free and easy to reach from the first day\./);
  assert.doesNotMatch(text, /Put the bins out/);
});

test("reminds as many days ahead as the integration is set to", async () => {
  const remind = (days) => (data) => {
    data.states["binary_sensor.exempelvagen_12_a_pickup_soon"].attributes.advance_days = days;
  };
  const at = async (days, now) =>
    textOf((await render({ language: "en", now, change: remind(days), config: { layout: "none", upcoming: 0 } })).html());
  const twoDaysBefore = "2026-12-21T18:00:00+01:00";
  assert.match(await at(2, twoDaysBefore), /In 2 days: Food waste, Four-compartment bin 1, and Residual waste Wed, Dec 23/);
  assert.doesNotMatch(await at(2, twoDaysBefore), /Put the bins out/);
  assert.doesNotMatch(await at(1, twoDaysBefore), /Food waste/);
  // A reminder per day, the soonest first.
  assert.match(await at(14, "2027-03-11T18:00:00+01:00"), /In 4 days: Sludge emptying .* In 13 days: Garden waste Wed, Mar 24/);
  // With 0 days there is only a reminder on the day itself.
  assert.doesNotMatch(await at(0, "2026-12-22T18:00:00+01:00"), /Food waste/);
  assert.match(await at(0, "2026-12-23T05:00:00+01:00"), /Today: Food waste/);
});

test("shows a window of days that has begun", async () => {
  const { html } = await render({ language: "en", now: "2027-03-17T10:00:00+01:00" });
  const text = textOf(html());
  assert.match(text, /This week: Sludge emptying Emptied on any day up to and including Sun, Mar 21\./);
  assert.match(text, /Sludge emptying Sluten tank 4 kbm Mar 15 – 21 · week 11 Now/);
  // The window comes first: it is on now.
  assert.equal(tiles(html())[0], EN.tank);
});

test("counts down in days, then weeks, then months", async () => {
  const text = textOf((await render({ language: "en" })).html());
  assert.match(text, /Wed, Dec 23 Tomorrow/);
  assert.match(text, /Clear glass Thu, Jan 14, 2027 In 3 weeks/);
  assert.match(text, /Mar 15 – 21, 2027 · week 11 In 3 months/);
  assert.match(text, /Sep 27 – Oct 3, 2027 · week 39 In 9 months/);
  const later = textOf((await render({ language: "en", now: "2027-03-14T18:00:00+01:00" })).html());
  assert.match(later, /Garden waste Kärl 240 liter Wed, Mar 24 In 10 days/);
});

test("counts the days where Home Assistant is", async () => {
  const now = "2026-12-22T23:30:00Z";
  assert.match(textOf((await render({ now })).html()), /Idag: Fyrfackskärl 1/);
  assert.match(textOf((await render({ now, timeZone: "America/New_York" })).html()), /Imorgon: Fyrfackskärl 1/);
});

test("lists the coming days, as many as asked for", async () => {
  const two = (await render({ config: { upcoming: 2 } })).html();
  assert.equal(two.match(/class="upcoming-day"/g).length, 2);
  const text = textOf((await render({ now: "2027-03-14T18:00:00+01:00", config: { upcoming: 4 } })).html());
  assert.match(text, /Slamtömning t\.o\.m\. sön 21 mars Imorgon/);
  assert.match(text, /Kommande hämtningar/);
  assert.match(textOf(two), /ONS 23 DEC Fyrfackskärl 1 Matavfall Restavfall Imorgon/i);
  assert.doesNotMatch((await render({ config: { upcoming: 0 } })).html(), /class="upcoming-day"/);
});

test("says which dates are preliminary", async () => {
  const { html } = await render();
  const text = textOf(html());
  // Vivab has told the date of the second bin, but not yet the one after of the others.
  assert.match(text, /tors 14 jan Fyrfackskärl 1 preliminärt Matavfall preliminärt Restavfall preliminärt Fyrfackskärl 2 Om 3 veckor/i);
  const { root, html: calendar } = await render({ language: "en", config: { show_calendar: true, upcoming: 0 } });
  click(root, { month: "1" });
  const day = calendar().match(/<button[^>]*data-day="2027-01-14"[^]*?<\/button>/)[0];
  assert.equal(day.match(/class="dot preliminary"/g).length, 3);
  assert.equal(day.match(/class="dot"/g).length, 1);
});

test("hides containers, and shows them as a list or not at all", async () => {
  const hidden = (await render({ config: { hide: [SV.tank] } })).html();
  assert.ok(!hidden.includes(SV.tank));
  assert.doesNotMatch(textOf(hidden), /Sluten tank/);

  const list = (await render({ config: { layout: "list" } })).html();
  assert.equal(list.match(/class="row"/g).length, 7);
  assert.equal(tiles(list).length, 0);

  const none = (await render({ config: { layout: "none", show_banner: false, show_header: false } })).html();
  assert.doesNotMatch(none, /class="(tile|row|banner|header)/);
  assert.match(none, /class="upcoming-day"/);
});

test("browses the month calendar and shows a day", async () => {
  const { root, html } = await render({ language: "en", config: { show_calendar: true, upcoming: 0 } });
  assert.match(textOf(html()), /December 2026/);
  // English weeks start on Sunday, like in the rest of Home Assistant.
  assert.match(textOf(html()), /December 2026 › S M T W T F S 29 30 1/);
  assert.match(html(), /class="day today"[^>]*data-day="2026-12-22"/);

  for (let month = 0; month < 3; month += 1) click(root, { month: "1" });
  assert.match(textOf(html()), /March 2027/);
  for (const day of ["2027-03-15", "2027-03-18", "2027-03-21"]) {
    assert.match(html(), new RegExp(`class="day window"[^>]*data-day="${day}"`));
  }
  assert.doesNotMatch(html(), /class="day window"[^>]*data-day="2027-03-22"/);

  click(root, { day: "2027-03-16" });
  assert.match(textOf(html()), /Tuesday, March 16 Sludge emptying Mar 15 – 21, 2027/);
  click(root, { day: "2027-03-16" });
  assert.doesNotMatch(html(), /class="day-details"/);
  click(root, { day: "2027-03-23" });
  assert.match(textOf(html()), /Nothing is collected on this day\./);

  click(root, { month: "-1" }, {});
  assert.match(textOf(html()), /February 2027/);
});

test("starts the weeks on the day the user chose", async () => {
  const sv = textOf((await render({ config: { show_calendar: true } })).html());
  assert.match(sv, /December 2026 › M T O T F L S 30 1 2/);
  const monday = textOf(
    (await render({ language: "en", firstWeekday: "monday", config: { show_calendar: true } })).html()
  );
  assert.match(monday, /December 2026 › M T W T F S S 30 1 2/);
});

test("opens the details of a container on a tap", async () => {
  const { card, root } = await render();
  click(root, {}, { entity: SV.second });
  assert.equal(card.events.length, 1);
  assert.equal(card.events[0].type, "hass-more-info");
  assert.deepEqual({ ...card.events[0].detail }, { entityId: SV.second });
  assert.equal(card.events[0].composed, true);
});

test("draws again only when something it shows changes", async () => {
  const { card, root } = await render();
  assert.equal(root.renders, 1);
  card.hass = makeHass("sv");
  assert.equal(root.renders, 1);
  card.hass = makeHass("sv", {
    change: (data) => {
      data.states["binary_sensor.exempelvagen_12_a_hamtning_idag"].state = "on";
    },
  });
  assert.equal(root.renders, 1);
  card.hass = makeHass("sv", {
    change: (data) => {
      data.states[SV.second].attributes.pickups.shift();
    },
  });
  assert.equal(root.renders, 2);
});

test("escapes the names it shows", async () => {
  const text = (await render({
    change: (data) => {
      data.states[SV.food].attributes.friendly_name = 'Exempelvägen 12 A <img src=x onerror="alert(1)">';
    },
  })).html();
  assert.ok(!text.includes("<img src=x"));
  assert.ok(text.includes("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;"));
});

test("says when no address is set up, or a sensor is unavailable", async () => {
  const empty = (await render({ hass: { states: {}, entities: {}, devices: {}, language: "en" } })).html();
  assert.match(textOf(empty), /No address from Vivab Waste Pickups was found/);

  const text = textOf(
    (await render({
      change: (data) => {
        data.states[SV.second].state = "unavailable";
        data.states[SV.second].attributes = { ...data.states[SV.second].attributes, pickups: [] };
      },
    })).html()
  );
  assert.match(text, /Fyrfackskärl 2 Kärl 370 liter [^.]* Ej tillgänglig/);
});

test("falls back to English in other languages", async () => {
  const text = textOf((await render({ hass: { ...makeHass("en"), language: "de", locale: { language: "de" } } })).html());
  assert.match(text, /Tomorrow: Food waste, Four-compartment bin 1 und Residual waste/);
});

test("shows the address the card is set to", async () => {
  const hass = makeHass("sv", {
    change: (data) => {
      data.devices.address.name_by_user = "Sommarstugan";
    },
  });
  const { registry } = await load();
  const card = new (registry.get("vivab-waste-pickups-card"))();
  assert.deepEqual({ ...registry.get("vivab-waste-pickups-card").getStubConfig(hass) }, { device_id: "address" });
  card.setConfig({ device_id: "address", title: "Hemma" });
  card.hass = hass;
  assert.match(textOf(card.shadowRoot.innerHTML), /Hemma Exempelby/);
  card.setConfig({ device_id: "address" });
  assert.match(textOf(card.shadowRoot.innerHTML), /Sommarstugan Exempelby/);
  assert.ok(card.getCardSize() >= 2);
  assert.deepEqual({ ...card.getGridOptions() }, { columns: 12, min_columns: 6 });
});

test("shows one container on the bin card", async () => {
  const { html, registry } = await render({ type: "vivab-waste-pickups-bin-card", config: { entity: SV.tank } });
  assert.match(textOf(html()), /Slamtömning 15–21 mars 2027 · v\. 11 Om 3 månader/);
  assert.ok(html().includes("closed-tank.svg"));
  assert.deepEqual(
    { ...registry.get("vivab-waste-pickups-bin-card").getStubConfig(makeHass("sv")) },
    { entity: SV.first }
  );

  const named = await render({ type: "vivab-waste-pickups-bin-card", config: { entity: SV.food, name: "Bruna" } });
  assert.match(textOf(named.html()), /Bruna Ons 23 dec\. Imorgon/);

  const none = await render({ type: "vivab-waste-pickups-bin-card", config: {} });
  assert.match(textOf(none.html()), /Välj ett kärl/);
});

// The labels of a form, as Home Assistant asks for them.
const labels = (form) => Object.fromEntries(form.schema.map((item) => [item.name, form.computeLabel(item)]));

test("the settings of the card are a form of Home Assistant", async () => {
  const { registry } = await load({ pageLanguage: "sv" });
  const Card = registry.get("vivab-waste-pickups-card");
  assert.equal(Card.getConfigElement, undefined);
  const form = Card.getConfigForm();
  assert.deepEqual(labels(form), {
    device_id: "Adress",
    title: "Rubrik (tom för adressen)",
    show_header: "Visa adressen överst",
    show_banner: "Visa påminnelser",
    layout: "Kärl (tomt för rutor)",
    upcoming: "Datum i listan (0 döljer den)",
    show_calendar: "Visa en månadskalender",
    hide: "Kärl att dölja",
  });
  assert.match(form.computeHelper(form.schema[0]), /Adressen att visa/);
  assert.equal(form.computeHelper(form.schema[1]), undefined);
  // The form shows what the card does without the setting.
  const card = new Card();
  card.setConfig({});
  for (const item of form.schema) {
    if ("default" in item) assert.equal(item.default, card._config[item.name], item.name);
    else assert.ok(!card._config[item.name].length, item.name);
  }
});

test("the settings of the bin card are a container and a name", async () => {
  const { registry } = await load({ pageLanguage: "en" });
  const form = registry.get("vivab-waste-pickups-bin-card").getConfigForm();
  assert.deepEqual(labels(form), {
    entity: "Container",
    name: "Name (empty for the name of the entity)",
  });
});

test("follows the language of the page when it is set after the card has loaded", async () => {
  const { registry, context } = await load({ pageLanguage: "" });
  const [card] = context.window.customCards;
  assert.match(card.description, /empties the bins/);
  context.document.documentElement.lang = "sv";
  assert.match(card.description, /tömmer kärl/);
  assert.equal(labels(registry.get("vivab-waste-pickups-card").getConfigForm()).device_id, "Adress");
});
