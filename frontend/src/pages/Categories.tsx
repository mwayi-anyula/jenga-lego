import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Shapes, Tag, RefreshCw } from "lucide-react";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import { useMe } from "../lib/auth";
import type { CategoryFacet, ThemeFacet } from "../lib/types";
import { EmptyState, ErrorState, Loading, PageHeader, ProgressBar } from "../components/ui";
import { SetImage } from "../components/SetCard";
import { useToast } from "../components/Toast";
import { errorMessage } from "../lib/errors";

interface RefreshState {
  running: boolean;
  done: number;
  total: number;
  updated: number;
  errors: number;
  last_error: string;
}

function FetchAllButton() {
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const state = useQuery({
    queryKey: ["categories-refresh"],
    queryFn: () => api<RefreshState>("/discover/categories-refresh"),
    refetchInterval: (q) => (q.state.data?.running ? 1500 : false),
  });
  const was = useRef(false);
  useEffect(() => {
    const running = !!state.data?.running;
    if (was.current && !running && state.data) {
      toast(t("cat.fetchDone", { count: state.data.updated }));
      if (state.data.errors) toast(state.data.last_error, "error");
      for (const k of ["lego-categories", "categories", "facets", "sets", "set"]) qc.invalidateQueries({ queryKey: [k] });
    }
    was.current = running;
  }, [state.data, qc, t, toast]);
  const start = async () => {
    try {
      const locale = localStorage.getItem("jenga.region") ?? (lang === "de" ? "de-de" : "en-us");
      await api("/discover/categories-refresh", { method: "POST", query: { locale, only_missing: true } });
      state.refetch();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const s = state.data;
  if (s?.running)
    return (
      <div className="w-64">
        <p className="mb-1 text-xs text-neutral-500">{t("cat.fetching", { done: s.done, total: s.total })}</p>
        <ProgressBar value={s.total ? s.done / s.total : 0} />
      </div>
    );
  return (
    <button className="btn-secondary" onClick={start}>
      <RefreshCw className="h-4 w-4" /> {t("cat.fetchAll")}
    </button>
  );
}

export default function CategoriesPage() {
  const { t, f } = useI18n();
  const me = useMe();
  const themes = useQuery({ queryKey: ["categories"], queryFn: () => api<ThemeFacet[]>("/categories") });
  const lego = useQuery({ queryKey: ["lego-categories"], queryFn: () => api<CategoryFacet[]>("/lego-categories") });
  if (themes.isLoading || lego.isLoading) return <Loading />;
  if (themes.error) return <ErrorState error={errorMessage(themes.error, t)} onRetry={() => themes.refetch()} />;
  return (
    <div>
      <PageHeader title={t("cat.title")} actions={me.permissions.import && themes.data?.length ? <FetchAllButton /> : undefined} />
      {!themes.data?.length ? (
        <EmptyState icon={<Shapes className="h-7 w-7" />} text={t("lib.emptyLibrary")} />
      ) : (
        <>
          <section className="mb-10">
            <h2 className="mb-3 text-lg font-semibold">{t("cat.lego")}</h2>
            {!lego.data?.length ? (
              <p className="text-sm text-neutral-500">{t("cat.legoEmpty")}</p>
            ) : (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">
                {lego.data.map((c) => (
                  <Link key={c.slug} to={`/library?category=${encodeURIComponent(c.slug)}`} className="card overflow-hidden transition-shadow hover:shadow-md">
                    <div className="aspect-[4/3] bg-white p-3 dark:bg-neutral-800/40">
                      <SetImage src={c.image ?? null} alt={c.name} className="h-full w-full" />
                    </div>
                    <div className="flex items-center gap-2 p-3">
                      <Tag className="h-4 w-4 shrink-0 text-brand-600" />
                      <span className="min-w-0 flex-1 truncate text-sm font-semibold">{c.name}</span>
                      <span className="text-xs text-neutral-500">{f.number(c.count)}</span>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </section>
          <section>
            <h2 className="mb-3 text-lg font-semibold">{t("cat.themes")}</h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {themes.data.map((th) => (
                <div key={th.name || "_none"} className="card overflow-hidden">
                  <Link to={th.name ? `/library?theme=${encodeURIComponent(th.name)}` : "/library"} className="block">
                    <div className="aspect-[16/9] bg-gradient-to-br from-brand-50 to-white p-4 dark:from-brand-950/30 dark:to-neutral-900">
                      <SetImage src={th.image ?? null} alt={th.name} className="h-full w-full" />
                    </div>
                    <div className="flex items-center justify-between p-4">
                      <h3 className="font-semibold">{th.name || t("cat.noTheme")}</h3>
                      <span className="text-sm text-neutral-500">{t("cat.sets", { count: f.number(th.count) })}</span>
                    </div>
                  </Link>
                  {th.subthemes.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 px-4 pb-4">
                      {th.subthemes.map((s) => (
                        <Link key={s.name} className="chip" to={`/library?theme=${encodeURIComponent(th.name)}&subtheme=${encodeURIComponent(s.name)}`}>
                          {s.name} <span className="opacity-60">{s.count}</span>
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
