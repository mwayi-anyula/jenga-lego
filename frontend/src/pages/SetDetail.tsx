import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft, BookOpen, Download, ExternalLink, Pencil, Trash2, Upload, Compass, Play, Pause, Square, Timer, ImagePlus, RefreshCw, MoreVertical, Check, Tag, RotateCcw, ImageOff,
} from "lucide-react";
import { api, uploadWithProgress } from "../lib/api";
import { useI18n, type MessageKey } from "../i18n";
import { useMe } from "../lib/auth";
import type { Build, BuildStatus, Collection, Manual, Ownership, SessionsInfo, SetDetail } from "../lib/types";
import { BUILD_STATUSES } from "../lib/types";
import { ConfirmDialog, ErrorState, Field, Loading, Modal, ProgressBar, Segmented, Spinner } from "../components/ui";
import { BuildBadge, OwnedCheckbox, OwnershipBadge, SetImage, brandLine } from "../components/SetCard";
import { useToast } from "../components/Toast";
import { errorMessage } from "../lib/errors";

function useInvalidateSet(setId: number) {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["set", setId] });
    qc.invalidateQueries({ queryKey: ["sets"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["wishlist"] });
    qc.invalidateQueries({ queryKey: ["builds"] });
    qc.invalidateQueries({ queryKey: ["facets"] });
  };
}

export default function SetDetailPage() {
  const { setId } = useParams();
  const id = Number(setId);
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["set", id], queryFn: () => api<SetDetail>(`/sets/${id}`), enabled: Number.isFinite(id) });

  useEffect(() => {
    if (Number.isFinite(id)) api(`/sets/${id}/viewed`, { method: "POST" }).catch(() => undefined);
  }, [id]);

  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={errorMessage(q.error, t)} onRetry={() => q.refetch()} />;
  return <SetView s={q.data} />;
}

