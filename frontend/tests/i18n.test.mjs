import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import i18n, { setAppLanguage } from "../src/i18n/index.js";
import { getLocalizedName, matchesBilingualQuery } from "../src/i18n/localize.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const i18nDir = path.resolve(__dirname, "../src/i18n");

function readJson(fileName) {
  return JSON.parse(fs.readFileSync(path.join(i18nDir, fileName), "utf8"));
}

function collectLeafKeys(obj, prefix = "") {
  const keys = [];
  for (const [k, v] of Object.entries(obj)) {
    const fullKey = prefix ? `${prefix}.${k}` : k;
    if (v !== null && typeof v === "object" && !Array.isArray(v)) {
      keys.push(...collectLeafKeys(v, fullKey));
    } else {
      keys.push([fullKey, v]);
    }
  }
  return keys;
}

test("ta.json and en.json include all 20 required starter keys from project.md §13", () => {
  const ta = readJson("ta.json");
  const en = readJson("en.json");

  const requiredStarterKeys = [
    "dashboard",
    "prices",
    "compare",
    "calculator",
    "map",
    "crop",
    "district",
    "market",
    "variety",
    "grade",
    "min_price",
    "max_price",
    "modal_price",
    "per_quintal",
    "quantity",
    "transport",
    "expenses",
    "unspecified",
    "no_data",
    "retry",
  ];

  for (const key of requiredStarterKeys) {
    assert.equal(typeof ta[key], "string", `ta.json missing key: ${key}`);
    assert.ok(ta[key].trim().length > 0, `ta.json empty key: ${key}`);
    assert.equal(typeof en[key], "string", `en.json missing key: ${key}`);
    assert.ok(en[key].trim().length > 0, `en.json empty key: ${key}`);
  }
});

test("ta.json and en.json have complete key parity and non-empty values", () => {
  const ta = readJson("ta.json");
  const en = readJson("en.json");

  const taEntries = new Map(collectLeafKeys(ta));
  const enEntries = new Map(collectLeafKeys(en));

  for (const [key, val] of enEntries.entries()) {
    assert.ok(taEntries.has(key), `Missing Tamil translation key: ${key}`);
    assert.equal(typeof val, "string");
    assert.ok(val.trim().length > 0, `Empty English value for key: ${key}`);
  }

  for (const [key, val] of taEntries.entries()) {
    assert.ok(enEntries.has(key), `Missing English translation key: ${key}`);
    assert.equal(typeof val, "string");
    assert.ok(val.trim().length > 0, `Empty Tamil value for key: ${key}`);
  }
});

test("i18n defaults to Tamil and switches cleanly between ta and en", async () => {
  assert.equal(i18n.language, "ta");
  assert.equal(i18n.t("dashboard"), "முகப்பு");

  await setAppLanguage("en");
  assert.equal(i18n.language, "en");
  assert.equal(i18n.t("dashboard"), "Dashboard");

  await setAppLanguage("ta");
  assert.equal(i18n.language, "ta");
  assert.equal(i18n.t("dashboard"), "முகப்பு");
});

test("getLocalizedName translates mapped names, falls back to English when unmapped, and labels nulls as Unspecified", () => {
  assert.equal(getLocalizedName("commodities", "Tomato", "ta"), "தக்காளி");
  assert.equal(getLocalizedName("commodities", "Tomato", "en"), "Tomato");
  assert.equal(getLocalizedName("districts", "Thanjavur", "ta"), "தஞ்சாவூர்");
  assert.equal(getLocalizedName("districts", "Tiruchirappalli", "ta"), "திருச்சி");
  assert.equal(getLocalizedName("grades", "FAQ", "ta"), "சராசரித் தரம்");
  assert.equal(getLocalizedName("grades", "Grade A", "ta"), "முதல் தரம்");

  // Unmapped market / variety / grade must fall back cleanly to English
  assert.equal(
    getLocalizedName("markets", "Unmapped Sample Market", "ta"),
    "Unmapped Sample Market"
  );
  assert.equal(getLocalizedName("varieties", "ADT-43", "ta"), "ADT-43");
  assert.equal(getLocalizedName("grades", "UnmappedGrade", "ta"), "UnmappedGrade");

  // Null/empty returns unspecifiedLabel
  assert.equal(
    getLocalizedName("varieties", null, "ta", "குறிப்பிடப்படாதது"),
    "குறிப்பிடப்படாதது"
  );
  assert.equal(
    getLocalizedName("grades", "", "en", "Unspecified"),
    "Unspecified"
  );
});

test("matchesBilingualQuery matches both Tamil and English crop names", () => {
  assert.equal(matchesBilingualQuery("Tomato", "commodities", "tom"), true);
  assert.equal(matchesBilingualQuery("Tomato", "commodities", "தக்காளி"), true);
  assert.equal(matchesBilingualQuery("Tomato", "commodities", "onion"), false);
  assert.equal(matchesBilingualQuery("Tomato", "commodities", ""), true);
});
