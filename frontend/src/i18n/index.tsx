import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import en, { type MessageKey } from "./en";
import de from "./de";
import { detectLanguage, makeFormatters, type Formatters } from "../lib/format";
import type { Lang } from "../lib/types";

const dictionaries: Record<Lang, Record<MessageKey, string>> = { en, de };
const STORAGE_KEY = "jenga.lang";

export function translate(lang: Lang, key: MessageKey, vars?: Record<string, string | number>): string {
  let s: string = dictionaries[lang][key] ?? en[key] ?? key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
  return s;
}

export function initialLanguage(): Lang {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === "de" || stored === "en") return stored;
  } catch {
    /* ignore */
  }
  return detectLanguage(typeof navigator !== "undefined" ? navigator.languages ?? [navigator.language] : []);
}

interface I18nValue {
  lang: Lang;
  /** user's explicit choice, or null for automatic */
  setLang: (lang: Lang | null) => void;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
  f: Formatters;
}

const I18nContext = createContext<I18nValue | null>(null);

export function I18nProvider({ children, userLanguage }: { children: ReactNode; userLanguage?: Lang | null }) {
  const [lang, setLangState] = useState<Lang>(() => userLanguage ?? initialLanguage());

  useEffect(() => {
    if (userLanguage) setLangState(userLanguage);
  }, [userLanguage]);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((l: Lang | null) => {
    try {
      if (l) localStorage.setItem(STORAGE_KEY, l);
      else localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* ignore */
    }
    setLangState(l ?? detectLanguage(navigator.languages ?? [navigator.language]));
  }, []);

  const value = useMemo<I18nValue>(
    () => ({ lang, setLang, t: (key, vars) => translate(lang, key, vars), f: makeFormatters(lang) }),
    [lang, setLang],
  );
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n outside provider");
  return ctx;
}

export type { MessageKey };
