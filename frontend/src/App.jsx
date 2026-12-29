import { useEffect, useRef, useState } from "react";
import { getForecast, getRecommendations } from "./api.js";
import Location from "./Location.jsx";
import Question, { QUESTIONS, questionTitle } from "./Question.jsx";
import Results from "./Results.jsx";
import { useSpeech } from "./speech.js";
import { MAX_SAVED, load, save } from "./storage.js";
import { LANGUAGES, fill, requestBody, speechText, suggestedSeason } from "./text.js";

const STEPS = ["location", ...QUESTIONS];
const newFarm = () => ({ season: suggestedSeason() });

export default function App() {
  const [lang, setLang] = useState(() => load("lang", null));
  const [prefs, setPrefs] = useState(() => load("prefs", { large: false, contrast: false }));
  const [history, setHistory] = useState(() => load("results", []));
  // screen: home | a step name | loading | error | results
  const [screen, setScreen] = useState("home");
  const [choosing, setChoosing] = useState(false);
  const [place, setPlace] = useState(null);
  const [farm, setFarm] = useState(newFarm);
  const [shown, setShown] = useState(null);
  const [errorKind, setErrorKind] = useState("other");
  const [online, setOnline] = useState(navigator.onLine);
  const request = useRef(0);
  const heading = useRef(null);

  const t = LANGUAGES[lang] ?? LANGUAGES.en;
  const speech = useSpeech(t.locale);

  useEffect(() => {
    document.documentElement.lang = lang ?? "en";
  }, [lang]);
  useEffect(() => {
    document.documentElement.classList.toggle("large", prefs.large);
    document.documentElement.classList.toggle("contrast", prefs.contrast);
    save("prefs", prefs);
  }, [prefs]);
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);
  // Move focus to the new screen's heading so screen readers announce it.
  useEffect(() => {
    speech.stop();
    heading.current?.focus();
    window.scrollTo(0, 0);
  }, [screen]);

  function pickLanguage(code) {
    speech.stop();
    setLang(code);
    save("lang", code);
    setChoosing(false);
  }

  if (!lang || choosing) {
    return (
      <main>
        <section className="card center">
          <img src="/icon.svg" alt="" width="72" height="72" />
          {Object.entries(LANGUAGES).map(([code, words]) => (
            <h1 key={code} lang={code} className="choose-title">{words.chooseLanguage}</h1>
          ))}
          <div className="choices">
            {Object.entries(LANGUAGES).map(([code, words]) => (
              <button type="button" key={code} lang={code} aria-pressed={lang === code}
                onClick={() => pickLanguage(code)}>{words.languageName}</button>
            ))}
          </div>
        </section>
      </main>
    );
  }

  const step = STEPS.indexOf(screen);
  const goNext = () => (step === STEPS.length - 1 ? submit() : setScreen(STEPS[step + 1]));
  const goBack = () => {
    request.current += 1;
    if (step > 0) setScreen(STEPS[step - 1]);
    else if (screen === "loading" || screen === "error") setScreen("season");
    else setScreen("home");
  };

  async function submit() {
    const id = (request.current += 1);
    setScreen("loading");
    try {
      const [data, forecast] = await Promise.all([
        getRecommendations(requestBody({ place, farm })),
        getForecast(place.district_key).catch(() => null),
      ]);
      if (id !== request.current) return;
      const entry = { savedAt: Date.now(), place, forecast, data };
      const updated = [entry, ...history].slice(0, MAX_SAVED);
      setHistory(updated);
      save("results", updated);
      setShown({ entry, saved: false });
      setScreen("results");
    } catch (error) {
      if (id !== request.current) return;
      setErrorKind(error.kind ?? "other");
      setScreen("error");
    }
  }

  function start() {
    setPlace(null);
    setFarm(newFarm());
    setScreen("location");
  }

  const title = {
    home: t.tagline,
    location: t.locationTitle,
    loading: t.getResults,
    error: t.getResults,
    results: t.appName,
  }[screen] ?? questionTitle(t, screen);

  const spoken = () => {
    if (screen === "results") return speechText(t, shown.entry.data);
    const choices = { soil: t.soils, irrigation: t.irrigation, season: t.seasons }[screen];
    return [title + ".", ...Object.values(choices ?? {}).map((c) => c + ".")].join(" ");
  };

  const errorText = {
    network: t.errorNetwork, weather: t.errorWeather, input: t.errorInput,
  }[errorKind] ?? t.errorOther;

  return (
    <>
      <header>
        <span className="brand"><img src="/icon.svg" alt="" width="32" height="32" /> {t.appName}</span>
        <button type="button" onClick={() => { speech.stop(); setChoosing(true); }}>🌐 {t.language}: {t.languageName}</button>
      </header>
      <main>
        <div className="toolbar">
          <button type="button" aria-pressed={prefs.large}
            onClick={() => setPrefs({ ...prefs, large: !prefs.large })}>A+ {t.largeText}</button>
          <button type="button" aria-pressed={prefs.contrast}
            onClick={() => setPrefs({ ...prefs, contrast: !prefs.contrast })}>◐ {t.highContrast}</button>
          <button type="button" disabled={!speech.available}
            onClick={() => (speech.speaking ? speech.stop() : speech.speak(spoken()))}>
            🔊 {speech.speaking ? t.stopReading : t.readAloud}
          </button>
        </div>
        {!speech.available && <p className="hint">{t.noVoice}</p>}
        {!online && <p className="error" role="status">{t.offline}</p>}

        {screen !== "home" && (
          <button type="button" className="back" onClick={screen === "results" ? () => setScreen("home") : goBack}>
            ← {t.back}
          </button>
        )}
        {step >= 0 && <p className="hint">{fill(t.step, { n: step + 1, total: STEPS.length })}</p>}
        <h1 ref={heading} tabIndex={-1}>{title}</h1>

        {screen === "home" && (
          <>
            <p><span className="badge">{t.provisional}</span></p>
            <button type="button" className="primary" onClick={start}>🌱 {t.start}</button>
            {history.length > 0 && (
              <section>
                <h2>{t.previousResults}</h2>
                {history.map((entry) => (
                  <button type="button" key={entry.savedAt}
                    onClick={() => { setShown({ entry, saved: true }); setScreen("results"); }}>
                    {[entry.place.name, t.districts[entry.place.district_key]].filter(Boolean).join(", ")}
                    {" · "}
                    {new Intl.DateTimeFormat(t.locale, { dateStyle: "medium", timeStyle: "short" }).format(entry.savedAt)}
                  </button>
                ))}
              </section>
            )}
          </>
        )}
        {screen === "location" && (
          <Location t={t} lang={lang} onDone={(found) => { setPlace(found); setScreen("land"); }} />
        )}
        {QUESTIONS.includes(screen) && (
          <Question key={screen} t={t} question={screen} farm={farm}
            update={(changes) => setFarm((f) => ({ ...f, ...changes }))} next={goNext} />
        )}
        {screen === "loading" && <p role="status" className="selected">⏳ {t.loading}</p>}
        {screen === "error" && (
          <>
            <p className="error" role="alert">{errorText}</p>
            <button type="button" className="primary" onClick={submit}>{t.retry}</button>
          </>
        )}
        {screen === "results" && (
          <>
            <Results t={t} entry={shown.entry} saved={shown.saved} />
            <button type="button" className="primary" onClick={start}>{t.newSearch}</button>
          </>
        )}
      </main>
    </>
  );
}
