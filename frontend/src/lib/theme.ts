import type { ThemePref } from "./types";

const KEY = "jenga.theme";
let media: MediaQueryList | null = null;
let listener: (() => void) | null = null;

export function applyTheme(pref: ThemePref) {
  try {
    localStorage.setItem(KEY, pref);
  } catch {
    /* ignore */
  }
  const root = document.documentElement;
  const update = () => {
    const dark = pref === "dark" || (pref === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    root.classList.toggle("dark", dark);
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", dark ? "#0a0a0a" : "#d01012");
  };
  if (media && listener) media.removeEventListener("change", listener);
  media = window.matchMedia("(prefers-color-scheme: dark)");
  listener = update;
  media.addEventListener("change", update);
  update();
}

export function storedTheme(): ThemePref {
  try {
    const v = localStorage.getItem(KEY);
    if (v === "light" || v === "dark" || v === "system") return v;
  } catch {
    /* ignore */
  }
  return "system";
}