function SetView({ s }: { s: SetDetail }) {
  const { t, f } = useI18n();
  const me = useMe();
  const navigate = useNavigate();
  const toast = useToast();
  const invalidate = useInvalidateSet(s.id);
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const hasProgress = s.build_status !== "not_started" || s.manuals.some((m) => m.progress);
  const reset = useMutation({
    mutationFn: () => api(`/sets/${s.id}/progress`, { method: "DELETE" }),
    onSuccess: () => {
      invalidate();
      setResetOpen(false);
      toast(t("set.progressReset"));
    },
    onError: (e) => toast(errorMessage(e, t), "error"),
  });
  const imageInput = useRef<HTMLInputElement>(null);

  const resumeManual = [...s.manuals].filter((m) => m.progress).sort((a, b) => (b.progress!.updated_at ?? "").localeCompare(a.progress!.updated_at ?? ""))[0];
  const primary = resumeManual ?? s.manuals[0];

  const del = useMutation({
    mutationFn: () => api(`/sets/${s.id}`, { method: "DELETE" }),
    onSuccess: () => {
      invalidate();
      navigate("/library");
    },
    onError: (e) => toast(errorMessage(e, t), "error"),
  });

  const uploadImage = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    try {
      await api(`/sets/${s.id}/image`, { form });
      invalidate();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };

  const meta: [string, string][] = [
    ...(s.auto_number ? [] : [[t("common.number"), `#${s.set_number}`] as [string, string]]),
    [t("common.theme"), [s.theme, s.subtheme].filter(Boolean).join(" › ") || "—"],
    [t("common.year"), s.year ? String(s.year) : "—"],
    [t("lib.sort.pieces"), s.pieces != null ? f.number(s.pieces) : "—"],
    [t("common.age"), s.age_label || "—"],
  ];

  return (
    <div>
      <button className="btn-ghost -ml-3 mb-2" onClick={() => (window.history.length > 1 ? navigate(-1) : navigate("/library"))}>
        <ArrowLeft className="h-4 w-4" /> {t("common.back")}
      </button>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,420px)_1fr]">
        <div className="card relative overflow-hidden">
          <div className="aspect-[4/3] bg-white p-6 dark:bg-neutral-800/40">
            <SetImage src={s.image} alt={s.name} className="h-full w-full" />
          </div>
          {me.permissions.upload && (
            <>
              <button className="icon-btn absolute right-2 top-2 bg-white/80 backdrop-blur dark:bg-neutral-900/80" onClick={() => imageInput.current?.click()} aria-label={t("set.changeImage")} title={t("set.changeImage")}>
                <ImagePlus className="h-5 w-5" />
              </button>
              <input ref={imageInput} type="file" accept="image/png,image/jpeg,image/webp,image/gif" className="hidden" onChange={(e) => e.target.files?.[0] && uploadImage(e.target.files[0])} />
            </>
          )}
        </div>

        <div className="min-w-0">
          {s.brand !== "LEGO" ? (
            <p className="text-xs font-semibold uppercase tracking-wider text-brand-600 dark:text-brand-400">{brandLine(s)}</p>
          ) : (
            s.theme && <p className="text-xs font-semibold uppercase tracking-wider text-brand-600 dark:text-brand-400">LEGO® {s.theme.replace(/^LEGO®?\s*/i, "")}</p>
          )}
          <h1 className="mt-1 text-2xl font-bold tracking-tight md:text-4xl">{s.name}</h1>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <label className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium">
              <OwnedCheckbox s={s} />
              {t("set.iOwnThis")}
            </label>
            {s.ownership === "wishlist" && <OwnershipBadge s={s} />}
            <BuildBadge status={s.build_status} />
          </div>
          <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
            {meta.map(([k, v]) => (
              <div key={k}>
                <dt className="text-xs text-neutral-500">{k}</dt>
                <dd className="font-medium">{v}</dd>
              </div>
            ))}
          </dl>
          <CategoryChips s={s} onChanged={invalidate} />
          {s.description && <p className="mt-5 whitespace-pre-line text-sm leading-relaxed text-neutral-600 dark:text-neutral-300">{s.description}</p>}
          <div className="mt-6 flex flex-wrap gap-2">
            {primary && (
              <Link to={`/read/${primary.id}${primary.progress ? `?page=${primary.progress.page}` : ""}`} className="btn-primary">
                <BookOpen className="h-4 w-4" /> {primary.progress ? t("set.continue") : t("set.startReading")}
              </Link>
            )}
            {hasProgress && (
              <button className="btn-secondary" onClick={() => setResetOpen(true)}>
                <RotateCcw className="h-4 w-4" /> {t("set.resetProgress")}
              </button>
            )}
            {s.instructions_url && (
              <a href={s.instructions_url} target="_blank" rel="noopener noreferrer" className="btn-secondary">
                <ExternalLink className="h-4 w-4" /> {t("common.external")}
              </a>
            )}
            {me.permissions.edit_catalog && (
              <>
                <button className="btn-secondary" onClick={() => setEditOpen(true)}>
                  <Pencil className="h-4 w-4" /> {t("set.edit")}
                </button>
                <button className="btn-danger" onClick={() => setDeleteOpen(true)}>
                  <Trash2 className="h-4 w-4" /> {t("set.delete")}
                </button>
              </>
            )}
          </div>
        </div>
      </div>

      <div className="mt-8 grid gap-6 xl:grid-cols-[1fr_400px]">
        <ManualsPanel s={s} onChanged={invalidate} />
        <div className="space-y-6">
          <CollectionPanel s={s} onChanged={invalidate} />
          <BuildPanel s={s} onChanged={invalidate} />
          <SessionsPanel setId={s.id} onChanged={invalidate} />
        </div>
      </div>

      <EditSetModal open={editOpen} onClose={() => setEditOpen(false)} s={s} onSaved={invalidate} />
      <ConfirmDialog open={resetOpen} onClose={() => setResetOpen(false)} title={t("set.resetProgress")} text={t("set.resetConfirm", { name: s.name })} confirmLabel={t("set.resetProgress")} busy={reset.isPending} onConfirm={() => reset.mutate()} />
      <ConfirmDialog open={deleteOpen} onClose={() => setDeleteOpen(false)} title={t("set.delete")} text={t("set.deleteConfirm", { number: s.set_number })} danger confirmLabel={t("common.delete")} busy={del.isPending} onConfirm={() => del.mutate()} />
    </div>
  );
}

