import type { Lang } from "./types";

const locales: Record<Lang, string> = { en: "en-US", de: "de-DE" };

export function makeFormatters(lang: Lang) {
  const locale = locales[lang];
  return {
    number: (n: number | null | undefined, opts?: Intl.NumberFormatOptions) =>
      n === null || n === undefined ? "—" : new Intl.NumberFormat(locale, opts).format(n),
    date: (d: string | Date | null | undefined, opts: Intl.DateTimeFormatOptions = { dateStyle: "medium" }) => {
      if (!d) return "—";
      const date = typeof d === "string" ? new Date(/^\d{4}-\d{2}-\d{2}$/.test(d) ? `${d}T00:00:00` : d) : d;
      return isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(locale, opts).format(date);
    },
    dateTime: (d: string | null | undefined) => {
      if (!d) return "—";
      const date = new Date(d);
      return isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(date);
    },
    currency: (n: number | null | undefined, currency?: string) => {
      if (n === null || n === undefined) return "—";
      const cur = (currency || (lang === "de" ? "EUR" : "USD")).toUpperCase();
      try {
        return new Intl.NumberFormat(locale, { style: "currency", currency: cur }).format(n);
      } catch {
        return `${new Intl.NumberFormat(locale, { minimumFractionDigits: 2 }).format(n)} ${cur}`;
      }
    },
    bytes: (n: number | null | undefined) => {
      if (!n && n !== 0) return "—";
      const units = ["B", "KB", "MB", "GB"];
      let v = n;
      let i = 0;
      while (v >= 1024 && i < units.length - 1) {
        v /= 1024;
        i++;
      }
      return `${new Intl.NumberFormat(locale, { maximumFractionDigits: i === 0 ? 0 : 1 }).format(v)} ${units[i]}`;
    },
    duration: (seconds: number) => {
      const h = Math.floor(seconds / 3600);
      const m = Math.floor((seconds % 3600) / 60);
      const s = Math.floor(seconds % 60);
      return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
    },
  };
}

export type Formatters = ReturnType<typeof makeFormatters>;

export function detectLanguage(languages: readonly string[] | undefined): Lang {
  const first = (languages && languages[0]) || "en";
  return first.toLowerCase().startsWith("de") ? "de" : "en";
}
