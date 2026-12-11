import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, ExternalLink, CheckSquare, Square, Plus, Download, Library as LibraryIcon, RefreshCw, Info, Layers, Tag } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { useI18n } from "../i18n";
import type { Booklet, DiscoverSet } from "../lib/types";
import { ConfirmDialog, EmptyState, ErrorState, Loading, PageHeader, Spinner, Modal } from "../components/ui";
import { SetImage } from "../components/SetCard";
import ImportJobs from "../components/ImportJobs";
import { useToast } from "../components/Toast";
import { errorMessage } from "../lib/errors";

const REGIONS = ["de-de", "de-at", "de-ch", "en-us", "en-gb"];
const LEGO_URL = /^https:\/\/([a-z0-9-]+\.)*lego\.com\/.+\.pdf(\?.*)?$/i;

export default function DiscoverPage() {
  const { t, lang } = useI18n();
  const [params, setParams] = useSearchParams();
  const [input, setInput] = useState(params.get("q") ?? "");
  const [locale, setLocale] = useState(() => localStorage.getItem("jenga.region") ?? (lang === "de" ? "de-de" : "en-us"));
  const q = params.get("q") ?? "";
  const [selected, setSelected] = useState<string | null>(null);
  const [bulkSel, setBulkSel] = useState<Set<string>>(new Set());
  const toggleBulk = (n: string) =>
    setBulkSel((s) => {
      const next = new Set(s);
      if (next.has(n)) next.delete(n);
      else next.add(n);
      return next;
    });

  useEffect(() => {
    localStorage.setItem("jenga.region", locale);
  }, [locale]);

  const results = useQuery({
    queryKey: ["discover-search", q, locale],
    queryFn: () => api<{ results: DiscoverSet[] }>("/discover/search", { query: { q, locale } }),
    enabled: q.length > 0,
    staleTime: 5 * 60_000,
  });

  useEffect(() => {
    const r = results.data?.results;
    if (r && r.length === 1) setSelected(r[0].set_number);
  }, [results.data]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setSelected(null);
    setParams(input.trim() ? { q: input.trim() } : {});
  };

  return (
    <div>
      <PageHeader title={t("disc.title")} subtitle={t("disc.subtitle")} />
      <form onSubmit={submit} className="mb-6 flex flex-wrap gap-2">
        <div className="relative min-w-0 flex-1 basis-64">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-400" />
          <input className="input pl-9" value={input} onChange={(e) => setInput(e.target.value)} placeholder={t("disc.placeholder")} aria-label={t("common.search")} autoFocus />
        </div>
        <select className="input w-auto" value={locale} onChange={(e) => setLocale(e.target.value)} aria-label={t("disc.region")} title={t("disc.region")}>
          {REGIONS.map((r) => <option key={r} value={r}>{r.toUpperCase()}</option>)}
        </select>
        <button className="btn-primary" disabled={!input.trim()}>
          <Search className="h-4 w-4" /> {t("common.search")}
        </button>
      </form>

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <div className="min-w-0 space-y-6">
          {q && (results.isLoading ? (
            <Loading />
          ) : results.error ? (
            <ErrorState error={errorMessage(results.error, t)} onRetry={() => results.refetch()} />
          ) : !results.data?.results.length ? (
            <EmptyState text={`${t("disc.noResults")} ${t("disc.tipNumber")}`} />
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {results.data.results.map((r) => (
                <div key={r.set_number} className="relative">
                <button onClick={() => setSelected(r.set_number)} className={`card flex w-full items-center gap-3 p-3 pr-12 text-left transition ${selected === r.set_number ? "ring-2 ring-brand-600" : "hover:shadow-md"}`}>
                  <div className="h-16 w-20 shrink-0 overflow-hidden rounded-lg bg-white dark:bg-neutral-800">
                    {r.image_url ? <img src={r.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" className="h-full w-full object-contain" /> : <SetImage src={null} alt="" className="h-full w-full" />}
                  </div>
                  <div className="min-w-0">
                    <p className="truncate font-medium">{r.name || `#${r.set_number}`}</p>
                    <p className="text-xs text-neutral-500">#{r.set_number}{r.year ? ` · ${r.year}` : ""}{r.age_label ? ` · ${r.age_label}` : ""}</p>
                    {r.local_set_id && <p className="mt-0.5 inline-flex items-center gap-1 text-xs font-medium text-emerald-600"><LibraryIcon className="h-3 w-3" /> {t("disc.inLibrary")}</p>}
                  </div>
                </button>
                <button className="icon-btn absolute right-1 top-1/2 -translate-y-1/2" onClick={() => toggleBulk(r.set_number)} aria-pressed={bulkSel.has(r.set_number)} aria-label={t("disc.selectSet")} title={t("disc.selectSet")}>
                  {bulkSel.has(r.set_number) ? <CheckSquare className="h-5 w-5 text-brand-600" /> : <Square className="h-5 w-5 text-neutral-400" />}
                </button>
                </div>
              ))}
            </div>
          ))}
          {bulkSel.size > 0 && (
            <div className="flex justify-end">
              <BulkConfirmButton numbers={[...bulkSel]} locale={locale} label={t("disc.bulkSelected", { count: bulkSel.size })} onDone={() => setBulkSel(new Set())} />
            </div>
          )}
          {selected && <SetImporter key={`${selected}-${locale}`} setNumber={selected} locale={locale} />}
          <BulkPanel locale={locale} />
          {!q && (
            <div className="card flex gap-3 p-4 text-sm text-neutral-600 dark:text-neutral-300">
              <Info className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
              <p>{t("disc.tipNumber")}</p>
            </div>
          )}
        </div>
        <aside>
          <h2 className="mb-3 text-lg font-semibold">{t("disc.jobs")}</h2>
          <ImportJobs limit={10} />
        </aside>
      </div>
    </div>
  );
}

function parseNumbers(text: string): { valid: string[]; invalid: string[] } {
  const valid: string[] = [];
  const invalid: string[] = [];
  for (const raw of text.split(/[\s,;]+/).map((x) => x.trim()).filter(Boolean)) {
    const m = /^#?(\d{3,7})(?:-\d{1,2})?$/.exec(raw);
    if (m) {
      if (!valid.includes(m[1])) valid.push(m[1]);
    } else invalid.push(raw);
  }
  return { valid, invalid };
}

function BulkConfirmButton({ numbers, locale, label, onDone }: { numbers: string[]; locale: string; label: string; onDone: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [includeImage, setIncludeImage] = useState(true);
  const [includeAdditional, setIncludeAdditional] = useState(true);
  const [owned, setOwned] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      const res = await api<{ invalid: string[] }>("/discover/bulk-import", {
        body: { set_numbers: numbers, locale, include_image: includeImage, include_additional: includeAdditional, mark_owned: owned },
      });
      toast(t("disc.queued"));
      if (res.invalid.length) toast(t("disc.bulkInvalid", { list: res.invalid.join(", ") }), "error");
      qc.invalidateQueries({ queryKey: ["imports"] });
      setOpen(false);
      onDone();
    } catch (e) {
      toast(errorMessage(e, t), "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <button className="btn-primary" disabled={numbers.length === 0} onClick={() => setOpen(true)}>
        <Download className="h-4 w-4" /> {label}
      </button>
      <ConfirmDialog open={open} onClose={() => setOpen(false)} title={t("disc.bulk")} text={t("disc.bulkConfirm", { count: numbers.length })} confirmLabel={t("disc.bulkStart", { count: numbers.length })} busy={busy} onConfirm={run}>
        <p className="mt-3 font-mono text-xs text-neutral-500">{numbers.join(", ")}</p>
        <label className="mt-3 flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" checked={includeAdditional} onChange={(e) => setIncludeAdditional(e.target.checked)} className="h-5 w-5 accent-brand-600" />
          {t("disc.bulkAdditional")}
        </label>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" checked={includeImage} onChange={(e) => setIncludeImage(e.target.checked)} className="h-5 w-5 accent-brand-600" />
          {t("disc.includeImage")}
        </label>
        <label className="flex min-h-11 items-center gap-2 text-sm font-medium">
          <input type="checkbox" checked={owned} onChange={(e) => setOwned(e.target.checked)} className="h-5 w-5 accent-emerald-600" />
          {t("set.iOwnThis")}
        </label>
      </ConfirmDialog>
    </>
  );
}

function BulkPanel({ locale }: { locale: string }) {
  const { t } = useI18n();
  const [text, setText] = useState("");
  const { valid, invalid } = parseNumbers(text);
  return (
    <details className="card p-4 md:p-5">
      <summary className="flex min-h-11 cursor-pointer items-center gap-2 font-semibold">
        <Layers className="h-5 w-5 text-brand-600" /> {t("disc.bulk")}
      </summary>
      <p className="mt-2 text-sm text-neutral-500">{t("disc.bulkText")}</p>
      <label className="mt-3 block">
        <span className="label">{t("disc.bulkNumbers")}</span>
        <textarea className="input font-mono" rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder={t("disc.bulkPlaceholder")} />
      </label>
      {invalid.length > 0 && <p className="mt-1 text-xs text-red-600">{t("disc.bulkInvalid", { list: invalid.join(", ") })}</p>}
      <div className="mt-3 flex justify-end">
        <BulkConfirmButton numbers={valid.slice(0, 100)} locale={locale} label={t("disc.bulkStart", { count: Math.min(valid.length, 100) })} onDone={() => setText("")} />
      </div>
    </details>
  );
}

function SetImporter({ setNumber, locale }: { setNumber: string; locale: string }) {
  const { t, f } = useI18n();
  const toast = useToast();
  const qc = useQueryClient();
  const [refresh, setRefresh] = useState(0);
  const details = useQuery({
    queryKey: ["discover-set", setNumber, locale, refresh],
    queryFn: () => api<DiscoverSet>(`/discover/sets/${setNumber}`, { query: { locale, refresh: refresh > 0 ? true : undefined } }),
    retry: false,
  });
  const [extra, setExtra] = useState<Booklet[]>([]);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [urlOpen, setUrlOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [includeImage, setIncludeImage] = useState(true);
  const [owned, setOwned] = useState(false);
  const [busy, setBusy] = useState(false);

  const notFound = details.error instanceof ApiError && details.error.status === 404;
  const info: DiscoverSet | undefined = details.data ?? (notFound ? {
    set_number: setNumber, name: "", theme: "", subtheme: "", year: null, pieces: null, age_label: "", age_min: null, description: "",
    image_url: null, instructions_url: `https://www.lego.com/${locale}/service/building-instructions/${setNumber}`, provider: "lego", booklets: [], details_loaded: false, local_set_id: null,
  } : undefined);
  const booklets = useMemo(() => [...(info?.booklets ?? []), ...extra], [info, extra]);
  const selectable = booklets.filter((b) => !b.in_library);

  const toggle = (u: string) => setChosen((s) => {
    const n = new Set(s);
    if (n.has(u)) n.delete(u);
    else n.add(u);
    return n;
  });

  const addUrl = () => {
    const u = url.trim();
    if (!LEGO_URL.test(u)) {
      toast(t("disc.urlInvalid"), "error");
      return;
    }
    if (!booklets.some((b) => b.url === u)) {
      const n = booklets.length + 1;
      setExtra((xs) => [...xs, { url: u, name: t("set.booklet", { n }), booklet_number: n, language: "", description: "", cover_url: null, size_bytes: null, additional: false }]);
    }
    setChosen((s) => new Set(s).add(u));
    setUrl("");
    setUrlOpen(false);
  };

  const doImport = async (metaOnly = false) => {
    if (!info) return;
    setBusy(true);
    try {
      const sel = metaOnly ? [] : booklets.filter((b) => chosen.has(b.url));
      await api("/discover/import", {
        body: {
          set_number: setNumber,
          locale,
          include_image: includeImage,
          mark_owned: owned,
          booklets: sel.map((b) => ({ url: b.url, name: b.name, booklet_number: b.booklet_number, language: b.language })),
          metadata: {
            set_number: setNumber, name: info.name || `LEGO ${setNumber}`, theme: info.theme, subtheme: info.subtheme, year: info.year, pieces: info.pieces,
            age_label: info.age_label, age_min: info.age_min, description: info.description, image_url: info.image_url, instructions_url: info.instructions_url,
          },
        },
      });
      toast(t("disc.queued"));
      setChosen(new Set());
      setConfirm(false);
      qc.invalidateQueries({ queryKey: ["imports"] });
      setTimeout(() => qc.invalidateQueries({ queryKey: ["discover-set", setNumber] }), 3000);
    } catch (e) {
      toast(errorMessage(e, t), "error");
    } finally {
      setBusy(false);
    }
  };

  if (details.isLoading)
    return (
      <div className="card flex items-center gap-2 p-6 text-sm text-neutral-500">
        <Spinner /> {t("disc.loadingDetails")}
      </div>
    );
  if (details.error && !notFound) return <ErrorState error={errorMessage(details.error, t)} onRetry={() => details.refetch()} />;
  if (!info) return null;

  return (
    <section className="card overflow-hidden">
      <div className="flex flex-col gap-4 p-4 sm:flex-row md:p-5">
        <div className="h-40 w-full shrink-0 overflow-hidden rounded-xl bg-white sm:w-52 dark:bg-neutral-800">
          {info.image_url ? <img src={info.image_url} alt={info.name} referrerPolicy="no-referrer" className="h-full w-full object-contain p-2" /> : <SetImage src={null} alt="" className="h-full w-full" />}
        </div>
        <div className="min-w-0 flex-1">
          {info.theme && <p className="text-xs font-semibold uppercase tracking-wide text-brand-600">{info.theme}</p>}
          <h2 className="text-xl font-semibold">{info.name || `#${setNumber}`}</h2>
          <p className="text-sm text-neutral-500">
            {[info.age_label, `#${info.set_number}`, info.pieces != null ? t("common.pieces", { count: f.number(info.pieces) }) : null, info.year].filter(Boolean).join(" · ")}
          </p>
          {info.categories && info.categories.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {info.categories.map((c) => (
                <span key={c.slug} className="chip min-h-7 cursor-default"><Tag className="h-3 w-3" /> {c.name}</span>
              ))}
            </div>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            {info.instructions_url && (
              <a href={info.instructions_url} target="_blank" rel="noopener noreferrer" className="btn-secondary min-h-10">
                <ExternalLink className="h-4 w-4" /> {t("common.external")}
              </a>
            )}
            {info.local_set_id && (
              <Link to={`/sets/${info.local_set_id}`} className="btn-secondary min-h-10">
                <LibraryIcon className="h-4 w-4" /> {t("disc.openSet")}
              </Link>
            )}
            <button className="btn-ghost min-h-10" onClick={() => setRefresh((r) => r + 1)}>
              <RefreshCw className="h-4 w-4" /> {t("disc.refresh")}
            </button>
          </div>
        </div>
      </div>

      <div className="border-t border-neutral-100 p-4 dark:border-neutral-800 md:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">{t("disc.selectBooklets")}</h3>
          {selectable.length > 0 && (
            <div className="flex gap-1">
              <button className="btn-ghost min-h-9 text-xs" onClick={() => setChosen(new Set(selectable.map((b) => b.url)))}>{t("disc.selectAll")}</button>
              <button className="btn-ghost min-h-9 text-xs" onClick={() => setChosen(new Set())}>{t("disc.selectNone")}</button>
            </div>
          )}
        </div>
        {booklets.length === 0 ? (
          <p className="text-sm text-neutral-500">{t("disc.noBooklets")}</p>
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2">
            {booklets.map((b) => {
              const on = chosen.has(b.url);
              return (
                <li key={b.url}>
                  <label className={`flex min-h-16 cursor-pointer items-center gap-3 rounded-xl border p-2 transition-colors ${b.in_library ? "cursor-default border-emerald-200 bg-emerald-50/50 dark:border-emerald-900 dark:bg-emerald-950/20" : on ? "border-brand-600 bg-brand-50/60 dark:bg-brand-950/30" : "border-neutral-200 hover:bg-neutral-50 dark:border-neutral-700 dark:hover:bg-neutral-800"}`}>
                    <input type="checkbox" className="sr-only" checked={on} disabled={b.in_library} onChange={() => toggle(b.url)} />
                    {b.in_library ? <CheckSquare className="h-5 w-5 shrink-0 text-emerald-600" /> : on ? <CheckSquare className="h-5 w-5 shrink-0 text-brand-600" /> : <Square className="h-5 w-5 shrink-0 text-neutral-400" />}
                    {b.cover_url && <img src={b.cover_url} alt="" loading="lazy" referrerPolicy="no-referrer" className="h-12 w-10 shrink-0 rounded object-cover" />}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{b.additional ? t("disc.additional") : b.name}</p>
                      <p className="truncate text-xs text-neutral-500">{[b.description, b.size_bytes ? f.bytes(b.size_bytes) : null].filter(Boolean).join(" · ") || b.url.split("/").pop()}</p>
                      {b.in_library && <p className="text-xs font-medium text-emerald-600">{t("disc.inLibrary")}</p>}
                    </div>
                    <a href={b.url} target="_blank" rel="noopener noreferrer" className="icon-btn h-9 w-9" onClick={(e) => e.stopPropagation()} aria-label={t("set.originalPdf")}>
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button className="btn-ghost" onClick={() => setUrlOpen(true)}>
            <Plus className="h-4 w-4" /> {t("disc.manualUrl")}
          </button>
          <div className="flex-1" />
          {!info.local_set_id && (
            <button className="btn-secondary" disabled={busy || !info.name} onClick={() => doImport(true)}>
              {t("disc.importMetaOnly")}
            </button>
          )}
          <button className="btn-primary" disabled={chosen.size === 0 || busy} onClick={() => setConfirm(true)}>
            <Download className="h-4 w-4" /> {t("disc.import", { count: chosen.size })}
          </button>
        </div>
      </div>

      <Modal open={urlOpen} onClose={() => setUrlOpen(false)} title={t("disc.manualUrl")} footer={<><button className="btn-secondary" onClick={() => setUrlOpen(false)}>{t("common.cancel")}</button><button className="btn-primary" onClick={addUrl} disabled={!url.trim()}>{t("disc.addUrl")}</button></>}>
        <input className="input" type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.lego.com/cdn/product-assets/product.bi.core.pdf/…" />
        <p className="mt-2 text-xs text-neutral-500">{t("disc.manualUrlHint")}</p>
      </Modal>

      <ConfirmDialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title={t("disc.confirmTitle")}
        text={t("disc.confirmText", { count: chosen.size, number: setNumber, name: info.name })}
        confirmLabel={t("disc.import", { count: chosen.size })}
        busy={busy}
        onConfirm={() => doImport(false)}
      >
        <label className="mt-4 flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" checked={includeImage} onChange={(e) => setIncludeImage(e.target.checked)} className="h-5 w-5 accent-brand-600" />
          {t("disc.includeImage")}
        </label>
        <label className="flex min-h-11 items-center gap-2 text-sm font-medium">
          <input type="checkbox" checked={owned} onChange={(e) => setOwned(e.target.checked)} className="h-5 w-5 accent-emerald-600" />
          {t("set.iOwnThis")}
        </label>
      </ConfirmDialog>
    </section>
  );
}
