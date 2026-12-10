import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../lib/api";
import { useI18n } from "../i18n";
import type { LoginProfile, Me } from "../lib/types";
import LanguageSwitch from "../components/LanguageSwitch";
import { Spinner } from "../components/ui";

export function AuthShell({ children, title, subtitle, wide = false }: { children: React.ReactNode; title: string; subtitle?: string; wide?: boolean }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-neutral-100 via-white to-brand-50 px-4 py-10 dark:from-neutral-950 dark:via-neutral-950 dark:to-brand-950/30">
      <div className={`w-full ${wide ? "max-w-lg" : "max-w-sm"}`}>
        <div className="mb-6 flex justify-end">
          <LanguageSwitch />
        </div>
        <div className="card p-6 sm:p-8">
          <div className="mb-6 flex flex-col items-center text-center">
            <svg viewBox="0 0 64 64" className="mb-3 h-14 w-14" aria-hidden>
              <rect x="4" y="18" width="56" height="38" rx="8" fill="#d01012" />
              <rect x="12" y="8" width="14" height="14" rx="4" fill="#d01012" />
              <rect x="38" y="8" width="14" height="14" rx="4" fill="#d01012" />
            </svg>
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            {subtitle && <p className="mt-1 text-sm text-neutral-500">{subtitle}</p>}
          </div>
          {children}
        </div>
      </div>
    </div>
  );
}

const AVATAR = ["bg-[#d01012]", "bg-[#0055bf]", "bg-[#237841]", "bg-[#f2a900]", "bg-[#7a3ea1]", "bg-[#e3632b]"];

export default function LoginPage() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // Accounts without a password (e.g. kids) get one-tap sign-in tiles.
  const profiles = useQuery({ queryKey: ["login-profiles"], queryFn: () => api<LoginProfile[]>("/auth/profiles"), staleTime: 0 });
  const tiles = profiles.data ?? [];

  const signIn = async (user: string, pass: string) => {
    setBusy(true);
    setError("");
    try {
      const me = await api<Me>("/auth/login", { body: { username: user, password: pass } });
      qc.setQueryData(["me"], me);
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) setError(t("auth.tooMany", { seconds: 60 }));
      else if (err instanceof ApiError && err.code === "account_disabled") setError(t("auth.disabled"));
      else if (err instanceof ApiError && err.status === 401) setError(t("auth.invalid"));
      else setError(t("err.network"));
    } finally {
      setBusy(false);
    }
  };
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    signIn(username, password);
  };

  return (
    <AuthShell title={t("app.name")} subtitle={t("app.tagline")} wide={tiles.length > 0}>
      {tiles.length > 0 && (
        <div className="mb-6">
          <p className="mb-3 text-center text-lg font-bold">{t("auth.whoIsBuilding")}</p>
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {tiles.map((p, i) => (
              <li key={p.username}>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => signIn(p.username, "")}
                  className="flex w-full flex-col items-center gap-2 rounded-2xl border-2 border-neutral-200 bg-white p-4 font-semibold transition hover:border-brand-500 hover:shadow-md active:scale-95 dark:border-neutral-800 dark:bg-neutral-900"
                >
                  <span className={`flex h-14 w-14 items-center justify-center rounded-2xl text-2xl font-extrabold text-white ${AVATAR[i % AVATAR.length]}`} aria-hidden>
                    {(p.display_name || p.username).charAt(0).toUpperCase()}
                  </span>
                  <span className="w-full truncate text-center">{p.display_name || p.username}</span>
                </button>
              </li>
            ))}
          </ul>
          <p className="mt-6 flex items-center gap-3 text-xs text-neutral-500 before:h-px before:flex-1 before:bg-neutral-200 after:h-px after:flex-1 after:bg-neutral-200 dark:before:bg-neutral-800 dark:after:bg-neutral-800">{t("auth.orSignIn")}</p>
        </div>
      )}
      <form onSubmit={submit} className="space-y-4">
        <label className="block">
          <span className="label">{t("auth.username")}</span>
          <input className="input" autoComplete="username" autoCapitalize="none" value={username} onChange={(e) => setUsername(e.target.value)} required autoFocus={tiles.length === 0} />
        </label>
        <label className="block">
          <span className="label">{t("auth.password")}</span>
          <input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && (
          <p className="text-sm text-red-600 dark:text-red-400" role="alert">
            {error}
          </p>
        )}
        <button className="btn-primary w-full" disabled={busy}>
          {busy && <Spinner className="text-white" />}
          {t("auth.signIn")}
        </button>
      </form>
    </AuthShell>
  );
}
