import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { UploadCloud, FileText, X, CheckCircle2, AlertCircle, Loader2, Ban } from "lucide-react";
import { api, ApiError, uploadWithProgress, type UploadHandle } from "../lib/api";
import { useI18n } from "../i18n";
import type { Paged, SetDetail, SetSummary } from "../lib/types";
import { Field, PageHeader, ProgressBar, Segmented } from "../components/ui";
import { errorMessage } from "../lib/errors";

type Status = "pending" | "uploading" | "done" | "error" | "cancelled";
interface Item {
  id: string;
  file: File;
  name: string;
  booklet: string;
  language: string;
  description: string;
  status: Status;
  progress: number;
  error?: string;
  setId?: number;
}

let counter = 0;

export default function UploadPage() {
  const { t, f } = useI18n();
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const [mode, setMode] = useState<"existing" | "new">(params.get("set") ? "existing" : "existing");
  const [setId, setSetId] = useState<number | null>(params.get("set") ? Number(params.get("set")) : null);
  const [newSet, setNewSet] = useState({ brand: "LEGO", number: "", name: "", theme: "", year: "", pieces: "", age: "", owned: false });
  const isLego = !newSet.brand.trim() || newSet.brand.trim().toLowerCase() === "lego";
  const [items, setItems] = useState<Item[]>([]);
  const [dragging, setDragging] = useState(false);
  const [running, setRunning] = useState(false);
  const [formError, setFormError] = useState("");
  const handle = useRef<UploadHandle<unknown> | null>(null);
  const cancelled = useRef(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const addFiles = (files: FileList | File[]) => {
    const list = Array.from(files).filter((file) => file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf"));
    setItems((xs) => [
      ...xs,
      ...list.map((file) => ({
        id: `${Date.now()}-${counter++}`,
        file,
        name: file.name.replace(/\.pdf$/i, ""),
        booklet: "",
        language: "",
        description: "",
        status: "pending" as Status,
        progress: 0,
      })),
    ]);
  };
  const update = (id: string, patch: Partial<Item>) => setItems((xs) => xs.map((x) => (x.id === id ? { ...x, ...patch } : x)));

  const start = async () => {
    setFormError("");
    if (mode === "existing" && !setId) return setFormError(t("up.needSet"));
    if (mode === "new" && ((isLego && !newSet.number.trim()) || !newSet.name.trim())) return setFormError(t("up.needSet"));
    setRunning(true);
    cancelled.current = false;
    let targetId = mode === "existing" ? setId : null;
    for (const item of items) {
      if (cancelled.current) break;
      if (item.status === "done") continue;
      const form = new FormData();
      form.append("file", item.file);
      form.append("name", item.name);
      if (item.booklet) form.append("booklet_number", item.booklet);
      form.append("language", item.language);
      form.append("description", item.description);
      if (targetId) form.append("set_id", String(targetId));
      else {
        form.append("new_set_brand", newSet.brand.trim() || "LEGO");
        form.append("new_set_number", newSet.number.trim());
        form.append("new_set_name", newSet.name.trim());
        form.append("new_set_theme", newSet.theme.trim());
        if (newSet.year) form.append("new_set_year", newSet.year);
        if (newSet.pieces) form.append("new_set_pieces", newSet.pieces);
        form.append("new_set_age", newSet.age.trim());
        if (newSet.owned) form.append("new_set_owned", "true");
      }
      update(item.id, { status: "uploading", progress: 0, error: undefined });
      const h = uploadWithProgress<{ set_id: number }>("/manuals/upload", form, (l, tot) => update(item.id, { progress: l / tot }));
      handle.current = h as UploadHandle<unknown>;
      try {
        const res = await h.promise;
        targetId = targetId ?? res.set_id;
        update(item.id, { status: "done", progress: 1, setId: res.set_id });
      } catch (e) {
        if (e instanceof ApiError && e.code === "aborted") update(item.id, { status: "cancelled" });
        else if (e instanceof ApiError && e.code === "invalid_pdf") update(item.id, { status: "error", error: `${t("up.invalid")}: ${e.message_detail}` });
        else if (e instanceof ApiError && e.status === 413) update(item.id, { status: "error", error: t("up.tooLarge") });
        else if (e instanceof ApiError && e.code === "duplicate_pdf") {
          const d = e.detail as { name: string; set_number: string };
          update(item.id, { status: "error", error: t("up.status.duplicate", { name: d.name, number: d.set_number }) });
        } else update(item.id, { status: "error", error: errorMessage(e, t) });
      }
    }
    handle.current = null;
    setRunning(false);
    if (targetId && mode === "new") {
      setMode("existing");
      setSetId(targetId);
    }
    for (const key of ["sets", "set", "dashboard", "facets", "categories"]) qc.invalidateQueries({ queryKey: [key] });
  };

  const cancel = () => {
    cancelled.current = true;
    handle.current?.abort();
  };

  const doneSetId = items.find((i) => i.status === "done")?.setId;
  const pending = items.filter((i) => i.status !== "done").length;

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title={t("up.title")} subtitle={t("up.subtitle")} />

      <section className="card mb-6 p-4 md:p-5">
        <p className="label">{t("up.target")}</p>
        <Segmented value={mode} onChange={setMode} options={[{ value: "existing", label: t("up.existing") }, { value: "new", label: t("up.new") }]} />
        <div className="mt-4">
          {mode === "existing" ? (
            <SetPicker value={setId} onChange={setSetId} />
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <Field label={t("set.brand")} hint={t("set.brandHint")}><input className="input" value={newSet.brand} onChange={(e) => setNewSet({ ...newSet, brand: e.target.value })} /></Field>
              </div>
              <Field label={isLego ? t("common.number") : `${t("common.number")} (${t("common.optional")})`}><input className="input" value={newSet.number} onChange={(e) => setNewSet({ ...newSet, number: e.target.value })} placeholder="40650" pattern="[A-Za-z0-9._\-]+" /></Field>
              <Field label={t("common.name")}><input className="input" value={newSet.name} onChange={(e) => setNewSet({ ...newSet, name: e.target.value })} /></Field>
              <Field label={t("common.theme")}><input className="input" value={newSet.theme} onChange={(e) => setNewSet({ ...newSet, theme: e.target.value })} /></Field>
              <Field label={t("common.year")}><input className="input" type="number" min={1932} max={2100} value={newSet.year} onChange={(e) => setNewSet({ ...newSet, year: e.target.value })} /></Field>
              <Field label={t("lib.sort.pieces")}><input className="input" type="number" min={0} value={newSet.pieces} onChange={(e) => setNewSet({ ...newSet, pieces: e.target.value })} /></Field>
              <Field label={t("common.age")}><input className="input" value={newSet.age} onChange={(e) => setNewSet({ ...newSet, age: e.target.value })} placeholder="8+" /></Field>
              <label className="flex min-h-11 items-center gap-2 text-sm font-medium sm:col-span-2">
                <input type="checkbox" checked={newSet.owned} onChange={(e) => setNewSet({ ...newSet, owned: e.target.checked })} className="h-5 w-5 accent-emerald-600" />
                {t("set.iOwnThis")}
              </label>
            </div>
          )}
        </div>
      </section>

      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
        className={`flex flex-col items-center justify-center gap-3 rounded-3xl border-2 border-dashed px-6 py-10 text-center transition-colors ${dragging ? "border-brand-500 bg-brand-50 dark:bg-brand-950/30" : "border-neutral-300 dark:border-neutral-700"}`}
      >
        <UploadCloud className="h-10 w-10 text-brand-600" />
        <p className="hidden font-medium sm:block">{t("up.drop")}</p>
        <p className="hidden text-sm text-neutral-500 sm:block">{t("up.or")}</p>
        <button className="btn-primary" onClick={() => inputRef.current?.click()}>{t("up.choose")}</button>
        <input ref={inputRef} type="file" accept="application/pdf,.pdf" multiple className="hidden" onChange={(e) => { if (e.target.files) addFiles(e.target.files); e.target.value = ""; }} />
      </div>

      {items.length > 0 && (
        <section className="mt-6">
          <h2 className="mb-3 text-lg font-semibold">{t("up.files")}</h2>
          <ul className="space-y-3">
            {items.map((it, idx) => (
              <li key={it.id} className="card p-4">
                <div className="flex items-start gap-3">
                  <FileText className="mt-1 h-6 w-6 shrink-0 text-brand-600" />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <p className="truncate text-sm font-medium">{it.file.name}</p>
                      <span className="shrink-0 text-xs text-neutral-500">{f.bytes(it.file.size)}</span>
                    </div>
                    {it.status === "pending" || it.status === "error" || it.status === "cancelled" ? (
                      <div className="mt-2 grid gap-2 sm:grid-cols-[2fr_1fr_1fr]">
                        <input className="input" value={it.name} onChange={(e) => update(it.id, { name: e.target.value })} aria-label={t("common.name")} placeholder={t("common.name")} disabled={running} />
                        <input className="input" type="number" min={0} value={it.booklet} placeholder={`${t("set.bookletNumber")} (${idx + 1})`} aria-label={t("set.bookletNumber")} onChange={(e) => update(it.id, { booklet: e.target.value })} disabled={running} />
                        <input className="input" value={it.language} maxLength={16} placeholder={t("common.language")} aria-label={t("common.language")} onChange={(e) => update(it.id, { language: e.target.value })} disabled={running} />
                        <input className="input sm:col-span-3" value={it.description} placeholder={`${t("common.description")} (${t("common.optional")})`} aria-label={t("common.description")} onChange={(e) => update(it.id, { description: e.target.value })} disabled={running} />
                      </div>
                    ) : null}
                    {it.status === "uploading" && <ProgressBar value={it.progress} className="mt-2" />}
                    <div className="mt-2 flex items-center gap-1.5 text-xs">
                      {it.status === "done" && <><CheckCircle2 className="h-4 w-4 text-emerald-600" /> {t("up.status.done")}</>}
                      {it.status === "uploading" && <><Loader2 className="h-4 w-4 animate-spin text-brand-600" /> {t("up.status.uploading")} {Math.round(it.progress * 100)}%</>}
                      {it.status === "error" && <><AlertCircle className="h-4 w-4 text-red-600" /> <span className="text-red-600">{it.error}</span></>}
                      {it.status === "cancelled" && <><Ban className="h-4 w-4 text-neutral-400" /> {t("up.status.cancelled")}</>}
                      {it.status === "pending" && <span className="text-neutral-500">{t("up.status.pending")}</span>}
                    </div>
                  </div>
                  {!running && it.status !== "done" && (
                    <button className="icon-btn" onClick={() => setItems((xs) => xs.filter((x) => x.id !== it.id))} aria-label={t("up.remove")}>
                      <X className="h-5 w-5" />
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
          {formError && <p className="mt-3 text-sm text-red-600" role="alert">{formError}</p>}
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            {doneSetId && !running && <Link to={`/sets/${doneSetId}`} className="btn-secondary">{t("up.goToSet")}</Link>}
            {running ? (
              <button className="btn-secondary" onClick={cancel}><Ban className="h-4 w-4" /> {t("up.cancelAll")}</button>
            ) : (
              pending > 0 && <button className="btn-primary" onClick={start}><UploadCloud className="h-4 w-4" /> {t("up.start", { count: pending })}</button>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

function SetPicker({ value, onChange }: { value: number | null; onChange: (id: number | null) => void }) {
  const { t } = useI18n();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const selected = useQuery({ queryKey: ["set", value], queryFn: () => api<SetDetail>(`/sets/${value}`), enabled: !!value });
  const results = useQuery({
    queryKey: ["set-picker", q],
    queryFn: () => api<Paged<SetSummary>>("/sets", { query: { q, page_size: 8, sort: "name" } }),
    enabled: open,
  });
  useEffect(() => {
    if (value) setOpen(false);
  }, [value]);
  if (value && selected.data)
    return (
      <div className="flex items-center justify-between gap-2 rounded-xl border border-neutral-200 p-3 dark:border-neutral-700">
        <div className="min-w-0">
          <p className="truncate font-medium">{selected.data.name}</p>
          <p className="text-xs text-neutral-500">#{selected.data.set_number} · {selected.data.manuals.length} PDF</p>
        </div>
        <button className="icon-btn" onClick={() => onChange(null)} aria-label={t("common.clear")}><X className="h-5 w-5" /></button>
      </div>
    );
  return (
    <div className="relative">
      <input className="input" value={q} placeholder={t("up.pickSet")} onFocus={() => setOpen(true)} onChange={(e) => { setQ(e.target.value); setOpen(true); }} aria-label={t("up.pickSet")} />
      {open && results.data && (
        <ul className="absolute z-20 mt-1 max-h-72 w-full overflow-y-auto rounded-xl border border-neutral-200 bg-white p-1 shadow-lg dark:border-neutral-700 dark:bg-neutral-900">
          {results.data.items.length === 0 && <li className="px-3 py-2 text-sm text-neutral-500">{t("lib.empty")}</li>}
          {results.data.items.map((s) => (
            <li key={s.id}>
              <button className="flex min-h-11 w-full items-center justify-between gap-2 rounded-lg px-3 text-left text-sm hover:bg-neutral-100 dark:hover:bg-neutral-800" onClick={() => onChange(s.id)}>
                <span className="truncate">{s.name}</span>
                <span className="shrink-0 text-xs text-neutral-500">#{s.set_number}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
