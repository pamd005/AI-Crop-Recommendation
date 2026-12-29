// Pure helpers that turn API data into text in the chosen language.
import en from "./i18n/en.js";
import hi from "./i18n/hi.js";
import mr from "./i18n/mr.js";

export const LANGUAGES = { en, hi, mr };
export const CROP_ICONS = {
  soybean: "🫘", cotton: "🧶", wheat: "🌾", chickpea: "🫘",
  pigeon_pea: "🌿", onion: "🧅", maize: "🌽", pearl_millet: "🌾",
};
export const RISK_ICONS = { low: "✔", medium: "⚠", high: "✖" };

export function fill(template, params = {}) {
  return template.replace(/\{(\w+)\}/g, (match, key) => (key in params ? String(params[key]) : match));
}

export const message = (templates, { code, params }) => fill(templates[code] ?? code, params);

export function formatMonthDay(t, monthDay) {
  const [month, day] = monthDay.split("-").map(Number);
  return new Intl.DateTimeFormat(t.locale, { day: "numeric", month: "long", timeZone: "UTC" })
    .format(Date.UTC(2001, month - 1, day));
}

export function suitability(t, crop) {
  const c = crop.components;
  const soil = c.soil_suitability;
  return [
    soil === null ? t.soilUnknown : soil >= 70 ? t.soilGood : t.soilFair,
    c.seasonal_climate >= 80 ? t.tempGood : t.tempFair,
    c.water_availability >= 100 ? t.waterGood : t.waterFair,
  ];
}

export function cropLines(t, crop) {
  const unverified = (field) => (crop.unverified_fields.includes(field) ? ` (${t.unverified})` : "");
  return {
    name: t.crops[crop.crop_id] ?? crop.crop,
    why: suitability(t, crop),
    climate: fill(t.climate, {
      years: crop.climate.years_averaged, days: crop.climate.period_days,
      rain: crop.climate.rainfall_mm, temp: crop.climate.mean_temperature_c,
    }),
    sowing: fill(t.sowing, {
      start: formatMonthDay(t, crop.sowing_window.start), end: formatMonthDay(t, crop.sowing_window.end),
    }) + unverified("sowing_window"),
    water: fill(t.mm, { n: crop.water_need_mm }) + unverified("water_need_mm"),
    duration: fill(t.daysValue, { n: crop.duration_days }) + unverified("typical_duration_days"),
    warnings: crop.warning_codes.map((w) => message(t.warnings, w)),
  };
}

export function weatherSummary(daily) {
  const rain = daily.map((d) => d.rainfall_mm).filter((v) => v !== null);
  const high = daily.map((d) => d.temperature_max_c).filter((v) => v !== null);
  const low = daily.map((d) => d.temperature_min_c).filter((v) => v !== null);
  if (!rain.length || !high.length || !low.length) return null;
  return {
    rain: Math.round(rain.reduce((a, b) => a + b, 0)),
    high: Math.round(Math.max(...high)),
    low: Math.round(Math.min(...low)),
  };
}

export function speechText(t, data) {
  const crops = data.recommendations.map((crop) => {
    const lines = cropLines(t, crop);
    return [`${crop.rank}. ${lines.name}.`, t.risk[crop.risk_level] + ".", ...lines.why, ...lines.warnings].join(" ");
  });
  return [
    t.disclaimer,
    ...(crops.length ? crops : [t.noCrops]),
    t.testingTitle + ".",
    ...data.testing_codes.map((c) => message(t.testing, c)),
  ].join(" ");
}

// Rabi is sown after the monsoon; from March to August farmers plan for Kharif.
export function suggestedSeason(date = new Date()) {
  const month = date.getMonth() + 1;
  return month >= 3 && month <= 8 ? "kharif" : "rabi";
}

export function requestBody({ place, farm }) {
  const body = { district: place.district_key, season: farm.season };
  if (place.latitude !== undefined) {
    body.latitude = place.latitude;
    body.longitude = place.longitude;
  }
  for (const key of ["farm_size_acres", "soil_ph", "available_days"]) {
    if (farm[key] !== undefined && farm[key] !== "") body[key] = Number(farm[key]);
  }
  for (const key of ["soil_type", "irrigation", "sowing_date"]) {
    if (farm[key]) body[key] = farm[key];
  }
  body.water_tested = Boolean(farm.water_tested);
  return body;
}
