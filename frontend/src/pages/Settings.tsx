import { useEffect, useRef, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus, Trash2, KeyRound, Power, TriangleAlert, ImagePlus, X, Download, Upload, RotateCcw, ShieldCheck, DatabaseBackup, Loader2 } from "lucide-react";
import { api, ApiError, uploadWithProgress } from "../lib/api";
import { useI18n, type MessageKey } from "../i18n";
import { useAuth, useMe } from "../lib/auth";
import type { BackupInfo, BackupSchedule, BackupState, Lang, Me, Role, ThemePref, UiMode, User } from "../lib/types";
import { applyTheme } from "../lib/theme";
import { ConfirmDialog, Field, Modal, PageHeader, ProgressBar, Segmented, Spinner } from "../components/ui";
import { useToast } from "../components/Toast";
import ImportJobs from "../components/ImportJobs";
import Avatar from "../components/Avatar";

/** Upload or remove a profile picture (own via /auth/me, others via /users/{id}). */
function AvatarEditor({ user, base, onDone, size = "h-20 w-20 text-3xl" }: { user: User; base: string; onDone: (u: User) => void; size?: string }) {
  const { t } = useI18n();
  const toast = useToast();
  const ref = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const send = async (file: File | null) => {
    setBusy(true);
    try {
      let res: User;
      if (file) {
        const form = new FormData();
        form.append("file", file);
        res = await api<User>(`${base}/avatar`, { form });
      } else {
        res = await api<User>(`${base}/avatar`, { method: "DELETE" });
      }
      onDone(res);
    } catch (e) {
      toast(errorMessage(e, t), "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="flex items-center gap-3">
      <button type="button" className="relative rounded-2xl focus-visible:outline-2 focus-visible:outline-brand-500" onClick={() => ref.current?.click()} disabled={busy} title={t("settings.avatarChange")} aria-label={t("settings.avatarChange")}>
        <Avatar src={user.avatar} name={user.display_name || user.username} className={size} rounded="rounded-2xl" />
        {busy && <span className="absolute inset-0 flex items-center justify-center rounded-2xl bg-black/40"><Loader2 className="h-5 w-5 animate-spin text-white" /></span>}
      </button>
      <div className="flex flex-col items-start gap-1">
        <button type="button" className="btn-ghost min-h-9 px-2 text-sm" onClick={() => ref.current?.click()} disabled={busy}><ImagePlus className="h-4 w-4" /> {t("settings.avatarChange")}</button>
        {user.avatar && <button type="button" className="btn-ghost min-h-9 px-2 text-sm text-red-600" onClick={() => send(null)} disabled={busy}><Trash2 className="h-4 w-4" /> {t("settings.avatarRemove")}</button>}
      </div>
      <input ref={ref} type="file" accept="image/png,image/jpeg,image/webp,image/gif" className="hidden" onChange={(e) => { if (e.target.files?.[0]) send(e.target.files[0]); e.target.value = ""; }} />
    </div>
  );
}
import { errorMessage } from "../lib/errors";

export default function SettingsPage() {
  const { t } = useI18n();
  const me = useMe();
  const tabs: { to: string; key: MessageKey; show: boolean }[] = [
    { to: "/settings/profile", key: "settings.profile", show: true },
    { to: "/settings/users", key: "settings.users", show: me.permissions.admin },
    { to: "/settings/backups", key: "settings.backups", show: me.permissions.admin },
    { to: "/settings/downloads", key: "settings.imports", show: me.permissions.import },
    { to: "/settings/about", key: "settings.about", show: true },
  ];
  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title={t("settings.title")} />
      <nav className="-mx-4 mb-6 flex gap-1 overflow-x-auto px-4 md:mx-0 md:px-0">
        {tabs.filter((x) => x.show).map((x) => (
          <NavLink key={x.to} to={x.to} className={({ isActive }) => `whitespace-nowrap rounded-xl px-4 py-2.5 text-sm font-medium ${isActive ? "bg-brand-600 text-white" : "text-neutral-600 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-neutral-800"}`}>
            {t(x.key)}
          </NavLink>
        ))}
      </nav>
      <Routes>
        <Route index element={<Navigate to="/settings/profile" replace />} />
        <Route path="profile" element={<Profile />} />
        {me.permissions.admin && <Route path="users" element={<Users />} />}
        {me.permissions.admin && <Route path="backups" element={<Backups />} />}
        <Route path="downloads" element={<ImportJobs limit={50} />} />
        <Route path="about" element={<About />} />
        <Route path="*" element={<Navigate to="/settings/profile" replace />} />
      </Routes>
    </div>
  );
}

function Profile() {
  const { t, setLang } = useI18n();
  const me = useMe();
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState(me.display_name);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });

  const patch = async (body: Partial<{ display_name: string; language: Lang | null; theme: ThemePref; ui_mode: UiMode }>) => {
    try {
      const res = await api<Me>("/auth/me", { method: "PATCH", body });
      qc.setQueryData(["me"], res);
      return res;
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const changePw = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api("/auth/change-password", { body: pw });
      setPw({ current_password: "", new_password: "" });
      toast(pw.new_password ? t("settings.passwordChanged") : t("settings.passwordRemoved"));
      qc.invalidateQueries({ queryKey: ["me"] });
    } catch (err) {
      toast(err instanceof ApiError && err.code === "wrong_password" ? t("settings.wrongPassword") : errorMessage(err, t), "error");
    }
  };

  return (
    <div className="space-y-6">
      <section className="card space-y-4 p-5">
        <h2 className="text-lg font-semibold">{t("settings.profile")}</h2>
        <AvatarEditor user={me} base="/auth/me" onDone={(u) => qc.setQueryData(["me"], u)} />
        <div className="flex items-end gap-2">
          <div className="flex-1">
            <Field label={t("auth.displayName")}><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
          </div>
          <button className="btn-primary" disabled={name === me.display_name} onClick={async () => { if (await patch({ display_name: name })) toast(t("common.saved")); }}>{t("common.save")}</button>
        </div>
        <p className="text-sm text-neutral-500">{t("auth.username")}: <span className="font-mono">{me.username}</span> · {t(`users.role.${me.role}` as MessageKey)}</p>
      </section>

      <section className="card space-y-4 p-5">
        <h2 className="text-lg font-semibold">{t("settings.appearance")}</h2>
        <div>
          <p className="label">{t("settings.language")}</p>
          <Segmented<"auto" | Lang>
            value={me.language ?? "auto"}
            onChange={async (v) => {
              const lang = v === "auto" ? null : v;
              setLang(lang);
              await patch({ language: lang });
            }}
            options={[{ value: "auto", label: t("settings.languageAuto") }, { value: "de", label: "Deutsch" }, { value: "en", label: "English" }]}
          />
        </div>
        <div>
          <p className="label">{t("settings.theme")}</p>
          <Segmented<ThemePref>
            value={me.theme}
            onChange={async (v) => {
              applyTheme(v);
              await patch({ theme: v });
            }}
            options={(["system", "light", "dark"] as ThemePref[]).map((v) => ({ value: v, label: t(`settings.theme.${v}` as MessageKey) }))}
          />
        </div>
        <div>
          <p className="label">{t("settings.uiMode")}</p>
          {me.role === "child" ? (
            <p className="text-sm">{t(`settings.uiMode.${me.ui_mode}` as MessageKey)} <span className="text-neutral-500">· {t("settings.uiModeLocked")}</span></p>
          ) : (
            <Segmented<UiMode>
              value={me.ui_mode}
              onChange={(v) => patch({ ui_mode: v })}
              options={(["full", "simple"] as UiMode[]).map((v) => ({ value: v, label: t(`settings.uiMode.${v}` as MessageKey) }))}
            />
          )}
          <p className="mt-2 text-xs text-neutral-500">{t("settings.uiModeHint")}</p>
        </div>
      </section>

      <section className="card p-5">
        <h2 className="mb-4 text-lg font-semibold">{me.has_password ? t("settings.password") : t("settings.setPassword")}</h2>
        {!me.has_password && (
          <p className={`mb-4 flex gap-2 rounded-xl p-3 text-sm ${me.role === "admin" ? "bg-amber-50 text-amber-900 dark:bg-amber-950/40 dark:text-amber-200" : "bg-neutral-100 text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300"}`}>
            {me.role === "admin" && <TriangleAlert className="h-5 w-5 shrink-0" />}
            {me.role === "admin" ? t("settings.noPasswordAdmin") : t("settings.noPassword")}
          </p>
        )}
        <form onSubmit={changePw} className={`grid gap-3 sm:items-end ${me.has_password ? "sm:grid-cols-[1fr_1fr_auto]" : "sm:grid-cols-[1fr_auto]"}`}>
          {me.has_password && (
            <Field label={t("settings.currentPassword")}><input className="input" type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required /></Field>
          )}
          <Field label={t("settings.newPassword")}><input className="input" type="password" autoComplete="new-password" minLength={8} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required={!me.has_password} /></Field>
          <button className="btn-primary">{t("common.save")}</button>
        </form>
        <p className="mt-2 text-xs text-neutral-500">{me.has_password ? `${t("auth.passwordHint")} ${t("settings.removePasswordHint")}` : t("auth.passwordHint")}</p>
      </section>
    </div>
  );
}

