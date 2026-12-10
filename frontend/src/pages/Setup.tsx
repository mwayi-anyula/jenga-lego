import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import type { Me } from "../lib/types";
import { errorMessage } from "../lib/errors";
import { Spinner } from "../components/ui";
import { AuthShell } from "./Login";

export default function SetupPage() {
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const [form, setForm] = useState({ username: "", display_name: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const me = await api<Me>("/auth/setup", { body: { ...form, language: lang } });
      qc.setQueryData(["me"], me);
    } catch (err) {
      setError(errorMessage(err, t));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title={t("auth.setupTitle")} subtitle={t("auth.setupText")}>
      <form onSubmit={submit} className="space-y-4">
        <label className="block">
          <span className="label">{t("auth.username")}</span>
          <input className="input" autoCapitalize="none" pattern="[A-Za-z0-9_.@\-]+" minLength={2} value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required autoFocus />
        </label>
        <label className="block">
          <span className="label">{t("auth.displayName")}</span>
          <input className="input" value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
        </label>
        <label className="block">
          <span className="label">{t("auth.password")}</span>
          <input className="input" type="password" autoComplete="new-password" minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
          <span className="mt-1 block text-xs text-neutral-500">{t("auth.passwordHint")}</span>
        </label>
        {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
        <button className="btn-primary w-full" disabled={busy}>
          {busy && <Spinner className="text-white" />}
          {t("auth.createAdmin")}
        </button>
      </form>
    </AuthShell>
  );
}
