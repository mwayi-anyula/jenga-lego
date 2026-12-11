import { useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { BookOpen, Heart, Check, Hammer, Blocks } from "lucide-react";
import type { Ownership, SetSummary } from "../lib/types";
import { useI18n } from "../i18n";
import { api } from "../lib/api";
import { useToast } from "./Toast";
import { errorMessage } from "../lib/errors";

/** One-tap "I own this" checkbox (on cards and the set page). Unchecking makes it not owned. */
export function OwnedCheckbox({ s, className = "" }: { s: Pick<SetSummary, "id" | "name" | "ownership">; className?: string }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const [pending, setPending] = useState<Ownership | null>(null);
  const owned = (pending ?? s.ownership) === "owned";
  const toggle = async () => {
    const next: Ownership = owned ? "not_owned" : "owned";
    setPending(next);
    try {
      await api(`/sets/${s.id}/collection`, { method: "PUT", body: { ownership: next } });
      await qc.invalidateQueries();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    } finally {
      setPending(null);
    }
  };
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={owned}
      aria-label={`${t("own.owned")}: ${s.name}`}
      title={t("own.owned")}
      onClick={toggle}
      disabled={pending !== null}
      className={`flex h-9 w-9 items-center justify-center rounded-xl border-2 shadow-sm transition ${owned ? "border-emerald-600 bg-emerald-600 text-white" : "border-neutral-300 bg-white/90 text-transparent hover:border-emerald-500 hover:text-emerald-500/50 dark:border-neutral-600 dark:bg-neutral-900/90"} ${className}`}
    >
      <Check className="h-5 w-5" strokeWidth={3} />
    </button>
  );
}

/** "LEGO® City" for LEGO sets, "Cobi · Tanks" for other brands. */
export function brandLine(s: Pick<SetSummary, "brand" | "theme">): string {
  if (s.brand && s.brand !== "LEGO") return [s.brand, s.theme].filter(Boolean).join(" · ");
  return s.theme;
}

export function SetImage({ src, alt, className = "" }: { src: string | null; alt: string; className?: string }) {
  if (!src)
    return (
      <div className={`flex items-center justify-center bg-gradient-to-br from-neutral-100 to-neutral-200 text-neutral-400 dark:from-neutral-800 dark:to-neutral-900 dark:text-neutral-600 ${className}`}>
        <Blocks className="h-10 w-10" />
      </div>
    );
  return <img src={src} alt={alt} loading="lazy" decoding="async" className={`object-contain ${className}`} />;
}

export function OwnershipBadge({ s }: { s: Pick<SetSummary, "ownership"> }) {
  const { t } = useI18n();
  if (s.ownership === "owned")
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-600/90 px-2 py-0.5 text-[11px] font-semibold text-white">
        <Check className="h-3 w-3" /> {t("own.owned")}
      </span>
    );
  if (s.ownership === "wishlist")
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-pink-600/90 px-2 py-0.5 text-[11px] font-semibold text-white">
        <Heart className="h-3 w-3" /> {t("own.wishlist")}
      </span>
    );
  return null;
}

const buildColors: Record<string, string> = {
  building: "bg-amber-500/90",
  completed: "bg-sky-600/90",
  partial: "bg-violet-600/90",
  disassembled: "bg-neutral-600/90",
  incomplete: "bg-orange-600/90",
};

export function BuildBadge({ status }: { status: string }) {
  const { t } = useI18n();
  if (status === "not_started") return null;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold text-white ${buildColors[status] ?? "bg-neutral-600"}`}>
      <Hammer className="h-3 w-3" /> {t(`build.${status}` as never)}
    </span>
  );
}

export function SetMeta({ s }: { s: Pick<SetSummary, "set_number" | "age_label" | "pieces" | "year" | "auto_number"> }) {
  const { t, f } = useI18n();
  const parts = [s.age_label, s.auto_number ? null : `#${s.set_number}`, s.pieces != null ? t("common.pieces", { count: f.number(s.pieces) }) : null, s.year].filter(Boolean);
  return <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">{parts.join(" · ")}</p>;
}

export function SetCard({ s, footer }: { s: SetSummary; footer?: React.ReactNode }) {
  return (
    <div className="group card relative flex flex-col overflow-hidden transition-shadow hover:shadow-md">
      <OwnedCheckbox s={s} className="absolute right-2 top-2 z-10" />
      <Link to={`/sets/${s.id}`} className="flex flex-1 flex-col focus:outline-none">
        <div className="relative aspect-[4/3] bg-white p-3 dark:bg-neutral-800/50">
          <SetImage src={s.image} alt={s.name} className="h-full w-full transition-transform duration-300 group-hover:scale-[1.03]" />
          <div className="absolute left-2 top-2 flex flex-col items-start gap-1">
            {s.ownership === "wishlist" && <OwnershipBadge s={s} />}
            <BuildBadge status={s.build_status} />
          </div>
          {s.manual_count > 0 && (
            <span className="absolute bottom-2 right-2 inline-flex items-center gap-1 rounded-full bg-neutral-900/80 px-2 py-0.5 text-[11px] font-medium text-white">
              <BookOpen className="h-3 w-3" /> {s.manual_count}
            </span>
          )}
        </div>
        <div className="flex flex-1 flex-col gap-0.5 p-3">
          {brandLine(s) && <p className="truncate text-[11px] font-semibold uppercase tracking-wide text-brand-600 dark:text-brand-400">{brandLine(s)}</p>}
          <h3 className="line-clamp-2 text-sm font-semibold leading-snug">{s.name}</h3>
          <SetMeta s={s} />
        </div>
      </Link>
      {footer && <div className="border-t border-neutral-100 p-2 dark:border-neutral-800">{footer}</div>}
    </div>
  );
}

export function SetGrid({ children }: { children: React.ReactNode }) {
  return <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:gap-4 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6">{children}</div>;
}
