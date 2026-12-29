// Browser storage can be full or blocked; the app keeps working without it.
export function load(key, fallback) {
  try {
    const value = localStorage.getItem(`km.${key}`);
    return value === null ? fallback : JSON.parse(value);
  } catch {
    return fallback;
  }
}

export function save(key, value) {
  try {
    localStorage.setItem(`km.${key}`, JSON.stringify(value));
  } catch {
    // Not saved; the current screen is unaffected.
  }
}

export const MAX_SAVED = 5;
