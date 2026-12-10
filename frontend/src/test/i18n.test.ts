import en from "../i18n/en";
import de from "../i18n/de";
import { translate } from "../i18n";
import { detectLanguage, makeFormatters } from "../lib/format";

describe("localization", () => {
  it("German and English have the same keys", () => {
    expect(Object.keys(de).sort()).toEqual(Object.keys(en).sort());
  });

  it("detects German systems and falls back to English", () => {
    expect(detectLanguage(["de-DE", "en"])).toBe("de");
    expect(detectLanguage(["de-AT"])).toBe("de");
    expect(detectLanguage(["en-US"])).toBe("en");
    expect(detectLanguage(["fr-FR", "de"])).toBe("en");
    expect(detectLanguage([])).toBe("en");
  });

  it("interpolates variables", () => {
    expect(translate("en", "common.pieces", { count: 150 })).toBe("150 pieces");
    expect(translate("de", "common.pieces", { count: 150 })).toBe("150 Teile");
  });

  it("formats numbers and dates per language", () => {
    expect(makeFormatters("de").number(1254)).toBe("1.254");
    expect(makeFormatters("en").number(1254)).toBe("1,254");
    expect(makeFormatters("de").date("2023-05-01")).toMatch(/01\.05\.2023|1\. Mai 2023|01\.05\.23/);
    expect(makeFormatters("en").date("2023-05-01")).toMatch(/May 1, 2023/);
    expect(makeFormatters("de").currency(12.5, "EUR")).toMatch(/12,50\s?€/);
  });
});
