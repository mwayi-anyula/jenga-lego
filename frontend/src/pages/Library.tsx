import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { Search, SlidersHorizontal, X, ArrowDownUp } from "lucide-react";
import { api } from "../lib/api";
import { useI18n, type MessageKey } from "../i18n";
import type { Facets, Paged, SetSummary } from "../lib/types";
import { BUILD_STATUSES, OWNERSHIPS } from "../lib/types";
import { EmptyState, ErrorState, Loading, PageHeader, Modal } from "../components/ui";
import { SetCard, SetGrid } from "../components/SetCard";
import { errorMessage } from "../lib/errors";

const SORTS = ["name", "number", "year", "age", "pieces", "added", "theme"] as const;
const AGE_PRESETS: [number | null, number | null, string][] = [
  [null, 5, "≤5"], [6, 8, "6–8"], [9, 12, "9–12"], [13, 17, "13–17"], [18, null, "18+"],
];
const ARRAY_KEYS = ["brand", "theme", "subtheme", "category", "ownership", "build_status"];
const SCALAR_KEYS = ["q", "age_min", "age_max", "pieces_min", "pieces_max", "year_min", "year_max", "has_manuals", "sort", "order"];

function useDebounced<T>(value: T, ms = 300) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return v;
}

export function SetBrowser({ fixed = {}, title, subtitle, emptyText }: { fixed?: Record<string, string | string[]>; title: string; subtitle?: string; emptyText?: string }) {
  const { t, f } = useI18n();
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState(params.get("q") ?? "");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const debounced = useDebounced(search);

  useEffect(() => {
    const cur = params.get("q") ?? "";
    if (debounced !== cur) {
      const next = new URLSearchParams(params);
      if (debounced) next.set("q", debounced);
      else next.delete("q");
      setParams(next, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  const query = useMemo(() => {
    const q: Record<string, string | string[]> = {};
    for (const k of SCALAR_KEYS) {
      const v = params.get(k);
      if (v) q[k] = v;
    }
    for (const k of ARRAY_KEYS) {
      const v = params.getAll(k);
      if (v.length) q[k] = v;
    }
    return { ...q, ...fixed };
  }, [params, fixed]);

  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api<Facets>("/facets"), staleTime: 60_000 });
  const list = useInfiniteQuery({
    queryKey: ["sets", query],
    queryFn: ({ pageParam }) => api<Paged<SetSummary>>("/sets", { query: { ...query, page: pageParam, page_size: 48 } }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page < last.pages ? last.page + 1 : undefined),
  });

  const set = (key: string, value: string | string[] | null) => {
    const next = new URLSearchParams(params);
    next.delete(key);
    if (Array.isArray(value)) value.forEach((v) => next.append(key, v));
    else if (value !== null && value !== "") next.set(key, value);
    setParams(next, { replace: true });
  };
  const toggle = (key: string, value: string) => {
    const cur = params.getAll(key);
    set(key, cur.includes(value) ? cur.filter((v) => v !== value) : [...cur, value]);
  };
  const activeCount = [...ARRAY_KEYS.map((k) => params.getAll(k).length), ...["age_min", "age_max", "pieces_min", "pieces_max", "year_min", "year_max", "has_manuals"].map((k) => (params.get(k) ? 1 : 0))].reduce((a, b) => a + b, 0);
  const clearAll = () => {
    setSearch("");
    const next = new URLSearchParams();
    if (params.get("sort")) next.set("sort", params.get("sort")!);
    if (params.get("order")) next.set("order", params.get("order")!);
    setParams(next, { replace: true });
  };

  const total = list.data?.pages[0]?.total ?? 0;
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const sort = params.get("sort") ?? "name";
  const order = params.get("order") ?? "asc";
  const selectedThemes = params.getAll("theme");
  const subthemes = (facets.data?.themes ?? []).filter((th) => selectedThemes.length === 0 || selectedThemes.includes(th.name)).flatMap((th) => th.subthemes);

  const filterPanel = (
    <div className="space-y-6">
      {(facets.data?.brands ?? []).length > 1 && (
        <div>
          <p className="label">{t("set.brand")}</p>
          <div className="flex flex-wrap gap-2">
            {facets.data!.brands.map((b) => (
              <button key={b.name} className={`chip ${params.getAll("brand").includes(b.name) ? "chip-active" : ""}`} onClick={() => toggle("brand", b.name)}>
                {b.name} <span className="opacity-60">{b.count}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      <div>
        <p className="label">{t("common.theme")}</p>
        <div className="flex flex-wrap gap-2">
          {(facets.data?.themes ?? []).filter((th) => th.name).map((th) => (
            <button key={th.name} className={`chip ${selectedThemes.includes(th.name) ? "chip-active" : ""}`} onClick={() => toggle("theme", th.name)}>
              {th.name} <span className="opacity-60">{th.count}</span>
            </button>
          ))}
        </div>
      </div>
      {subthemes.length > 0 && (
        <div>
          <p className="label">{t("common.subtheme")}</p>
          <div className="flex flex-wrap gap-2">
            {[...new Map(subthemes.map((s) => [s.name, s])).values()].map((s) => (
              <button key={s.name} className={`chip ${params.getAll("subtheme").includes(s.name) ? "chip-active" : ""}`} onClick={() => toggle("subtheme", s.name)}>
                {s.name}
              </button>
            ))}
          </div>
        </div>
      )}
      {(facets.data?.categories ?? []).length > 0 && (
        <div>
          <p className="label">{t("lib.filter.category")}</p>
          <div className="flex flex-wrap gap-2">
            {facets.data!.categories.map((c) => (
              <button key={c.slug} className={`chip ${params.getAll("category").includes(c.slug) ? "chip-active" : ""}`} onClick={() => toggle("category", c.slug)}>
                {c.name} <span className="opacity-60">{c.count}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      <div>
        <p className="label">{t("lib.filter.ageRange")}</p>
        <div className="mb-2 flex flex-wrap gap-2">
          {AGE_PRESETS.map(([lo, hi, label]) => {
            const active = (params.get("age_min") ?? "") === (lo?.toString() ?? "") && (params.get("age_max") ?? "") === (hi?.toString() ?? "");
            return (
              <button
                key={label}
                className={`chip ${active ? "chip-active" : ""}`}
                onClick={() => {
                  const next = new URLSearchParams(params);
                  next.delete("age_min");
                  next.delete("age_max");
                  if (!active) {
                    if (lo !== null) next.set("age_min", String(lo));
                    if (hi !== null) next.set("age_max", String(hi));
                  }
                  setParams(next, { replace: true });
                }}
              >
                {label}
              </button>
            );
          })}
        </div>
        <RangeInputs minKey="age_min" maxKey="age_max" params={params} set={set} />
      </div>
      <div>
        <p className="label">{t("lib.filter.pieces")}</p>
        <RangeInputs minKey="pieces_min" maxKey="pieces_max" params={params} set={set} placeholder={facets.data?.pieces_range} />
      </div>
      <div>
        <p className="label">{t("lib.filter.year")}</p>
        <RangeInputs minKey="year_min" maxKey="year_max" params={params} set={set} placeholder={facets.data?.year_range} fromTo />
      </div>
      {!fixed.ownership && (
        <div>
          <p className="label">{t("lib.filter.ownership")}</p>
          <div className="flex flex-wrap gap-2">
            {OWNERSHIPS.map((o) => (
              <button key={o} className={`chip ${params.getAll("ownership").includes(o) ? "chip-active" : ""}`} onClick={() => toggle("ownership", o)}>
                {t(`own.${o}` as MessageKey)}
              </button>
            ))}
          </div>
        </div>
      )}
      <div>
        <p className="label">{t("lib.filter.build")}</p>
        <div className="flex flex-wrap gap-2">
          {BUILD_STATUSES.map((b) => (
            <button key={b} className={`chip ${params.getAll("build_status").includes(b) ? "chip-active" : ""}`} onClick={() => toggle("build_status", b)}>
              {t(`build.${b}` as MessageKey)}
            </button>
          ))}
        </div>
      </div>
      <div>
        <p className="label">{t("lib.filter.manuals")}</p>
        <div className="flex flex-wrap gap-2">
          {[["true", "lib.filter.withManuals"], ["false", "lib.filter.withoutManuals"]].map(([v, k]) => (
            <button key={v} className={`chip ${params.get("has_manuals") === v ? "chip-active" : ""}`} onClick={() => set("has_manuals", params.get("has_manuals") === v ? null : v)}>
              {t(k as MessageKey)}
            </button>
          ))}
        </div>
      </div>
      {activeCount > 0 && (
        <button className="btn-ghost w-full" onClick={clearAll}>
          <X className="h-4 w-4" /> {t("lib.clearFilters")}
        </button>
      )}
    </div>
  );

  return (
    <div>
      <PageHeader title={title} subtitle={subtitle} />
      <div className="sticky top-14 z-20 -mx-4 mb-4 flex flex-wrap items-center gap-2 bg-neutral-50/90 px-4 py-2 backdrop-blur dark:bg-neutral-950/90 md:top-0 md:mx-0 md:px-0">
        <div className="relative min-w-0 flex-1 basis-64">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-400" />
          <input className="input pl-9" type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t("lib.searchPlaceholder")} aria-label={t("common.search")} />
        </div>
        <button className="btn-secondary lg:hidden" onClick={() => setFiltersOpen(true)}>
          <SlidersHorizontal className="h-4 w-4" /> {t("lib.filters")}
          {activeCount > 0 && <span className="rounded-full bg-brand-600 px-1.5 text-xs text-white">{activeCount}</span>}
        </button>
        <div className="flex items-center gap-1">
          <select className="input w-auto" value={sort} onChange={(e) => set("sort", e.target.value)} aria-label={t("lib.sort")}>
            {SORTS.map((s) => (
              <option key={s} value={s}>
                {t(`lib.sort.${s}` as MessageKey)}
              </option>
            ))}
          </select>
          <button className="icon-btn border border-neutral-200 dark:border-neutral-700" onClick={() => set("order", order === "asc" ? "desc" : "asc")} aria-label={t(order === "asc" ? "lib.order.asc" : "lib.order.desc")} title={t(order === "asc" ? "lib.order.asc" : "lib.order.desc")}>
            <ArrowDownUp className={`h-4 w-4 transition-transform ${order === "desc" ? "rotate-180" : ""}`} />
          </button>
        </div>
      </div>

      <div className="flex gap-6">
        <aside className="hidden w-72 shrink-0 lg:block">
          <div className="card sticky top-20 max-h-[calc(100vh-6rem)] overflow-y-auto p-4">{filterPanel}</div>
        </aside>
        <div className="min-w-0 flex-1">
          <div className="mb-3 flex items-center justify-between text-sm text-neutral-500">
            <span>{t("common.results", { count: f.number(total) })}</span>
            {activeCount > 0 && (
              <button className="inline-flex min-h-11 items-center gap-1 font-medium text-brand-600 hover:underline" onClick={clearAll}>
                <X className="h-4 w-4" /> {t("lib.clearFilters")}
              </button>
            )}
          </div>
          {list.isLoading ? (
            <Loading />
          ) : list.error ? (
            <ErrorState error={errorMessage(list.error, t)} onRetry={() => list.refetch()} />
          ) : items.length === 0 ? (
            <EmptyState text={activeCount > 0 || params.get("q") ? t("lib.empty") : emptyText ?? t("lib.emptyLibrary")} />
          ) : (
            <>
              <SetGrid>
                {items.map((s) => (
                  <SetCard key={s.id} s={s} />
                ))}
              </SetGrid>
              {list.hasNextPage && (
                <div className="mt-6 flex justify-center">
                  <button className="btn-secondary" onClick={() => list.fetchNextPage()} disabled={list.isFetchingNextPage}>
                    {t("common.loadMore")}
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      <Modal open={filtersOpen} onClose={() => setFiltersOpen(false)} title={t("lib.filters")} footer={<button className="btn-primary w-full" onClick={() => setFiltersOpen(false)}>{t("lib.filter.apply")} ({f.number(total)})</button>}>
        {filterPanel}
      </Modal>
    </div>
  );
}

function RangeInputs({ minKey, maxKey, params, set, placeholder, fromTo }: { minKey: string; maxKey: string; params: URLSearchParams; set: (k: string, v: string | null) => void; placeholder?: [number | null, number | null]; fromTo?: boolean }) {
  const { t } = useI18n();
  const [lo, setLo] = useState(params.get(minKey) ?? "");
  const [hi, setHi] = useState(params.get(maxKey) ?? "");
  useEffect(() => setLo(params.get(minKey) ?? ""), [params, minKey]);
  useEffect(() => setHi(params.get(maxKey) ?? ""), [params, maxKey]);
  return (
    <div className="flex items-center gap-2">
      <input className="input" inputMode="numeric" type="number" min={0} value={lo} placeholder={placeholder?.[0]?.toString() ?? t(fromTo ? "lib.filter.from" : "lib.filter.min")} aria-label={t(fromTo ? "lib.filter.from" : "lib.filter.min")} onChange={(e) => setLo(e.target.value)} onBlur={() => set(minKey, lo || null)} onKeyDown={(e) => e.key === "Enter" && set(minKey, lo || null)} />
      <span className="text-neutral-400">–</span>
      <input className="input" inputMode="numeric" type="number" min={0} value={hi} placeholder={placeholder?.[1]?.toString() ?? t(fromTo ? "lib.filter.to" : "lib.filter.max")} aria-label={t(fromTo ? "lib.filter.to" : "lib.filter.max")} onChange={(e) => setHi(e.target.value)} onBlur={() => set(maxKey, hi || null)} onKeyDown={(e) => e.key === "Enter" && set(maxKey, hi || null)} />
    </div>
  );
}

export default function LibraryPage() {
  const { t } = useI18n();
  return <SetBrowser title={t("lib.title")} />;
}
