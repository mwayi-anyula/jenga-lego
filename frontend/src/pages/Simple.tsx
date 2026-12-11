import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, LayoutGrid, LogOut, Menu, Search, X } from "lucide-react";
import { api } from "../lib/api";
import { useAuth, useMe } from "../lib/auth";
import { useI18n } from "../i18n";
import type { Me, SimpleBooklet } from "../lib/types";
import { SetImage } from "../components/SetCard";
import LanguageSwitch from "../components/LanguageSwitch";
import Avatar from "../components/Avatar";
import { ErrorState, Loading } from "../components/ui";
import { errorMessage } from "../lib/errors";

// Bright brick colours for the booklet badge, picked per set so booklets of one set match.
const BADGE = ["bg-[#d01012]", "bg-[#0055bf]", "bg-[#237841]", "bg-[#f2a900] text-neutral-900", "bg-[#7a3ea1]", "bg-[#e3632b]"];

/**
 * Simple, child-friendly interface: step 1 pick a booklet (big picture tiles, most recently
 * built first), step 2 the PDF opens directly at the saved page.
 */
export default function SimplePage() {
  const { t } = useI18n();
  const me = useMe();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [showTop, setShowTop] = useState(false);
  useEffect(() => {
    const onScroll = () => setShowTop(window.scrollY > 400);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  const toggleSearch = () => {
    if (searchOpen) setQuery("");
    setSearchOpen((v) => !v);
  };
  const q = useQuery({ queryKey: ["simple-booklets"], queryFn: () => api<SimpleBooklet[]>("/simple/booklets"), refetchOnMount: "always" });

  const items = useMemo(() => {
    const all = q.data ?? [];
    const needle = query.trim().toLowerCase();
    if (!needle) return all;
    return all.filter((b) => b.set_name.toLowerCase().includes(needle) || b.set_number.toLowerCase().includes(needle));
  }, [q.data, query]);
  const recent = items.filter((b) => b.last_activity);
  const rest = items.filter((b) => !b.last_activity);
  const total = q.data?.length ?? 0;

  return (
    <div className="min-h-screen bg-gradient-to-b from-amber-50 via-white to-sky-50 dark:from-neutral-950 dark:via-neutral-950 dark:to-neutral-900">
      <header className="sticky top-0 z-20 border-b border-black/5 bg-white/85 backdrop-blur dark:border-white/10 dark:bg-neutral-950/85">
        <div className="flex items-center gap-3 px-4 py-3 sm:px-6">
          <Avatar src={me.avatar} name={me.display_name || me.username} className="h-12 w-12 text-xl" rounded="rounded-2xl" />
          <h1 className="min-w-0 flex-1 text-lg font-bold leading-tight sm:text-2xl">{t("simple.greeting", { name: me.display_name || me.username })}</h1>
          <button
            className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${searchOpen ? "bg-brand-600 text-white" : "bg-neutral-100 text-neutral-700 hover:bg-neutral-200 dark:bg-neutral-800 dark:text-neutral-200"}`}
            onClick={toggleSearch}
            aria-label={t("simple.search")}
            aria-expanded={searchOpen}
          >
            {searchOpen ? <X className="h-6 w-6" /> : <Search className="h-6 w-6" />}
          </button>
          <SimpleMenu />
        </div>
        {searchOpen && (
          <div className="px-4 pb-3 sm:px-6">
            <label className="relative block">
              <Search className="pointer-events-none absolute left-4 top-1/2 h-6 w-6 -translate-y-1/2 text-neutral-400" aria-hidden />
              <input
                autoFocus
                className="w-full rounded-2xl border-2 border-neutral-200 bg-white py-3 pl-14 pr-4 text-lg shadow-sm outline-none focus:border-brand-500 dark:border-neutral-800 dark:bg-neutral-900"
                placeholder={t("simple.search")}
                aria-label={t("simple.search")}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Escape" && toggleSearch()}
              />
            </label>
          </div>
        )}
      </header>

      <main className="px-4 pb-24 pt-5 sm:px-6">
        {q.isLoading ? (
          <Loading />
        ) : q.error ? (
          <ErrorState error={errorMessage(q.error, t)} onRetry={() => q.refetch()} />
        ) : total === 0 ? (
          <p className="mx-auto mt-16 max-w-md text-center text-xl text-neutral-500">{t("simple.empty")}</p>
        ) : items.length === 0 ? (
          <p className="mt-10 text-center text-lg text-neutral-500">{t("simple.noMatch")}</p>
        ) : (
          <div className="space-y-8">
            {recent.length > 0 && <Section title={t("simple.recent")} items={recent} onOpen={(id) => navigate(`/read/${id}`)} showTitle={rest.length > 0} />}
            {rest.length > 0 && <Section title={t("simple.all")} items={rest} onOpen={(id) => navigate(`/read/${id}`)} showTitle={recent.length > 0} />}
          </div>
        )}
      </main>
      {showTop && (
        <button
          className="fixed bottom-5 right-5 z-30 flex h-14 w-14 items-center justify-center rounded-full bg-brand-600 text-white shadow-lg transition hover:bg-brand-700 active:scale-95"
          onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
          aria-label={t("simple.top")}
          title={t("simple.top")}
        >
          <ArrowUp className="h-7 w-7" />
        </button>
      )}
    </div>
  );
}

function Section({ title, items, onOpen, showTitle }: { title: string; items: SimpleBooklet[]; onOpen: (id: number) => void; showTitle: boolean }) {
  return (
    <section>
      {showTitle && <h2 className="mb-3 text-xl font-bold text-neutral-700 dark:text-neutral-200">{title}</h2>}
      <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6">
        {items.map((b) => (
          <li key={b.manual_id}>
            <Tile b={b} onOpen={onOpen} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function Tile({ b, onOpen }: { b: SimpleBooklet; onOpen: (id: number) => void }) {
  const { t } = useI18n();
  const pct = b.page && b.page_count ? Math.min(1, b.page / b.page_count) : 0;
  return (
    <button
      onClick={() => onOpen(b.manual_id)}
      className="group flex h-full w-full flex-col overflow-hidden rounded-3xl border-2 border-transparent bg-white text-left shadow-md transition hover:-translate-y-0.5 hover:shadow-lg focus-visible:border-brand-500 focus-visible:outline-none active:scale-[0.98] dark:bg-neutral-900"
      aria-label={`${b.set_name}${b.booklet_count > 1 ? `, ${t("simple.booklet", { n: b.booklet_number })}` : ""}`}
    >
      <div className="relative aspect-square w-full bg-white p-3">
        <SetImage src={b.image} alt="" className="h-full w-full rounded-2xl" />
        {b.booklet_count > 1 && (
          <span className={`absolute right-2 top-2 rounded-full px-3 py-1 text-sm font-extrabold text-white shadow ${BADGE[b.set_id % BADGE.length]}`}>
            {t("simple.booklet", { n: b.booklet_number })}
          </span>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-2 px-4 pb-4 pt-2">
        <p className="line-clamp-2 text-base font-bold leading-snug sm:text-lg">{b.set_name}</p>
        {b.page ? (
          <div className="mt-auto">
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-neutral-200 dark:bg-neutral-800">
              <div className="h-full rounded-full bg-emerald-500" style={{ width: `${Math.max(4, pct * 100)}%` }} />
            </div>
            <p className="mt-1 text-sm text-neutral-500">{t("simple.page", { page: b.page })}</p>
          </div>
        ) : null}
      </div>
    </button>
  );
}

function SimpleMenu() {
  const { t } = useI18n();
  const me = useMe();
  const { logout } = useAuth();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const saveLang = (lang: "en" | "de") => {
    api<Me>("/auth/me", { method: "PATCH", body: { language: lang } }).then((res) => qc.setQueryData(["me"], res)).catch(() => undefined);
  };
  const fullView = async () => {
    const res = await api<Me>("/auth/me", { method: "PATCH", body: { ui_mode: "full" } });
    qc.setQueryData(["me"], res);
  };

  return (
    <div className="relative" ref={ref}>
      <button className="flex h-12 w-12 items-center justify-center rounded-2xl bg-neutral-100 text-neutral-700 hover:bg-neutral-200 dark:bg-neutral-800 dark:text-neutral-200" onClick={() => setOpen((v) => !v)} aria-label={t("simple.menu")} aria-expanded={open}>
        <Menu className="h-6 w-6" />
      </button>
      {open && (
        <div className="absolute right-0 top-14 z-30 w-64 space-y-1 rounded-2xl border border-black/5 bg-white p-2 shadow-xl dark:border-white/10 dark:bg-neutral-900">
          <div className="px-2 py-2">
            <LanguageSwitch onChange={saveLang} />
          </div>
          {me.role !== "child" && (
            <button className="flex min-h-12 w-full items-center gap-3 rounded-xl px-3 text-left font-medium hover:bg-neutral-100 dark:hover:bg-neutral-800" onClick={fullView}>
              <LayoutGrid className="h-5 w-5" /> {t("simple.fullView")}
            </button>
          )}
          <button className="flex min-h-12 w-full items-center gap-3 rounded-xl px-3 text-left font-medium hover:bg-neutral-100 dark:hover:bg-neutral-800" onClick={logout}>
            <LogOut className="h-5 w-5" /> {t("nav.logout")}
          </button>
        </div>
      )}
    </div>
  );
}
