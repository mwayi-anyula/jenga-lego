import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, XCircle, Loader2, Clock, Copy, Ban, RotateCw } from "lucide-react";
import { api } from "../lib/api";
import { useI18n, type MessageKey } from "../i18n";
import type { ImportItemT, ImportJobT } from "../lib/types";
import { ProgressBar } from "./ui";
import { useToast } from "./Toast";
import { errorMessage } from "../lib/errors";

const ItemIcon = ({ status }: { status: ImportItemT["status"] }) => {
  switch (status) {
    case "done":
      return <CheckCircle2 className="h-4 w-4 text-emerald-600" />;
    case "duplicate":
      return <Copy className="h-4 w-4 text-sky-600" />;
    case "failed":
      return <XCircle className="h-4 w-4 text-red-600" />;
    case "cancelled":
      return <Ban className="h-4 w-4 text-neutral-400" />;
    case "downloading":
      return <Loader2 className="h-4 w-4 animate-spin text-brand-600" />;
    default:
      return <Clock className="h-4 w-4 text-neutral-400" />;
  }
};

export function useImportJobs(limit = 20) {
  return useQuery({
    queryKey: ["imports", limit],
    queryFn: () => api<ImportJobT[]>("/discover/imports", { query: { limit } }),
    refetchInterval: (q) => (q.state.data?.some((j) => j.status === "queued" || j.status === "running") ? 1000 : false),
  });
}

export default function ImportJobs({ limit = 20, emptyText }: { limit?: number; emptyText?: string }) {
  const { t, f } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useImportJobs(limit);
  const act = async (id: number, action: "cancel" | "retry") => {
    try {
      await api(`/discover/imports/${id}/${action}`, { method: "POST" });
      qc.invalidateQueries({ queryKey: ["imports"] });
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const anyActive = !!q.data?.some((j) => j.status === "queued" || j.status === "running");
  const wasActive = useRef(false);
  useEffect(() => {
    // Refresh catalog views once downloads settle.
    if (wasActive.current && !anyActive) {
      for (const key of ["sets", "set", "dashboard", "facets", "categories", "discover-set"]) qc.invalidateQueries({ queryKey: [key] });
    }
    wasActive.current = anyActive;
  }, [anyActive, qc]);
  if (!q.data?.length) return <p className="text-sm text-neutral-500">{emptyText ?? t("disc.noJobs")}</p>;
  return (
    <ul className="space-y-3">
      {q.data.map((j) => {
        const active = j.status === "queued" || j.status === "running";
        const manuals = j.items.filter((i) => i.kind === "manual");
        return (
          <li key={j.id} className="card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-medium">
                  #{j.set_number} <span className="text-sm font-normal text-neutral-500">· {f.dateTime(j.created_at)}</span>
                </p>
                <p className={`text-xs font-medium ${j.status === "failed" ? "text-red-600" : j.status === "completed" ? "text-emerald-600" : "text-neutral-500"}`}>{t(`disc.job.${j.status}` as MessageKey)}</p>
              </div>
              <div className="flex gap-2">
                {j.set_id && !active && (
                  <Link to={`/sets/${j.set_id}`} className="btn-secondary min-h-10">
                    {t("disc.openSet")}
                  </Link>
                )}
                {active && (
                  <button className="btn-ghost min-h-10" onClick={() => act(j.id, "cancel")}>
                    <Ban className="h-4 w-4" /> {t("disc.cancel")}
                  </button>
                )}
                {!active && j.items.some((i) => i.status === "failed" || i.status === "cancelled") && (
                  <button className="btn-secondary min-h-10" onClick={() => act(j.id, "retry")}>
                    <RotateCw className="h-4 w-4" /> {t("disc.retry")}
                  </button>
                )}
              </div>
            </div>
            {j.resolve && active && (
              <p className="mt-3 flex items-center gap-2 text-sm text-neutral-500">
                <Loader2 className="h-4 w-4 animate-spin text-brand-600" /> {t("disc.resolving")}
              </p>
            )}
            {j.error && !manuals.some((i) => i.error) && <p className="mt-2 text-xs text-red-600 dark:text-red-400">{j.error}</p>}
            <ul className="mt-3 space-y-2">
              {manuals.map((i) => (
                <li key={i.id} className="text-sm">
                  <div className="flex items-center gap-2">
                    <ItemIcon status={i.status} />
                    <span className="min-w-0 flex-1 truncate">{i.name}</span>
                    <span className="shrink-0 text-xs text-neutral-500">
                      {i.status === "downloading" && i.bytes_total ? `${f.bytes(i.bytes_done)} / ${f.bytes(i.bytes_total)}` : t(`disc.item.${i.status}` as MessageKey)}
                      {i.attempts > 1 && ` · ${t("disc.attempts", { n: i.attempts })}`}
                    </span>
                  </div>
                  {i.status === "downloading" && <ProgressBar value={i.bytes_total ? i.bytes_done / i.bytes_total : 0} className="mt-1" />}
                  {i.error && i.status !== "done" && i.status !== "duplicate" && <p className="mt-0.5 pl-6 text-xs text-red-600 dark:text-red-400">{i.error}</p>}
                </li>
              ))}
            </ul>
          </li>
        );
      })}
    </ul>
  );
}
