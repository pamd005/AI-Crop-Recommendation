import { CROP_ICONS, RISK_ICONS, cropLines, fill, message, weatherSummary } from "./text.js";

function CropCard({ t, crop }) {
  const lines = cropLines(t, crop);
  return (
    <article className="card">
      <div className="crop-head">
        <span className="crop-icon" aria-hidden="true">{CROP_ICONS[crop.crop_id] ?? "🌱"}</span>
        <h3>{crop.rank}. {lines.name}</h3>
      </div>
      <p className={`risk ${crop.risk_level}`}>
        <span aria-hidden="true">{RISK_ICONS[crop.risk_level]} </span>{t.risk[crop.risk_level]}
      </p>
      <p><strong>{fill(t.score, { score: crop.score })}</strong> <span className="badge">{t.provisional}</span></p>
      <h4>{t.why}</h4>
      <ul>{lines.why.map((line) => <li key={line}>{line}</li>)}</ul>
      {lines.warnings.length > 0 && (
        <ul className="warn">{lines.warnings.map((line) => <li key={line}>{line}</li>)}</ul>
      )}
      <dl>
        <dt>💧 {t.waterNeed}</dt><dd>{lines.water}</dd>
        <dt>🗓 {t.duration}</dt><dd>{lines.duration}</dd>
        <dt>₹ {t.cost}</dt><dd>{t.notAvailable}</dd>
        <dt>₹ {t.profit}</dt><dd>{t.notAvailable}</dd>
      </dl>
      <p className="hint">{lines.sowing}</p>
      {crop.crop_id === "onion" && <p className="hint">{t.onionTransplant}</p>}
      <p className="hint">{lines.climate}</p>
    </article>
  );
}

export default function Results({ t, entry, saved }) {
  const { data, forecast, place } = entry;
  const where = [place.name, t.districts[place.district_key]].filter(Boolean).join(", ");
  const weather = forecast && weatherSummary(forecast.daily);
  const count = data.recommendations.length;

  return (
    <>
      <h2>{fill(t.resultsTitle, { place: where })}</h2>
      {saved && (
        <p className="selected">
          {fill(t.savedOn, {
            date: new Intl.DateTimeFormat(t.locale, { dateStyle: "medium", timeStyle: "short" })
              .format(entry.savedAt),
          })}
        </p>
      )}
      <p className="warn">{t.disclaimer}</p>
      <p>{t.riskNote}</p>
      {count === 0 && <p className="error">{t.noCrops}</p>}
      {count > 0 && count < 3 && <p>{fill(t.fewCrops, { n: count })}</p>}
      {data.recommendations.map((crop) => <CropCard key={crop.crop_id} t={t} crop={crop} />)}

      <section className="card advice">
        <h3>{t.testingTitle}</h3>
        <ul>{data.testing_codes.map((c) => <li key={c.code}>{message(t.testing, c)}</li>)}</ul>
      </section>

      <section className="card">
        <h3>{t.weatherTitle}</h3>
        {weather ? (
          <>
            <p>{fill(t.weatherText, weather)}</p>
            <p className="hint">{t.weatherNote} (Open-Meteo)</p>
          </>
        ) : <p className="warn">{t.weatherUnavailable}</p>}
      </section>

      <section className="card">
        <h3>{t.excluded}</h3>
        <ul>
          {data.excluded.map((e) => (
            <li key={e.crop_id}>
              <strong>{t.crops[e.crop_id] ?? e.crop}:</strong>{" "}
              {e.reason_codes.map((r) => message(t.reasons, r)).join(" ")}
            </li>
          ))}
        </ul>
      </section>

      <details className="card">
        <summary>{t.aboutTitle}</summary>
        <ul>{data.note_codes.map((c) => <li key={c.code}>{message(t.notes, c)}</li>)}</ul>
        <ul>{t.assumptions.map((line) => <li key={line}>{line}</li>)}</ul>
        <h4>{t.sourcesTitle}</h4>
        <ul>
          {Object.values(data.sources).map((s) => (
            <li key={s.title} lang="en">
              {s.url?.startsWith("https://")
                ? <a href={s.url} target="_blank" rel="noopener noreferrer">{s.title}</a>
                : s.title}
            </li>
          ))}
        </ul>
        <p className="hint">{t.osm}</p>
      </details>
    </>
  );
}
