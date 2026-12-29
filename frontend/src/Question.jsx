import { useState } from "react";
import { fill } from "./text.js";

const ACRES = [0.5, 1, 2, 3, 5, 10];

function Choices({ options, value, onPick }) {
  return (
    <div className="choices">
      {options.map(([key, label]) => (
        <button type="button" key={key} aria-pressed={value === key} onClick={() => onPick(key)}>{label}</button>
      ))}
    </div>
  );
}

function Skip({ t, onClick }) {
  return <button type="button" className="skip" onClick={onClick}>{t.skip}</button>;
}

export const QUESTIONS = ["land", "soil", "irrigation", "test", "season"];

export function questionTitle(t, question) {
  return t[`${question}Title`];
}

export default function Question({ t, question, farm, update, next }) {
  const [problem, setProblem] = useState("");
  const answer = (changes) => { update(changes); next(); };

  if (question === "land") {
    return (
      <>
        <Choices value={farm.farm_size_acres} options={ACRES.map((n) => [n, fill(t.acres, { n })])}
          onPick={(n) => answer({ farm_size_acres: n })} />
        <form className="row" onSubmit={(e) => { e.preventDefault(); next(); }}>
          <label>{t.otherAcres}
            <input type="number" min="0.01" step="any" required value={farm.farm_size_acres ?? ""}
              onChange={(e) => update({ farm_size_acres: e.target.value })} />
          </label>
          <button type="submit">{t.next}</button>
        </form>
        <Skip t={t} onClick={() => answer({ farm_size_acres: undefined })} />
      </>
    );
  }
  if (question === "soil") {
    return (
      <>
        <Choices value={farm.soil_type} options={Object.entries(t.soils)} onPick={(v) => answer({ soil_type: v })} />
        <Skip t={t} onClick={() => answer({ soil_type: undefined })} />
      </>
    );
  }
  if (question === "irrigation") {
    return (
      <>
        <Choices value={farm.irrigation} options={Object.entries(t.irrigation)}
          onPick={(v) => answer({ irrigation: v })} />
        <Skip t={t} onClick={() => answer({ irrigation: undefined })} />
      </>
    );
  }
  if (question === "test") {
    return (
      <>
        <Choices value={farm.tested} options={[["yes", t.yes], ["no", t.no]]}
          onPick={(v) => (v === "yes"
            ? update({ tested: v })
            : answer({ tested: v, soil_ph: undefined, water_tested: false }))} />
        {farm.tested === "yes" && (
          <form onSubmit={(e) => {
            e.preventDefault();
            const ph = farm.soil_ph;
            if (ph && !(Number(ph) >= 3 && Number(ph) <= 11)) setProblem(t.phInvalid);
            else next();
          }} noValidate>
            <label>{t.ph}
              <input type="number" inputMode="decimal" min="3" max="11" step="0.1" value={farm.soil_ph ?? ""}
                onChange={(e) => { update({ soil_ph: e.target.value }); setProblem(""); }} />
            </label>
            {farm.irrigation !== "none" && (
              <label className="check">
                <input type="checkbox" checked={Boolean(farm.water_tested)}
                  onChange={(e) => update({ water_tested: e.target.checked })} /> {t.waterTested}
              </label>
            )}
            {problem && <p className="error" role="alert">{problem}</p>}
            <button type="submit" className="primary">{t.next}</button>
          </form>
        )}
        <Skip t={t} onClick={() => answer({ tested: undefined, soil_ph: undefined, water_tested: false })} />
      </>
    );
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); next(); }}>
      <Choices value={farm.season} options={Object.entries(t.seasons)} onPick={(v) => update({ season: v })} />
      <details>
        <summary>{t.moreOptions}</summary>
        <label>{t.sowingDate}
          <input type="date" value={farm.sowing_date ?? ""} onChange={(e) => update({ sowing_date: e.target.value })} />
        </label>
        <label>{t.availableDays}
          <input type="number" min="1" step="1" value={farm.available_days ?? ""}
            onChange={(e) => update({ available_days: e.target.value })} />
        </label>
      </details>
      <button type="submit" className="primary">{t.getResults}</button>
    </form>
  );
}
