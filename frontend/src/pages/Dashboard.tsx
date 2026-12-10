import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Blocks, BookOpen, Package, Puzzle, Trophy, Hammer, Heart, Compass, Upload, Library, Play, ChevronRight } from "lucide-react";
import { api } from "../lib/api";
import { useI18n, type MessageKey } from "../i18n";
import { useMe } from "../lib/auth";
import type { ContinueItem, Dashboard as DashboardT } from "../lib/types";
import { EmptyState, ErrorState, Loading, ProgressBar } from "../components/ui";
import { SetCard, SetImage } from "../components/SetCard";
import { errorMessage } from "../lib/errors";

function Stat({ icon: Icon, label, value, to }: { icon: React.ComponentType<{ className?: string }>; label: string; value: string; to: string }) {
  return (
    <Link to={to} className="card flex items-center gap-3 p-4 transition-shadow hover:shadow-md">
      <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-950/40 dark:text-brand-400">
        <Icon className="h-5 w-5" />
      </div>
      <div className="min-w-0">
        <p className="text-xl font-semibold tabular-nums">{value}</p>
        <p className="text-xs leading-tight text-neutral-500 dark:text-neutral-400">{label}</p>
      </div>
    </Link>
  );
}

export function ContinueCard({ item }: { item: ContinueItem }) {
  const { t } = useI18n();
  const pct = item.page_count ? item.page / item.page_count : 0;
  return (
    <Link to={`/read/${item.manual_id}?page=${item.page}`} className="card group flex min-w-[260px] items-center gap-3 p-3 transition-shadow hover:shadow-md">
      <div className="relative h-20 w-24 shrink-0 overflow-hidden rounded-xl bg-white dark:bg-neutral-800">
        <SetImage src={item.image} alt={item.set_name} className="h-full w-full p-1" />
        <div className="absolute inset-0 flex items-center justify-center bg-black/0 transition-colors group-hover:bg-black/30">
          <Play className="h-8 w-8 text-white opacity-0 drop-shadow transition-opacity group-hover:opacity-100" />
        </div>
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold">{item.set_name}</p>
        <p className="truncate text-xs text-neutral-500">
          #{item.set_number} · {item.manual_name}
        </p>
        <p className="mt-1 text-xs font-medium text-brand-600 dark:text-brand-400">
          {item.page_count ? t("common.pageOf", { page: item.page, total: item.page_count }) : t("common.page", { page: item.page })}
        </p>
        <ProgressBar value={pct} className="mt-1.5" />
      </div>
    </Link>
  );
}

function Section({ title, to, children }: { title: string; to?: string; children: React.ReactNode }) {
  const { t } = useI18n();
  return (
    <section className="mt-8">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold">{title}</h2>
        {to && (
          <Link to={to} className="inline-flex min-h-11 items-center gap-1 text-sm font-medium text-brand-600 hover:underline dark:text-brand-400">
            {t("common.viewAll")} <ChevronRight className="h-4 w-4" />
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

export default function Dashboard() {
  const { t, f } = useI18n();
  const me = useMe();
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api<DashboardT>("/dashboard") });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={errorMessage(q.error, t)} onRetry={() => q.refetch()} />;
  const { stats } = q.data;

  const quick: { to: string; key: MessageKey; icon: React.ComponentType<{ className?: string }>; show: boolean }[] = [
    { to: "/discover", key: "nav.discover", icon: Compass, show: me.permissions.import },
    { to: "/upload", key: "nav.upload", icon: Upload, show: me.permissions.upload },
    { to: "/library", key: "nav.library", icon: Library, show: true },
    { to: "/building", key: "nav.building", icon: Hammer, show: true },
  ];

  return (
    <div>
      <div className="mb-6">
        <h1 className="page-title">{t("dash.greeting", { name: me.display_name || me.username })}</h1>
        <p className="mt-1 text-sm text-neutral-500 dark:text-neutral-400">{t("dash.subtitle")}</p>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-7">
        <Stat icon={Blocks} label={t("dash.totalSets")} value={f.number(stats.total_sets)} to="/library" />
        <Stat icon={BookOpen} label={t("dash.manuals")} value={f.number(stats.total_manuals)} to="/library?has_manuals=true" />
        <Stat icon={Package} label={t("dash.owned")} value={f.number(stats.owned_sets)} to="/collection" />
        <Stat icon={Puzzle} label={t("dash.ownedPieces")} value={f.number(stats.owned_pieces)} to="/collection" />
        <Stat icon={Trophy} label={t("dash.completed")} value={f.number(stats.completed_builds)} to="/completed" />
        <Stat icon={Hammer} label={t("dash.active")} value={f.number(stats.active_builds)} to="/building" />
        <Stat icon={Heart} label={t("dash.wishlist")} value={f.number(stats.wishlist)} to="/wishlist" />
      </div>

      <Section title={t("dash.quick")}>
        <div className="flex flex-wrap gap-2">
          {quick.filter((x) => x.show).map((x) => (
            <Link key={x.to} to={x.to} className="btn-secondary">
              <x.icon className="h-4 w-4" /> {t(x.key)}
            </Link>
          ))}
        </div>
      </Section>

      {stats.total_sets === 0 ? (
        <div className="mt-8">
          <EmptyState title={t("dash.emptyTitle")} text={t("dash.emptyText")} action={me.permissions.import ? <Link to="/discover" className="btn-primary"><Compass className="h-4 w-4" />{t("nav.discover")}</Link> : undefined} />
        </div>
      ) : (
        <>
          <Section title={t("dash.continue")} to="/building">
            {q.data.continue_building.length === 0 ? (
              <p className="text-sm text-neutral-500">{t("dash.continueEmpty")}</p>
            ) : (
              <div className="-mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-2 md:mx-0 md:grid md:grid-cols-2 md:overflow-visible md:px-0 xl:grid-cols-3">
                {q.data.continue_building.map((c) => (
                  <div key={c.manual_id} className="snap-start">
                    <ContinueCard item={c} />
                  </div>
                ))}
              </div>
            )}
          </Section>
          {q.data.recently_viewed.length > 0 && (
            <Section title={t("dash.recentViewed")} to="/recent">
              <Row items={q.data.recently_viewed} />
            </Section>
          )}
          <Section title={t("dash.recentAdded")} to="/library?sort=added&order=desc">
            <Row items={q.data.recently_added} />
          </Section>
        </>
      )}
    </div>
  );
}

function Row({ items }: { items: DashboardT["recently_added"] }) {
  return (
    <div className="-mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-2 md:mx-0 md:px-0">
      {items.map((s) => (
        <div key={s.id} className="w-40 shrink-0 snap-start sm:w-48">
          <SetCard s={s} />
        </div>
      ))}
    </div>
  );
}
