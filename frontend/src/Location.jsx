import { useState } from "react";
import { lookupPin, reverseGeocode, searchVillage } from "./api.js";
import { fill } from "./text.js";

const DISTRICT_PATTERNS = {
  pune: /^pune/i, nashik: /^nashik/i, ahilyanagar: /^(ahmednagar|ahmadnagar|ahilyanagar)/i,
  solapur: /^solapur/i, nagpur: /^nagpur/i,
};

export default function Location({ t, lang, onDone }) {
  const [pin, setPin] = useState("");
  const [district, setDistrict] = useState("");
  const [village, setVillage] = useState("");
  const [matches, setMatches] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [found, setFound] = useState(null);

  async function lookup(action) {
    setBusy(true);
    setProblem("");
    setFound(null);
    try {
      const { place } = await action();
      if (place.district_key) setFound(place);
      else setProblem(fill(t.unsupported, { place: place.name ?? place.district ?? place.state ?? "" }));
    } catch (error) {
      setProblem({ notFound: t.notFound, network: t.errorNetwork }[error.kind] ?? t.errorOther);
    } finally {
      setBusy(false);
    }
  }

  function useGps() {
    setProblem("");
    setFound(null);
    if (!navigator.geolocation) {
      setProblem(t.gpsFailed);
      return;
    }
    setBusy(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => lookup(() => reverseGeocode(coords.latitude, coords.longitude, lang)),
      (error) => {
        setBusy(false);
        setProblem(error.code === 1 ? t.gpsDenied : t.gpsFailed);
      },
      { timeout: 15000, maximumAge: 600000 },
    );
  }

  async function findVillage(event) {
    event.preventDefault();
    if (village.trim().length < 2) return;
    setBusy(true);
    setProblem("");
    try {
      const data = await searchVillage(village.trim());
      setMatches(data.results.filter((p) => DISTRICT_PATTERNS[district].test(p.district ?? "")));
    } catch (error) {
      setProblem(error.kind === "network" ? t.errorNetwork : t.errorOther);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className="primary" onClick={useGps} disabled={busy}>📍 {t.useGps}</button>
      <p className="hint">{t.gpsPrivacy}</p>

      <form className="row" onSubmit={(e) => { e.preventDefault(); lookup(() => lookupPin(pin, lang)); }}>
        <label>{t.pinLabel}
          <input inputMode="numeric" pattern="[1-9][0-9]{5}" maxLength={6} required autoComplete="postal-code"
            value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))} />
        </label>
        <button type="submit" disabled={busy}>{t.find}</button>
      </form>

      <fieldset>
        <legend>{t.orChoose}</legend>
        <label>{t.state}
          <select value="MH" disabled><option value="MH">{t.maharashtra}</option></select>
          <span className="hint">{t.stateOnly}</span>
        </label>
        <label>{t.district}
          <select value={district} onChange={(e) => {
            setDistrict(e.target.value);
            setMatches(null);
            setProblem("");
            setFound(e.target.value ? { district_key: e.target.value } : null);
          }}>
            <option value="">{t.choose}</option>
            {Object.entries(t.districts).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
          </select>
        </label>
        {district && (
          <form className="row" onSubmit={findVillage}>
            <label>{t.village}
              <input type="search" maxLength={80} value={village} onChange={(e) => setVillage(e.target.value)} />
            </label>
            <button type="submit" disabled={busy}>{t.search}</button>
          </form>
        )}
        {matches?.length === 0 && <p role="status">{t.noMatch}</p>}
        {matches?.map((place) => (
          <button type="button" key={`${place.latitude},${place.longitude}`}
            onClick={() => { setFound({ ...place, district_key: district }); setMatches(null); }}>
            {place.name}
          </button>
        ))}
      </fieldset>

      <div aria-live="polite">
        {busy && <p>{t.searching}</p>}
        {problem && <p className="error" role="alert">{problem}</p>}
        {found && (
          <p className="selected">
            {fill(t.selected, {
              place: [found.name, t.districts[found.district_key]].filter(Boolean).join(", "),
            })}
          </p>
        )}
      </div>
      <button type="button" className="primary" disabled={!found} onClick={() => onDone(found)}>{t.next}</button>
      <p className="hint">{t.osm}</p>
    </>
  );
}
