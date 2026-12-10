import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  LayoutDashboard, Library, Package, Hammer, Trophy, Heart, Compass, Shapes, History, Settings, Upload, MoreHorizontal, LogOut, X,
} from "lucide-react";
import { useI18n, type MessageKey } from "../i18n";
import { useAuth } from "../lib/auth";

interface NavItem {
  to: string;
  key: MessageKey;
  icon: React.ComponentType<{ className?: string }>;
  perm?: "import" | "upload";
}

export const NAV: NavItem[] = [
  { to: "/", key: "nav.dashboard", icon: LayoutDashboard },
  { to: "/library", key: "nav.library", icon: Library },
  { to: "/collection", key: "nav.collection", icon: Package },
  { to: "/building", key: "nav.building", icon: Hammer },
  { to: "/completed", key: "nav.completed", icon: Trophy },
  { to: "/wishlist", key: "nav.wishlist", icon: Heart },
  { to: "/discover", key: "nav.discover", icon: Compass, perm: "import" },
  { to: "/categories", key: "nav.categories", icon: Shapes },
  { to: "/recent", key: "nav.recent", icon: History },
  { to: "/upload", key: "nav.upload", icon: Upload, perm: "upload" },
  { to: "/settings", key: "nav.settings", icon: Settings },
];

const MOBILE_MAIN = ["/", "/library", "/building", "/discover"];

function Logo() {
  return (
    <div className="flex items-center gap-2">
      <svg viewBox="0 0 64 64" className="h-8 w-8" aria-hidden>
        <rect x="4" y="18" width="56" height="38" rx="8" fill="#d01012" />
        <rect x="12" y="8" width="14" height="14" rx="4" fill="#d01012" />
        <rect x="38" y="8" width="14" height="14" rx="4" fill="#d01012" />
        <rect x="12" y="8" width="14" height="5" rx="2.5" fill="#ff5a5c" />
        <rect x="38" y="8" width="14" height="5" rx="2.5" fill="#ff5a5c" />
      </svg>
      <span className="text-lg font-bold tracking-tight">
        Jenga <span className="text-brand-600">Lego</span>
      </span>
    </div>
  );
}

function linkClass({ isActive }: { isActive: boolean }) {
  return `flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium transition-colors ${
    isActive
      ? "bg-brand-600 text-white shadow-sm"
      : "text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900 dark:text-neutral-400 dark:hover:bg-neutral-800 dark:hover:text-white"
  }`;
}

export default function Layout() {
  const { t } = useI18n();
  const { me, logout } = useAuth();
  const [moreOpen, setMoreOpen] = useState(false);
  const location = useLocation();
  const items = NAV.filter((n) => !n.perm || me?.permissions[n.perm]);
  const mainMobile = items.filter((n) => MOBILE_MAIN.includes(n.to));
  const moreItems = items.filter((n) => !MOBILE_MAIN.includes(n.to));
  const moreActive = moreItems.some((n) => location.pathname.startsWith(n.to));

  return (
    <div className="min-h-screen md:flex">
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-neutral-200 bg-white px-3 py-5 dark:border-neutral-800 dark:bg-neutral-900 md:flex">
        <div className="px-3 pb-6">
          <Logo />
        </div>
        <nav className="flex flex-1 flex-col gap-1 overflow-y-auto" aria-label="main">
          {items.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} className={linkClass}>
              <n.icon className="h-5 w-5" />
              {t(n.key)}
            </NavLink>
          ))}
        </nav>
        <div className="mt-4 border-t border-neutral-200 pt-4 dark:border-neutral-800">
          <div className="flex items-center gap-3 px-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-100 text-sm font-bold text-brand-700 dark:bg-brand-900/50 dark:text-brand-300">
              {(me?.display_name || me?.username || "?").slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{me?.display_name || me?.username}</p>
              <p className="truncate text-xs text-neutral-500">{t(`users.role.${me?.role ?? "standard"}` as MessageKey)}</p>
            </div>
            <button className="icon-btn" onClick={logout} aria-label={t("nav.logout")} title={t("nav.logout")}>
              <LogOut className="h-5 w-5" />
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-neutral-200 bg-white/90 px-4 backdrop-blur dark:border-neutral-800 dark:bg-neutral-900/90 md:hidden">
        <Logo />
      </header>

      <main className="min-w-0 flex-1 px-4 pb-28 pt-5 md:px-8 md:pb-10 md:pt-8">
        <div className="mx-auto max-w-[1600px]">
          {me?.must_change_password && (
            <div className="mb-4 rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              {t("auth.mustChange")}
            </div>
          )}
          <Outlet />
        </div>
      </main>

      {/* Mobile bottom navigation */}
      <nav className="safe-bottom fixed inset-x-0 bottom-0 z-40 border-t border-neutral-200 bg-white/95 backdrop-blur dark:border-neutral-800 dark:bg-neutral-900/95 md:hidden" aria-label="mobile">
        <div className="grid grid-cols-5">
          {mainMobile.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.to === "/"}
              className={({ isActive }) => `flex min-h-14 flex-col items-center justify-center gap-0.5 text-[10px] font-medium ${isActive ? "text-brand-600 dark:text-brand-400" : "text-neutral-500"}`}
            >
              <n.icon className="h-6 w-6" />
              <span className="max-w-full truncate px-1">{t(n.key)}</span>
            </NavLink>
          ))}
          <button
            onClick={() => setMoreOpen(true)}
            className={`flex min-h-14 flex-col items-center justify-center gap-0.5 text-[10px] font-medium ${moreActive ? "text-brand-600 dark:text-brand-400" : "text-neutral-500"}`}
          >
            <MoreHorizontal className="h-6 w-6" />
            {t("nav.more")}
          </button>
        </div>
      </nav>

      {moreOpen && (
        <div className="fixed inset-0 z-50 bg-black/50 md:hidden" onClick={() => setMoreOpen(false)}>
          <div className="safe-bottom absolute inset-x-0 bottom-0 rounded-t-3xl bg-white p-4 dark:bg-neutral-900" onClick={(e) => e.stopPropagation()}>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-sm font-semibold text-neutral-500">{t("nav.more")}</span>
              <button className="icon-btn" onClick={() => setMoreOpen(false)} aria-label={t("common.close")}>
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="grid grid-cols-1 gap-1">
              {moreItems.map((n) => (
                <NavLink key={n.to} to={n.to} className={linkClass} onClick={() => setMoreOpen(false)}>
                  <n.icon className="h-5 w-5" />
                  {t(n.key)}
                </NavLink>
              ))}
              <button className="flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium text-neutral-600 hover:bg-neutral-100 dark:text-neutral-400 dark:hover:bg-neutral-800" onClick={logout}>
                <LogOut className="h-5 w-5" />
                {t("nav.logout")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
