import countries from "i18n-iso-countries";
import en from "i18n-iso-countries/langs/en.json";

countries.registerLocale(en);

export const countryName = (code?: string | null) => {
  if (!code) return "Unknown";
  if (code === "Other") return "Other";
  return countries.getName(code, "en", { select: "alias" }) || countries.getName(code, "en") || code;
};

export const flag = (code?: string | null) =>
  code && code.length === 2 ? String.fromCodePoint(...[...code.toUpperCase()].map((c) => 0x1f1a5 + c.charCodeAt(0))) : "🌐";

export const toNumeric = (code: string) => countries.alpha2ToNumeric(code);

export const ALL_COUNTRIES = Object.entries(countries.getNames("en", { select: "official" }))
  .map(([code, name]) => ({ code, name }))
  .sort((a, b) => a.name.localeCompare(b.name));
