export class ApiError extends Error {
  // kind: "network" | "weather" | "input" | "notFound" | "other"
  constructor(kind) {
    super(kind);
    this.kind = kind;
  }
}

async function request(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new ApiError("network");
  }
  if (response.ok) return response.json();
  const kinds = { 502: "weather", 422: "input", 404: "notFound" };
  throw new ApiError(kinds[response.status] ?? "other");
}

export const reverseGeocode = (latitude, longitude, language) =>
  request(`/locations/reverse?latitude=${latitude}&longitude=${longitude}&language=${language}`);
export const lookupPin = (pin, language) => request(`/locations/pincode/${pin}?language=${language}`);
export const searchVillage = (query) => request(`/locations/search?q=${encodeURIComponent(query)}`);
export const getForecast = (district) => request(`/weather/${district}`);
export const getRecommendations = (body) =>
  request("/recommendations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
