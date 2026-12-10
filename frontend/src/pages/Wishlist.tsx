import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Heart, Check } from "lucide-react";
import { api } from "../lib/api";
import { useI18n, type MessageKey } from "../i18n";
import type { WishlistItem } from "../lib/types";
import { EmptyState, ErrorState, Loading, PageHeader } from "../components/ui";
import { SetCard, SetGrid } from "../components/SetCard";
import { useToast } from "../components/Toast";
import { errorMessage } from "../lib/errors";

const SORTS = ["priority", "added", "name", "price"] as const;
const prioColor = ["", "bg-red-600", "bg-orange-500", "bg-amber-500", "bg-sky-500", "bg-neutral-400"];

export default function WishlistPage() {
  const { t, f } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const [sort, setSort] = useState<(typeof SORTS)[number]>("priority");
  const [priority, setPriority] = useState<number[]>([]);
  const [search, setSearch] = useState("");
  const q = useQuery({ queryKey: ["wishlist", sort, priority, search], queryFn: () => api<WishlistItem[]>("/wishlist", { query: { sort, priority, q: search } }) });

  const moveToOwned = async (id: number) => {
    try {
      await api(`/sets/${id}/move-to-owned`, { method: "POST", body: {} });
      qc.invalidateQueries({ queryKey: ["wishlist"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["sets"] });
      toast(t("own.owned"));
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };

  return (
    <div>
      <PageHeader title={t("wish.title")} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <input className="input max-w-xs" type="search" placeholder={t("common.search")} value={search} onChange={(e) => setSearch(e.target.value)} aria-label={t("common.search")} />
        <select className="input w-auto" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} aria-label={t("lib.sort")}>
          {SORTS.map((s) => <option key={s} value={s}>{t(`wish.sort.${s}` as MessageKey)}</option>)}
        </select>
        <div className="flex flex-wrap gap-1">
          {[1, 2, 3, 4, 5].map((p) => (
            <button key={p} className={`chip ${priority.includes(p) ? "chip-active" : ""}`} onClick={() => setPriority((xs) => (xs.includes(p) ? xs.filter((x) => x !== p) : [...xs, p]))}>
              {t(`prio.${p}` as MessageKey)}
            </button>
          ))}
        </div>
      </div>
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={errorMessage(q.error, t)} onRetry={() => q.refetch()} />
      ) : !q.data?.length ? (
        <EmptyState icon={<Heart className="h-7 w-7" />} text={t("wish.empty")} />
      ) : (
        <SetGrid>
          {q.data.map((s) => (
            <SetCard
              key={s.id}
              s={s}
              footer={
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="inline-flex items-center gap-1.5">
                      <span className={`h-2.5 w-2.5 rounded-full ${prioColor[s.collection.wishlist_priority]}`} />
                      {t(`prio.${s.collection.wishlist_priority}` as MessageKey)}
                    </span>
                    {s.collection.target_price != null && <span className="font-medium">{f.currency(s.collection.target_price, s.collection.currency)}</span>}
                  </div>
                  {s.collection.wishlist_notes && <p className="line-clamp-2 text-[11px] text-neutral-500">{s.collection.wishlist_notes}</p>}
                  <button className="btn-secondary min-h-10 w-full px-2 text-xs" onClick={() => moveToOwned(s.id)}>
                    <Check className="h-4 w-4" /> {t("set.moveToOwned")}
                  </button>
                </div>
              }
            />
          ))}
        </SetGrid>
      )}
    </div>
  );
}
