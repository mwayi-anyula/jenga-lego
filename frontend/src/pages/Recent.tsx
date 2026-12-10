import { useQuery, useQueryClient } from "@tanstack/react-query";
import { History, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import type { SetSummary } from "../lib/types";
import { EmptyState, ErrorState, Loading, PageHeader } from "../components/ui";
import { SetCard, SetGrid } from "../components/SetCard";
import { errorMessage } from "../lib/errors";

export default function RecentPage() {
  const { t, f } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["recent"], queryFn: () => api<(SetSummary & { viewed_at: string })[]>("/recent", { query: { limit: 100 } }) });
  const clear = async () => {
    await api("/recent", { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["recent"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };
  return (
    <div>
      <PageHeader
        title={t("recent.title")}
        actions={q.data?.length ? <button className="btn-ghost" onClick={clear}><Trash2 className="h-4 w-4" /> {t("recent.clear")}</button> : undefined}
      />
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={errorMessage(q.error, t)} onRetry={() => q.refetch()} />
      ) : !q.data?.length ? (
        <EmptyState icon={<History className="h-7 w-7" />} text={t("recent.empty")} />
      ) : (
        <SetGrid>
          {q.data.map((s) => (
            <SetCard key={s.id} s={s} footer={<p className="text-[11px] text-neutral-500">{f.dateTime(s.viewed_at)}</p>} />
          ))}
        </SetGrid>
      )}
    </div>
  );
}
