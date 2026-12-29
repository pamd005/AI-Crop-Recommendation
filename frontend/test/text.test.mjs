import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { LANGUAGES, cropLines, message, requestBody, suggestedSeason } from "../src/text.js";

const paths = (value, prefix = "") =>
  Object.entries(value).flatMap(([key, child]) =>
    typeof child === "object" ? paths(child, `${prefix}${key}.`) : [[`${prefix}${key}`, child]]);
const placeholders = (text) => (text.match(/\{\w+\}/g) ?? []).sort();

test("Hindi and Marathi cover every English string and placeholder", () => {
  const english = new Map(paths(LANGUAGES.en));
  for (const code of ["hi", "mr"]) {
    const other = new Map(paths(LANGUAGES[code]));
    assert.deepEqual([...other.keys()], [...english.keys()], code);
    for (const [key, text] of other) {
      assert.ok(text, `${code} ${key}`);
      assert.deepEqual(placeholders(text), placeholders(english.get(key)), `${code} ${key}`);
    }
  }
});

test("every message code the backend can send has a translation", () => {
  const source = ["engine.py", "api.py"]
    .map((name) => readFileSync(new URL(`../../krishimitra/${name}`, import.meta.url), "utf8"))
    .join("");
  const codes = [...source.matchAll(/_message\(\s*"(\w+)"/g)].map((m) => m[1]);
  const { reasons, warnings, notes, testing } = LANGUAGES.en;
  const known = { ...reasons, ...warnings, ...notes, ...testing };
  assert.ok(codes.length >= 17);
  for (const code of codes) assert.ok(code in known, code);
  assert.equal(message(LANGUAGES.mr.reasons, { code: "too_short", params: { min: 150, have: 100 } }),
    "किमान 150 दिवस लागतात; तुमच्याकडे 100 दिवस आहेत.");
});

test("unverified values are labelled and unknown soil is stated", () => {
  const crop = {
    crop_id: "pearl_millet", components: { soil_suitability: null, seasonal_climate: 90, water_availability: 60 },
    climate: {}, sowing_window: { start: "06-15", end: "07-15" }, water_need_mm: 450, duration_days: 85,
    unverified_fields: ["sowing_window"], warning_codes: [],
  };
  const lines = cropLines(LANGUAGES.hi, crop);
  assert.equal(lines.name, "बाजरा");
  assert.equal(lines.why[0], LANGUAGES.hi.soilUnknown);
  assert.ok(lines.sowing.includes(LANGUAGES.hi.unverified));
  assert.ok(!lines.water.includes(LANGUAGES.hi.unverified));
});

test("skipped answers are left out of the request", () => {
  const body = requestBody({
    place: { district_key: "pune" },
    farm: { season: "rabi", farm_size_acres: "", soil_type: undefined, soil_ph: "7.2" },
  });
  assert.deepEqual(body, { district: "pune", season: "rabi", soil_ph: 7.2, water_tested: false });
});

test("suggested season follows the calendar", () => {
  assert.equal(suggestedSeason(new Date(2026, 4, 1)), "kharif");
  assert.equal(suggestedSeason(new Date(2026, 11, 29)), "rabi");
});
