import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Timer, Trophy, Hammer } from "lucide-react";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import type { BuildListItem } from "../lib/types";
import { EmptyState, ErrorState, Loading, PageHeader, ProgressBar } from "../components/ui";
import { SetCard, SetGrid } from "../components/SetCard";
import { SetBrowser } from "./Library";
import { errorMessage } from "../lib/errors";

const OWNED = { ownership: "owned" };

export function CollectionPage() {
  const { t } = useI18n();
  return <SetBrowser fixed={OWNED} title={t("collection.title")} subtitle={t("collection.subtitle")} emptyText={t("collection.empty")} />;
}

function useBuilds(status: string) {
  return useQuery({ queryKey: ["builds", status], queryFn: () => api<BuildListItem[]>("/builds", { query: { status } }) });
}

export function BuildingPage() {
  const { t, f } = useI18n();
  const q = useBuilds("building");
  return (
    <div>
      <PageHeader title={t("building.title")} />
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={errorMessage(q.error, t)} onRetry={() => q.refetch()} />
      ) : !q.data?.length ? (
        <EmptyState icon={<Hammer className="h-7 w-7" />} text={t("building.empty")} />
      ) : (
        <SetGrid>
          {q.data.map((s) => (
            <SetCard
              key={s.id}
              s={s}
              footer={
                <div className="space-y-2">
                  {s.resume ? (
                    <Link to={`/read/${s.resume.manual_id}?page=${s.resume.page}`} className="btn-primary min-h-10 w-full px-2 text-xs">
                      <BookOpen className="h-4 w-4" /> {t("set.resume", { page: s.resume.page })}
                    </Link>
                  ) : null}
                  {s.resume?.page_count ? <ProgressBar value={s.resume.page / s.resume.page_count} /> : null}
                  {s.sessions.count > 0 && (
                    <p className="flex items-center gap-1 text-[11px] text-neutral-500">
                      <Timer className="h-3 w-3" /> {t("set.sessionTotal", { count: s.sessions.count, time: f.duration(s.sessions.total_seconds) })}
                    </p>
                  )}
                </div>
              }
            />
          ))}
        </SetGrid>
      )}
    </div>
  );
}

export function CompletedPage() {
  const { t, f } = useI18n();
  const q = useBuilds("completed");
  return (
    <div>
      <PageHeader title={t("completed.title")} />
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={errorMessage(q.error, t)} onRetry={() => q.refetch()} />
      ) : !q.data?.length ? (
        <EmptyState icon={<Trophy className="h-7 w-7" />} text={t("completed.empty")} />
      ) : (
        <SetGrid>
          {q.data.map((s) => (
            <SetCard
              key={s.id}
              s={s}
              footer={
                <div className="text-[11px] text-neutral-500">
                  {s.build.completed_on && <p>{t("completed.on", { date: f.date(s.build.completed_on) })}</p>}
                  {s.sessions.count > 0 && <p>{t("set.sessionTotal", { count: s.sessions.count, time: f.duration(s.sessions.total_seconds) })}</p>}
                </div>
              }
            />
          ))}
        </SetGrid>
      )}
    </div>
  );
}