function CategoryChips({ s, onChanged }: { s: SetDetail; onChanged: () => void }) {
  const { t, lang } = useI18n();
  const me = useMe();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const fetchCats = async () => {
    setBusy(true);
    try {
      const locale = localStorage.getItem("jenga.region") ?? (lang === "de" ? "de-de" : "en-us");
      const res = await api<{ found: number }>(`/discover/sets/${s.id}/categories`, { method: "POST", query: { locale } });
      toast(t("set.categoriesFound", { count: res.found }));
      onChanged();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    } finally {
      setBusy(false);
    }
  };
  if (!s.categories.length && !me.permissions.import) return null;
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2">
      {s.categories.map((c) => (
        <Link key={c.slug} to={`/library?category=${encodeURIComponent(c.slug)}`} className="chip">
          <Tag className="h-3 w-3" /> {c.name}
        </Link>
      ))}
      {me.permissions.import && s.brand === "LEGO" && /^\d{3,7}(-\d+)?$/.test(s.set_number) && (
        <button className="chip" onClick={fetchCats} disabled={busy}>
          {busy ? <Spinner className="h-3 w-3" /> : <RefreshCw className="h-3 w-3" />} {t("set.fetchCategories")}
        </button>
      )}
    </div>
  );
}

function ManualsPanel({ s, onChanged }: { s: SetDetail; onChanged: () => void }) {
  const { t, f } = useI18n();
  const me = useMe();
  return (
    <section className="card p-4 md:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{t("set.manuals")}</h2>
        <div className="flex flex-wrap gap-2">
          {me.permissions.import && s.brand === "LEGO" && (
            <Link to={`/discover?q=${encodeURIComponent(s.set_number)}`} className="btn-ghost">
              <Compass className="h-4 w-4" /> {t("set.findOnLego")}
            </Link>
          )}
          {me.permissions.upload && (
            <Link to={`/upload?set=${s.id}`} className="btn-secondary">
              <Upload className="h-4 w-4" /> {t("set.addManual")}
            </Link>
          )}
        </div>
      </div>
      {s.manuals.length === 0 ? (
        <p className="py-6 text-center text-sm text-neutral-500">{t("set.noManuals")}</p>
      ) : (
        <ul className="divide-y divide-neutral-100 dark:divide-neutral-800">
          {s.manuals.map((m) => (
            <ManualRow key={m.id} m={m} onChanged={onChanged} f={f} />
          ))}
        </ul>
      )}
    </section>
  );
}