const PERMS = ["import", "upload", "edit_catalog"] as const;

function Users() {
  const { t, f } = useI18n();
  const me = useMe();
  const toast = useToast();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/users") });
  const [addOpen, setAddOpen] = useState(false);
  const [resetFor, setResetFor] = useState<User | null>(null);
  const [deleteFor, setDeleteFor] = useState<User | null>(null);
  const [picFor, setPicFor] = useState<User | null>(null);

  const patchUser = async (u: User, body: Record<string, unknown>) => {
    try {
      await api(`/users/${u.id}`, { method: "PATCH", body });
      qc.invalidateQueries({ queryKey: ["users"] });
      if (u.id === me.id) qc.invalidateQueries({ queryKey: ["me"] });
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const del = async () => {
    if (!deleteFor) return;
    try {
      await api(`/users/${deleteFor.id}`, { method: "DELETE" });
      qc.invalidateQueries({ queryKey: ["users"] });
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
    setDeleteFor(null);
  };

  return (
    <div>
      <div className="mb-4 flex justify-end">
        <button className="btn-primary" onClick={() => setAddOpen(true)}><UserPlus className="h-4 w-4" /> {t("users.add")}</button>
      </div>
      {q.isLoading ? <Spinner /> : (
        <ul className="space-y-3">
          {q.data?.map((u) => (
            <li key={u.id} className="card p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex min-w-0 items-center gap-3">
                  <button type="button" className="shrink-0" onClick={() => setPicFor(u)} title={t("settings.avatarChange")} aria-label={t("settings.avatarChange")}>
                    <Avatar src={u.avatar} name={u.display_name || u.username} className="h-11 w-11 text-lg" rounded="rounded-xl" />
                  </button>
                  <div className="min-w-0">
                  <p className="font-medium">
                    {u.display_name || u.username} <span className="font-mono text-xs text-neutral-500">@{u.username}</span>
                    {u.id === me.id && <span className="ml-1 text-xs text-neutral-500">({t("users.you")})</span>}
                  </p>
                  <p className="text-xs text-neutral-500">
                    {u.is_active ? t("users.active") : <span className="text-red-600">{t("users.disabled")}</span>}
                    {!u.has_password && <> · <span className="text-amber-600 dark:text-amber-400">{t("users.noPassword")}</span></>} · {t("users.lastLogin")}: {u.last_login_at ? f.dateTime(u.last_login_at + "Z") : t("users.never")}
                  </p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1">
                  <select className="input min-h-10 w-auto" value={u.role} onChange={(e) => patchUser(u, { role: e.target.value })} aria-label={t("users.role")} disabled={u.id === me.id}>
                    {(["admin", "standard", "child"] as Role[]).map((r) => <option key={r} value={r}>{t(`users.role.${r}` as MessageKey)}</option>)}
                  </select>
                  <select className="input min-h-10 w-auto" value={u.ui_mode} onChange={(e) => patchUser(u, { ui_mode: e.target.value })} aria-label={t("users.uiMode")} title={t("users.uiMode")}>
                    {(["full", "simple"] as UiMode[]).map((m) => <option key={m} value={m}>{t(`settings.uiMode.${m}` as MessageKey)}</option>)}
                  </select>
                  <button className="icon-btn" title={t("users.resetPassword")} aria-label={t("users.resetPassword")} onClick={() => setResetFor(u)}><KeyRound className="h-5 w-5" /></button>
                  {u.id !== me.id && (
                    <>
                      <button className="icon-btn" title={u.is_active ? t("users.disable") : t("users.enable")} aria-label={u.is_active ? t("users.disable") : t("users.enable")} onClick={() => patchUser(u, { is_active: !u.is_active })}>
                        <Power className={`h-5 w-5 ${u.is_active ? "" : "text-red-600"}`} />
                      </button>
                      <button className="icon-btn text-red-600" title={t("common.delete")} aria-label={t("common.delete")} onClick={() => setDeleteFor(u)}><Trash2 className="h-5 w-5" /></button>
                    </>
                  )}
                </div>
              </div>
              {u.role === "standard" && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {PERMS.map((p) => {
                    const key = `can_${p}` as const;
                    return (
                      <label key={p} className="chip cursor-pointer">
                        <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={u[key]} onChange={(e) => patchUser(u, { [key]: e.target.checked })} />
                        {t(`users.perm.${p}` as MessageKey)}
                      </label>
                    );
                  })}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      <AddUserModal open={addOpen} onClose={() => setAddOpen(false)} />
      <ResetPasswordModal user={resetFor} onClose={() => setResetFor(null)} />
      <Modal open={!!picFor} onClose={() => setPicFor(null)} title={`${t("settings.avatar")}: ${picFor?.display_name || picFor?.username || ""}`} footer={<button className="btn-secondary" onClick={() => setPicFor(null)}><X className="h-4 w-4" /> {t("common.close")}</button>}>
        {picFor && (
          <AvatarEditor user={picFor} base={`/users/${picFor.id}`} onDone={(u) => { setPicFor(u); qc.invalidateQueries({ queryKey: ["users"] }); if (u.id === me.id) qc.invalidateQueries({ queryKey: ["me"] }); }} />
        )}
      </Modal>
      <ConfirmDialog open={!!deleteFor} onClose={() => setDeleteFor(null)} title={t("common.delete")} text={t("users.deleteConfirm", { name: deleteFor?.username ?? "" })} danger confirmLabel={t("common.delete")} onConfirm={del} />
    </div>
  );
}

function AddUserModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const empty = { username: "", display_name: "", password: "", role: "standard" as Role, ui_mode: "full" as UiMode };
  const [form, setForm] = useState(empty);
  useEffect(() => {
    if (open) setForm(empty);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  const save = async () => {
    try {
      await api("/users", { body: form });
      qc.invalidateQueries({ queryKey: ["users"] });
      onClose();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  return (
    <Modal open={open} onClose={onClose} title={t("users.add")} footer={<><button className="btn-secondary" onClick={onClose}>{t("common.cancel")}</button><button className="btn-primary" onClick={save} disabled={form.username.length < 2 || (form.password.length > 0 && form.password.length < 8)}>{t("common.create")}</button></>}>
      <div className="space-y-3">
        <Field label={t("auth.username")}><input className="input" autoCapitalize="none" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value.replace(/[^A-Za-z0-9_.@-]/g, "") })} /></Field>
        <Field label={t("auth.displayName")}><input className="input" value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} /></Field>
        <Field label={t("auth.password")} hint={t("auth.passwordHint")}><input className="input" type="password" autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
        <Field label={t("users.role")}>
          <select className="input" value={form.role} onChange={(e) => { const role = e.target.value as Role; setForm({ ...form, role, ui_mode: role === "child" ? "simple" : "full" }); }}>
            {(["standard", "child", "admin"] as Role[]).map((r) => <option key={r} value={r}>{t(`users.role.${r}` as MessageKey)}</option>)}
          </select>
        </Field>
        <Field label={t("users.uiMode")} hint={t("settings.uiModeHint")}>
          <select className="input" value={form.ui_mode} onChange={(e) => setForm({ ...form, ui_mode: e.target.value as UiMode })}>
            {(["full", "simple"] as UiMode[]).map((m) => <option key={m} value={m}>{t(`settings.uiMode.${m}` as MessageKey)}</option>)}
          </select>
        </Field>
      </div>
    </Modal>
  );
}

function ResetPasswordModal({ user, onClose }: { user: User | null; onClose: () => void }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const toast = useToast();
  const [pw, setPw] = useState("");
  useEffect(() => setPw(""), [user]);
  const save = async () => {
    if (!user) return;
    try {
      await api(`/users/${user.id}/reset-password`, { body: { new_password: pw, must_change: true } });
      toast(pw ? t("users.passwordReset") : t("users.passwordCleared"));
      qc.invalidateQueries({ queryKey: ["users"] });
      onClose();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  return (
    <Modal open={!!user} onClose={onClose} title={`${t("users.resetPassword")}: ${user?.username ?? ""}`} footer={<><button className="btn-secondary" onClick={onClose}>{t("common.cancel")}</button><button className={pw ? "btn-primary" : "btn-danger"} disabled={pw.length > 0 && pw.length < 8} onClick={save}>{pw ? t("common.save") : t("users.removePassword")}</button></>}>
      <Field label={t("settings.newPassword")} hint={t("auth.passwordHint")}><input className="input" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
    </Modal>
  );
}

function Backups() {
  const { t, f } = useI18n();
  const toast = useToast();
  const qc = useQueryClient();
  const { logout } = useAuth();
  const q = useQuery({
    queryKey: ["backups"],
    queryFn: () => api<{ backups: BackupInfo[]; state: BackupState; schedule: BackupSchedule }>("/backups"),
    refetchInterval: (query) => (query.state.data?.state.running ? 1500 : false),
  });
  const [restore, setRestore] = useState<string | null>(null);
  const [del, setDel] = useState<string | null>(null);
  const [restoring, setRestoring] = useState(false);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [sched, setSched] = useState<BackupSchedule | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const prevRunning = useRef(false);

  useEffect(() => {
    if (q.data && !sched) setSched(q.data.schedule);
  }, [q.data, sched]);
  useEffect(() => {
    const running = !!q.data?.state.running;
    if (prevRunning.current && !running && q.data?.state.error) toast(q.data.state.error, "error");
    prevRunning.current = running;
  }, [q.data, toast]);

  const create = async () => {
    try {
      await api("/backups", { method: "POST" });
      qc.invalidateQueries({ queryKey: ["backups"] });
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const validate = async (name: string) => {
    const res = await api<{ valid: boolean; error?: string }>(`/backups/${encodeURIComponent(name)}/validate`, { method: "POST" });
    toast(res.valid ? t("backup.valid") : t("backup.invalid", { error: res.error ?? "" }), res.valid ? "success" : "error");
  };
  const doRestore = async () => {
    if (!restore) return;
    setRestoring(true);
    try {
      await api(`/backups/${encodeURIComponent(restore)}/restore`, { body: { confirm: "RESTORE" } });
      toast(t("backup.restoreDone"));
      setRestore(null);
      await logout();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    } finally {
      setRestoring(false);
    }
  };
  const doDelete = async () => {
    if (!del) return;
    await api(`/backups/${encodeURIComponent(del)}`, { method: "DELETE" });
    setDel(null);
    qc.invalidateQueries({ queryKey: ["backups"] });
  };
  const upload = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    setUploadPct(0);
    try {
      await uploadWithProgress("/backups/upload", form, (l, tot) => setUploadPct(l / tot)).promise;
      qc.invalidateQueries({ queryKey: ["backups"] });
      toast(t("backup.valid"));
    } catch (e) {
      toast(errorMessage(e, t), "error");
    } finally {
      setUploadPct(null);
    }
  };
  const saveSchedule = async () => {
    if (!sched) return;
    try {
      const res = await api<BackupSchedule>("/backups/schedule", { method: "PUT", body: { enabled: sched.enabled, interval_hours: sched.interval_hours, keep: sched.keep } });
      setSched(res);
      toast(t("common.saved"));
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };

  const running = q.data?.state.running;
  return (
    <div className="space-y-6">
      <section className="card p-5">
        <div className="flex flex-wrap items-center gap-2">
          <button className="btn-primary" onClick={create} disabled={running}>
            {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <DatabaseBackup className="h-4 w-4" />}
            {running ? (q.data?.state.action === "restore" ? t("backup.restoring") : t("backup.creating")) : t("backup.create")}
          </button>
          <button className="btn-secondary" onClick={() => fileRef.current?.click()} disabled={uploadPct !== null}>
            <Upload className="h-4 w-4" /> {t("backup.upload")}
          </button>
          <input ref={fileRef} type="file" accept=".zip,application/zip" className="hidden" onChange={(e) => { if (e.target.files?.[0]) upload(e.target.files[0]); e.target.value = ""; }} />
        </div>
        {uploadPct !== null && <ProgressBar value={uploadPct} className="mt-3" />}
      </section>

      {sched && (
        <section className="card space-y-4 p-5">
          <h2 className="text-lg font-semibold">{t("backup.schedule")}</h2>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" className="h-5 w-5 accent-brand-600" checked={sched.enabled} onChange={(e) => setSched({ ...sched, enabled: e.target.checked })} />
            {t("backup.enabled")}
          </label>
          <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
            <Field label={t("backup.interval")}><input className="input" type="number" min={1} max={720} value={sched.interval_hours} onChange={(e) => setSched({ ...sched, interval_hours: Number(e.target.value) })} /></Field>
            <Field label={t("backup.keep")}><input className="input" type="number" min={1} max={100} value={sched.keep} onChange={(e) => setSched({ ...sched, keep: Number(e.target.value) })} /></Field>
            <button className="btn-primary" onClick={saveSchedule}>{t("common.save")}</button>
          </div>
          <p className="text-xs text-neutral-500">{t("backup.lastRun")}: {sched.last_run ? f.dateTime(sched.last_run) : "—"}</p>
        </section>
      )}

      <section>
        <h2 className="mb-3 text-lg font-semibold">{t("backup.list")}</h2>
        {q.isLoading ? <Spinner /> : !q.data?.backups.length ? (
          <p className="text-sm text-neutral-500">{t("backup.empty")}</p>
        ) : (
          <ul className="space-y-2">
            {q.data.backups.map((b) => (
              <li key={b.name} className="card flex flex-wrap items-center gap-3 p-4">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-mono text-sm">{b.name}</p>
                  <p className="text-xs text-neutral-500">
                    {f.dateTime(b.created_at)} · {f.bytes(b.size)} · {t(`backup.kind.${b.kind}` as MessageKey) ?? b.kind}
                    {b.counts?.sets !== undefined && ` · ${t("backup.contents", { sets: b.counts.sets, manuals: b.counts.manuals ?? 0, users: b.counts.users ?? 0 })}`}
                  </p>
                </div>
                <div className="flex gap-1">
                  <button className="icon-btn" title={t("backup.validate")} aria-label={t("backup.validate")} onClick={() => validate(b.name)}><ShieldCheck className="h-5 w-5" /></button>
                  <a className="icon-btn" href={`/api/backups/${encodeURIComponent(b.name)}/download`} title={t("common.download")} aria-label={t("common.download")}><Download className="h-5 w-5" /></a>
                  <button className="icon-btn" title={t("backup.restore")} aria-label={t("backup.restore")} onClick={() => setRestore(b.name)} disabled={running || b.kind === "invalid"}><RotateCcw className="h-5 w-5" /></button>
                  <button className="icon-btn text-red-600" title={t("common.delete")} aria-label={t("common.delete")} onClick={() => setDel(b.name)}><Trash2 className="h-5 w-5" /></button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfirmDialog open={!!restore} onClose={() => setRestore(null)} title={t("backup.restoreTitle")} text={t("backup.restoreText", { name: restore ?? "" })} danger requireText="RESTORE" confirmLabel={t("backup.restore")} busy={restoring} onConfirm={doRestore} />
      <ConfirmDialog open={!!del} onClose={() => setDel(null)} title={t("common.delete")} text={t("backup.deleteConfirm", { name: del ?? "" })} danger confirmLabel={t("common.delete")} onConfirm={doDelete} />
    </div>
  );
}

function About() {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["health"], queryFn: () => api<{ status: string; version: string; database: boolean; storage_writable: boolean }>("/health") });
  return (
    <section className="card space-y-2 p-5 text-sm">
      <h2 className="text-lg font-semibold">{t("app.name")}</h2>
      <p className="text-neutral-500">{t("app.tagline")}</p>
      {q.data && (
        <dl className="mt-3 grid grid-cols-2 gap-2">
          <dt className="text-neutral-500">Version</dt><dd className="font-mono">{q.data.version}</dd>
          <dt className="text-neutral-500">Frontend build</dt><dd className="font-mono">{__BUILD_TIME__.replace("T", " ").slice(0, 16)} UTC</dd>
          <dt className="text-neutral-500">Status</dt><dd className={q.data.status === "ok" ? "text-emerald-600" : "text-red-600"}>{q.data.status}</dd>
          <dt className="text-neutral-500">Database</dt><dd>{q.data.database ? "OK" : "Error"}</dd>
          <dt className="text-neutral-500">Storage</dt><dd>{q.data.storage_writable ? "OK" : "Not writable"}</dd>
        </dl>
      )}
      <a className="inline-block pt-2 text-brand-600 hover:underline" href="/api/docs" target="_blank" rel="noreferrer">API docs</a>
    </section>
  );
}
