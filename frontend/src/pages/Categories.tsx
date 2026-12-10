import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Shapes } from "lucide-react";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import type { ThemeFacet } from "../lib/types";
import { EmptyState, ErrorState, Loading, PageHeader } from "../components/ui";
import { SetImage } from "../components/SetCard";
import { errorMessage } from "../lib/errors";

export default function CategoriesPage() {
  const { t, f } = useI18n();
  const q = useQuery({ queryKey: ["categories"], queryFn: () => api<ThemeFacet[]>("/categories") });
  return (
    <div>
      <PageHeader title={t("cat.title")} />
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={errorMessage(q.error, t)} onRetry={() => q.refetch()} />
      ) : !q.data?.length ? (
        <EmptyState icon={<Shapes className="h-7 w-7" />} text={t("lib.emptyLibrary")} />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {q.data.map((th) => (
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
      )}
    </div>
  );
}