function ManualRow({ m, onChanged, f }: { m: Manual; onChanged: () => void; f: ReturnType<typeof useI18n>["f"] }) {
  const { t } = useI18n();
  const me = useMe();
  const toast = useToast();
  const [menu, setMenu] = useState(false);
  const [edit, setEdit] = useState(false);
  const [confirmDel, setConfirmDel] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [replacing, setReplacing] = useState<number | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const coverRef = useRef<HTMLInputElement>(null);
  const [coverOk, setCoverOk] = useState(true);
  const pct = m.progress && m.page_count ? m.progress.page / m.page_count : 0;

  const replace = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    setReplacing(0);
    try {
      await uploadWithProgress(`/manuals/${m.id}/replace`, form, (l, tot) => setReplacing(l / tot)).promise;
      toast(t("set.replaceDone"));
      onChanged();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    } finally {
      setReplacing(null);
    }
  };
  const setCover = async (file: File | null) => {
    try {
      if (file) {
        const form = new FormData();
        form.append("file", file);
        await api(`/manuals/${m.id}/image`, { form });
      } else {
        await api(`/manuals/${m.id}/image`, { method: "DELETE" });
      }
      setCoverOk(true);
      onChanged();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const resetProgress = async () => {
    try {
      await api(`/manuals/${m.id}/progress`, { method: "DELETE" });
      toast(t("set.progressReset"));
      onChanged();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
    setConfirmReset(false);
  };
  const remove = async () => {
    try {
      await api(`/manuals/${m.id}`, { method: "DELETE" });
      onChanged();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
    setConfirmDel(false);
  };

  return (
    <li className="flex flex-wrap items-center gap-3 py-3">
      <Link to={`/read/${m.id}${m.progress ? `?page=${m.progress.page}` : ""}`} className="flex min-w-0 flex-1 items-center gap-3">
        <div className="relative flex h-20 w-16 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-neutral-200 bg-brand-50 text-xs font-bold text-brand-700 dark:border-neutral-700 dark:bg-brand-950/40 dark:text-brand-300">
          {coverOk ? (
            <img src={m.cover} alt="" loading="lazy" decoding="async" className="h-full w-full bg-white object-cover" onError={() => setCoverOk(false)} />
          ) : (
            m.booklet_number
          )}
          {coverOk && <span className="absolute bottom-0.5 right-0.5 rounded bg-neutral-900/75 px-1 text-[10px] text-white">{m.booklet_number}</span>}
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium">{m.name}</p>
          <p className="truncate text-xs text-neutral-500">
            {[m.page_count ? t("set.pages", { count: m.page_count }) : null, f.bytes(m.file_size), m.language || null].filter(Boolean).join(" · ")}
          </p>
          {m.description && <p className="truncate text-xs text-neutral-400">{m.description}</p>}
          {m.progress && <ProgressBar value={pct} className="mt-1.5 max-w-xs" />}
          {replacing !== null && <ProgressBar value={replacing} className="mt-1.5 max-w-xs" />}
        </div>
      </Link>
      <div className="flex items-center gap-1">
        <Link to={`/read/${m.id}${m.progress ? `?page=${m.progress.page}` : ""}`} className="btn-primary min-h-10 px-3">
          <BookOpen className="h-4 w-4" /> {m.progress ? t("set.resume", { page: m.progress.page }) : t("set.read")}
        </Link>
        {m.progress && (
          <button className="icon-btn" onClick={() => setConfirmReset(true)} aria-label={t("set.resetBooklet")} title={t("set.resetBooklet")}>
            <RotateCcw className="h-5 w-5" />
          </button>
        )}
        <a className="icon-btn" href={`/api/manuals/${m.id}/file?download=1`} aria-label={t("common.download")} title={t("common.download")}>
          <Download className="h-5 w-5" />
        </a>
        {m.source_url && (
          <a className="icon-btn" href={m.source_url} target="_blank" rel="noopener noreferrer" aria-label={t("set.originalPdf")} title={t("set.originalPdf")}>
            <ExternalLink className="h-5 w-5" />
          </a>
        )}
        {(me.permissions.upload || me.permissions.edit_catalog) && (
          <div className="relative">
            <button className="icon-btn" onClick={() => setMenu((v) => !v)} aria-label={t("common.edit")} aria-expanded={menu}>
              <MoreVertical className="h-5 w-5" />
            </button>
            {menu && (
              <div className="absolute right-0 z-20 mt-1 w-60 rounded-xl border border-neutral-200 bg-white p-1 shadow-lg dark:border-neutral-700 dark:bg-neutral-900" onMouseLeave={() => setMenu(false)}>
                {me.permissions.upload && (
                  <>
                    <button className="btn-ghost w-full justify-start" onClick={() => { setMenu(false); setEdit(true); }}>
                      <Pencil className="h-4 w-4" /> {t("common.rename")}
                    </button>
                    <button className="btn-ghost w-full justify-start" onClick={() => { setMenu(false); fileRef.current?.click(); }}>
                      <RefreshCw className="h-4 w-4" /> {t("common.replace")}
                    </button>
                    <button className="btn-ghost w-full justify-start" onClick={() => { setMenu(false); coverRef.current?.click(); }}>
                      <ImagePlus className="h-4 w-4" /> {t("set.bookletImage")}
                    </button>
                    {m.has_custom_cover && (
                      <button className="btn-ghost w-full justify-start" onClick={() => { setMenu(false); setCover(null); }}>
                        <ImageOff className="h-4 w-4" /> {t("set.bookletImageRemove")}
                      </button>
                    )}
                  </>
                )}
                {me.permissions.edit_catalog && (
                  <button className="btn-ghost w-full justify-start text-red-600" onClick={() => { setMenu(false); setConfirmDel(true); }}>
                    <Trash2 className="h-4 w-4" /> {t("common.delete")}
                  </button>
                )}
              </div>
            )}
          </div>
        )}
        <input ref={fileRef} type="file" accept="application/pdf,.pdf" className="hidden" onChange={(e) => e.target.files?.[0] && replace(e.target.files[0])} />
        <input ref={coverRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" className="hidden" onChange={(e) => { if (e.target.files?.[0]) setCover(e.target.files[0]); e.target.value = ""; }} />
      </div>
      <EditManualModal open={edit} onClose={() => setEdit(false)} m={m} onSaved={onChanged} />
      <ConfirmDialog open={confirmReset} onClose={() => setConfirmReset(false)} title={t("set.resetBooklet")} text={t("set.resetBookletConfirm", { name: m.name })} confirmLabel={t("set.resetBooklet")} onConfirm={resetProgress} />
      <ConfirmDialog open={confirmDel} onClose={() => setConfirmDel(false)} title={t("common.delete")} text={t("set.manualDeleteConfirm", { name: m.name })} danger confirmLabel={t("common.delete")} onConfirm={remove} />
    </li>
  );
}

function EditManualModal({ open, onClose, m, onSaved }: { open: boolean; onClose: () => void; m: Manual; onSaved: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [form, setForm] = useState({ name: m.name, booklet_number: m.booklet_number, language: m.language, description: m.description });
  useEffect(() => {
    if (open) setForm({ name: m.name, booklet_number: m.booklet_number, language: m.language, description: m.description });
  }, [open, m]);
  const save = async () => {
    try {
      await api(`/manuals/${m.id}`, { method: "PATCH", body: form });
      onSaved();
      onClose();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  return (
    <Modal open={open} onClose={onClose} title={t("set.renameManual")} footer={<><button className="btn-secondary" onClick={onClose}>{t("common.cancel")}</button><button className="btn-primary" onClick={save} disabled={!form.name.trim()}>{t("common.save")}</button></>}>
      <div className="space-y-4">
        <Field label={t("common.name")}><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("set.bookletNumber")}><input className="input" type="number" min={0} value={form.booklet_number} onChange={(e) => setForm({ ...form, booklet_number: Number(e.target.value) })} /></Field>
          <Field label={t("common.language")}><input className="input" value={form.language} maxLength={16} onChange={(e) => setForm({ ...form, language: e.target.value })} placeholder="de, en, …" /></Field>
        </div>
        <Field label={t("common.description")}><textarea className="input" rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

function CollectionPanel({ s, onChanged }: { s: SetDetail; onChanged: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [c, setC] = useState<Collection>(s.collection);
  const [dirty, setDirty] = useState(false);
  useEffect(() => {
    setC(s.collection);
    setDirty(false);
  }, [s.collection]);

  const save = async (patch: Partial<Collection>) => {
    try {
      const res = await api<Collection>(`/sets/${s.id}/collection`, { method: "PUT", body: patch });
      setC(res);
      setDirty(false);
      onChanged();
      toast(t("common.saved"));
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const upd = (patch: Partial<Collection>) => {
    setC({ ...c, ...patch });
    setDirty(true);
  };
  const moveToOwned = async () => {
    try {
      await api(`/sets/${s.id}/move-to-owned`, { method: "POST", body: {} });
      onChanged();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };

  return (
    <section className="card p-4 md:p-5">
      <h2 className="mb-3 text-lg font-semibold">{t("set.ownership")}</h2>
      <Segmented<Ownership>
        label={t("set.ownership")}
        value={c.ownership}
        onChange={(v) => save({ ownership: v })}
        options={(["not_owned", "owned", "wishlist"] as Ownership[]).map((o) => ({ value: o, label: t(`own.${o}` as MessageKey) }))}
      />
      {c.ownership === "owned" && (
        <div className="mt-4 grid grid-cols-2 gap-3">
          <Field label={t("set.purchaseDate")}><input className="input" type="date" value={c.purchase_date ?? ""} onChange={(e) => upd({ purchase_date: e.target.value || null })} /></Field>
          <Field label={t("set.quantity")}><input className="input" type="number" min={1} value={c.quantity} onChange={(e) => upd({ quantity: Math.max(1, Number(e.target.value)) })} /></Field>
          <Field label={t("set.price")}><input className="input" type="number" min={0} step="0.01" value={c.purchase_price ?? ""} onChange={(e) => upd({ purchase_price: e.target.value === "" ? null : Number(e.target.value) })} /></Field>
          <Field label={t("set.currency")}><input className="input uppercase" maxLength={8} value={c.currency} placeholder="EUR" onChange={(e) => upd({ currency: e.target.value.toUpperCase() })} /></Field>
          <div className="col-span-2"><Field label={t("set.location")}><input className="input" value={c.location} onChange={(e) => upd({ location: e.target.value })} /></Field></div>
          <div className="col-span-2"><Field label={t("common.notes")}><textarea className="input" rows={2} value={c.notes} onChange={(e) => upd({ notes: e.target.value })} /></Field></div>
        </div>
      )}
      {c.ownership === "wishlist" && (
        <div className="mt-4 space-y-3">
          <Field label={t("set.wishPriority")}>
            <select className="input" value={c.wishlist_priority} onChange={(e) => upd({ wishlist_priority: Number(e.target.value) })}>
              {[1, 2, 3, 4, 5].map((p) => <option key={p} value={p}>{p} · {t(`prio.${p}` as MessageKey)}</option>)}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("set.targetPrice")}><input className="input" type="number" min={0} step="0.01" value={c.target_price ?? ""} onChange={(e) => upd({ target_price: e.target.value === "" ? null : Number(e.target.value) })} /></Field>
            <Field label={t("set.currency")}><input className="input uppercase" maxLength={8} value={c.currency} placeholder="EUR" onChange={(e) => upd({ currency: e.target.value.toUpperCase() })} /></Field>
          </div>
          <Field label={t("set.wishNotes")}><textarea className="input" rows={2} value={c.wishlist_notes} onChange={(e) => upd({ wishlist_notes: e.target.value })} /></Field>
          <button className="btn-secondary w-full" onClick={moveToOwned}><Check className="h-4 w-4" /> {t("set.moveToOwned")}</button>
        </div>
      )}
      {dirty && (
        <div className="mt-4 flex justify-end">
          <button className="btn-primary" onClick={() => { const { wishlisted_at: _w, ...rest } = c; void _w; save(rest); }}>{t("common.save")}</button>
        </div>
      )}
    </section>
  );
}

function BuildPanel({ s, onChanged }: { s: SetDetail; onChanged: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [b, setB] = useState<Build>(s.build);
  const [dirty, setDirty] = useState(false);
  useEffect(() => {
    setB(s.build);
    setDirty(false);
  }, [s.build]);
  const save = async (patch: Partial<Build>) => {
    try {
      const res = await api<Build>(`/sets/${s.id}/build`, { method: "PUT", body: patch });
      setB(res);
      setDirty(false);
      onChanged();
      toast(t("common.saved"));
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const upd = (patch: Partial<Build>) => {
    setB({ ...b, ...patch });
    setDirty(true);
  };
  return (
    <section className="card p-4 md:p-5">
      <h2 className="mb-3 text-lg font-semibold">{t("set.buildStatus")}</h2>
      <div className="grid grid-cols-2 gap-2">
        {BUILD_STATUSES.map((st) => (
          <button key={st} onClick={() => save({ status: st as BuildStatus })} aria-pressed={b.status === st} className={`min-h-11 rounded-xl border px-3 text-left text-sm font-medium transition-colors ${b.status === st ? "border-brand-600 bg-brand-600 text-white" : "border-neutral-200 hover:bg-neutral-100 dark:border-neutral-700 dark:hover:bg-neutral-800"}`}>
            {t(`build.${st}` as MessageKey)}
          </button>
        ))}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <Field label={t("set.startedOn")}><input className="input" type="date" value={b.started_on ?? ""} onChange={(e) => upd({ started_on: e.target.value || null })} /></Field>
        <Field label={t("set.completedOn")}><input className="input" type="date" value={b.completed_on ?? ""} onChange={(e) => upd({ completed_on: e.target.value || null })} /></Field>
        {(b.status === "incomplete" || b.status === "partial" || b.missing_pieces) && (
          <div className="col-span-2"><Field label={t("set.missingPieces")}><textarea className="input" rows={2} placeholder={t("set.missingHint")} value={b.missing_pieces} onChange={(e) => upd({ missing_pieces: e.target.value })} /></Field></div>
        )}
        <div className="col-span-2"><Field label={t("common.notes")}><textarea className="input" rows={2} value={b.notes} onChange={(e) => upd({ notes: e.target.value })} /></Field></div>
      </div>
      {dirty && (
        <div className="mt-4 flex justify-end">
          <button className="btn-primary" onClick={() => save({ notes: b.notes, missing_pieces: b.missing_pieces, started_on: b.started_on, completed_on: b.completed_on })}>{t("common.save")}</button>
        </div>
      )}
    </section>
  );
}

function SessionsPanel({ setId, onChanged }: { setId: number; onChanged: () => void }) {
  const { t, f } = useI18n();
  const toast = useToast();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["sessions", setId], queryFn: () => api<SessionsInfo>(`/sets/${setId}/sessions`) });
  const [now, setNow] = useState(Date.now());
  const active = q.data?.active;
  useEffect(() => {
    if (active?.state !== "running") return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [active?.state]);

  const act = async (path: string, method = "POST") => {
    try {
      await api(path, { method });
      qc.invalidateQueries({ queryKey: ["sessions", setId] });
      onChanged();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const liveSeconds = active
    ? active.state === "running"
      ? Math.max(0, Math.floor((now - new Date(active.started_at).getTime()) / 1000) - active.paused_seconds)
      : active.duration_seconds
    : 0;

  return (
    <section className="card p-4 md:p-5">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold">{t("set.sessions")}</h2>
        {q.data && q.data.count > 0 && <span className="text-xs text-neutral-500">{t("set.sessionTotal", { count: q.data.count, time: f.duration(q.data.total_seconds) })}</span>}
      </div>
      {q.isLoading ? (
        <Spinner />
      ) : active ? (
        <div className="rounded-2xl bg-neutral-100 p-4 dark:bg-neutral-800">
          <div className="flex items-center gap-2 text-sm font-medium">
            <Timer className={`h-4 w-4 ${active.state === "running" ? "animate-pulse text-brand-600" : ""}`} />
            {active.state === "running" ? t("set.sessionRunning") : t("set.sessionPaused")}
          </div>
          <p className="my-2 font-mono text-3xl font-semibold tabular-nums">{f.duration(liveSeconds)}</p>
          <div className="flex flex-wrap gap-2">
            {active.state === "running" ? (
              <button className="btn-secondary" onClick={() => act(`/sessions/${active.id}/pause`)}><Pause className="h-4 w-4" /> {t("set.sessionPause")}</button>
            ) : (
              <button className="btn-secondary" onClick={() => act(`/sessions/${active.id}/resume`)}><Play className="h-4 w-4" /> {t("set.sessionResume")}</button>
            )}
            <button className="btn-primary" onClick={() => act(`/sessions/${active.id}/finish`)}><Square className="h-4 w-4" /> {t("set.sessionFinish")}</button>
          </div>
        </div>
      ) : (
        <button className="btn-secondary w-full" onClick={() => act(`/sets/${setId}/sessions`)}><Play className="h-4 w-4" /> {t("set.sessionStart")}</button>
      )}
      {q.data && q.data.sessions.filter((x) => x.state === "finished").length > 0 && (
        <ul className="mt-4 space-y-2">
          {q.data.sessions.filter((x) => x.state === "finished").slice(0, 10).map((x) => (
            <SessionRow key={x.id} id={x.id} started={x.started_at} duration={x.duration_seconds} notes={x.notes} setId={setId} />
          ))}
        </ul>
      )}
    </section>
  );
}

function SessionRow({ id, started, duration, notes, setId }: { id: number; started: string; duration: number; notes: string; setId: number }) {
  const { t, f } = useI18n();
  const qc = useQueryClient();
  const [text, setText] = useState(notes);
  const saveNotes = async () => {
    if (text === notes) return;
    await api(`/sessions/${id}`, { method: "PATCH", body: { notes: text } });
    qc.invalidateQueries({ queryKey: ["sessions", setId] });
  };
  const del = async () => {
    await api(`/sessions/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["sessions", setId] });
  };
  return (
    <li className="rounded-xl border border-neutral-100 p-2 text-sm dark:border-neutral-800">
      <div className="flex items-center justify-between gap-2">
        <span className="text-neutral-500">{f.dateTime(started)}</span>
        <span className="flex items-center gap-1">
          <span className="font-mono font-medium tabular-nums">{f.duration(duration)}</span>
          <button className="icon-btn h-9 w-9" onClick={del} aria-label={t("common.delete")}><Trash2 className="h-4 w-4" /></button>
        </span>
      </div>
      <input className="input mt-1 min-h-9 text-xs" value={text} onChange={(e) => setText(e.target.value)} onBlur={saveNotes} placeholder={t("common.notes")} aria-label={t("common.notes")} />
    </li>
  );
}

function EditSetModal({ open, onClose, s, onSaved }: { open: boolean; onClose: () => void; s: SetDetail; onSaved: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const init = () => ({
    name: s.name, brand: s.brand, theme: s.theme, subtheme: s.subtheme, year: s.year?.toString() ?? "", pieces: s.pieces?.toString() ?? "",
    age_label: s.age_label, age_min: s.age_min?.toString() ?? "", description: s.description, keywords: s.keywords, instructions_url: s.instructions_url ?? "",
    categories: s.categories.map((c) => c.name).join(", "),
  });
  const [form, setForm] = useState(init);
  useEffect(() => {
    if (open) setForm(init());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  const save = async () => {
    try {
      await api(`/sets/${s.id}`, {
        method: "PATCH",
        body: {
          ...form,
          year: form.year ? Number(form.year) : null,
          pieces: form.pieces ? Number(form.pieces) : null,
          age_min: form.age_min ? Number(form.age_min) : form.age_label ? parseFloat(form.age_label.replace(",", ".").replace("½", ".5")) || null : null,
          instructions_url: form.instructions_url || null,
          categories: form.categories
            .split(",")
            .map((n) => n.trim())
            .filter(Boolean)
            .map((name) => ({ name, slug: s.categories.find((c) => c.name.toLowerCase() === name.toLowerCase())?.slug })),
        },
      });
      onSaved();
      onClose();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    }
  };
  const inp = (k: keyof ReturnType<typeof init>, label: string, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <Field label={label}><input className="input" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} {...props} /></Field>
  );
  return (
    <Modal open={open} onClose={onClose} title={t("set.edit")} wide footer={<><button className="btn-secondary" onClick={onClose}>{t("common.cancel")}</button><button className="btn-primary" onClick={save} disabled={!form.name.trim()}>{t("common.save")}</button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="sm:col-span-2">{inp("name", t("common.name"))}</div>
        <div className="sm:col-span-2"><Field label={t("set.brand")} hint={t("set.brandHint")}><input className="input" value={form.brand} onChange={(e) => setForm({ ...form, brand: e.target.value })} /></Field></div>
        {inp("theme", t("common.theme"))}
        {inp("subtheme", t("common.subtheme"))}
        {inp("year", t("common.year"), { type: "number", min: 1932, max: 2100 })}
        {inp("pieces", t("lib.sort.pieces"), { type: "number", min: 0 })}
        {inp("age_label", t("set.ageLabel"), { placeholder: "8+" })}
        {inp("age_min", t("common.age"), { type: "number", min: 0, step: 0.5 })}
        <div className="sm:col-span-2">{inp("instructions_url", t("set.instructionsUrl"), { type: "url" })}</div>
        <div className="sm:col-span-2">{inp("keywords", t("set.keywords"))}</div>
        <div className="sm:col-span-2"><Field label={t("set.categories")} hint={t("set.categoriesHint")}><input className="input" value={form.categories} onChange={(e) => setForm({ ...form, categories: e.target.value })} /></Field></div>
        <div className="sm:col-span-2"><Field label={t("common.description")}><textarea className="input" rows={4} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field></div>
      </div>
    </Modal>
  );
}

