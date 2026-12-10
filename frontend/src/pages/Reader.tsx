import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import * as pdfjs from "pdfjs-dist";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import {
  ArrowLeft, ChevronLeft, ChevronRight, ZoomIn, ZoomOut, MoveHorizontal, Maximize, Minimize, Download, Expand, BookCopy,
} from "lucide-react";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import { useMe } from "../lib/auth";
import type { Progress } from "../lib/types";
import { Spinner } from "../components/ui";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

interface ManualInfo {
  id: number;
  name: string;
  page_count: number | null;
  set: { id: number; set_number: string; name: string };
  siblings: { id: number; name: string; booklet_number: number; page_count: number | null }[];
  progress: Progress | null;
}

type ZoomMode = "width" | "page" | "custom";
const MIN_ZOOM = 0.25;
const MAX_ZOOM = 6;

export default function ReaderPage() {
  const { manualId } = useParams();
  const id = Number(manualId);
  const [params] = useSearchParams();
  const info = useQuery({ queryKey: ["manual", id], queryFn: () => api<ManualInfo>(`/manuals/${id}`), staleTime: 0 });
  if (info.isLoading || !info.data)
    return (
      <div className="flex h-screen items-center justify-center bg-neutral-900">
        <Spinner />
      </div>
    );
  const startPage = Number(params.get("page")) || info.data.progress?.page || 1;
  return <Viewer key={id} info={info.data} startPage={startPage} />;
}

function Viewer({ info, startPage }: { info: ManualInfo; startPage: number }) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const me = useMe();
  const simple = me.ui_mode === "simple";
  // In the simple interface "back" always returns to the booklet tiles.
  const backTo = simple ? "/" : `/sets/${info.set.id}`;
  const rootRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const renderTask = useRef<RenderTask | null>(null);
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [error, setError] = useState(false);
  const [page, setPage] = useState(startPage);
  const [mode, setMode] = useState<ZoomMode>(info.progress?.zoom_mode ?? "width");
  const [zoom, setZoom] = useState(info.progress?.zoom ?? 1);
  const [effectiveScale, setEffectiveScale] = useState(1);
  const [rendering, setRendering] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [pageInput, setPageInput] = useState(String(startPage));
  const [showBooklets, setShowBooklets] = useState(false);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const total = doc?.numPages ?? info.page_count ?? 0;

  // Load document (streamed with HTTP range requests).
  useEffect(() => {
    let cancelled = false;
    const task = pdfjs.getDocument({ url: `/api/manuals/${info.id}/file`, withCredentials: true, disableAutoFetch: true, rangeChunkSize: 1 << 18 });
    task.promise.then(
      (d) => {
        if (cancelled) return;
        setDoc(d);
        setPage((p) => Math.min(Math.max(1, p), d.numPages));
      },
      () => !cancelled && setError(true),
    );
    return () => {
      cancelled = true;
      task.destroy();
    };
  }, [info.id]);

  // Track container size.
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Render page.
  useEffect(() => {
    if (!doc || !size.w) return;
    let cancelled = false;
    (async () => {
      setRendering(true);
      try {
        const pg = await doc.getPage(page);
        if (cancelled) return;
        const base = pg.getViewport({ scale: 1 });
        const pad = 16;
        let scale = zoom;
        if (mode === "width") scale = (size.w - pad) / base.width;
        else if (mode === "page") scale = Math.min((size.w - pad) / base.width, (size.h - pad) / base.height);
        scale = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, scale));
        setEffectiveScale(scale);
        const viewport = pg.getViewport({ scale });
        const ratio = Math.min(window.devicePixelRatio || 1, 3);
        const canvas = canvasRef.current!;
        canvas.width = Math.floor(viewport.width * ratio);
        canvas.height = Math.floor(viewport.height * ratio);
        canvas.style.width = `${Math.floor(viewport.width)}px`;
        canvas.style.height = `${Math.floor(viewport.height)}px`;
        renderTask.current?.cancel();
        const task = pg.render({ canvas, viewport, transform: ratio !== 1 ? [ratio, 0, 0, ratio, 0, 0] : undefined });
        renderTask.current = task;
        await task.promise;
      } catch (e) {
        if (!(e instanceof Error && e.name === "RenderingCancelledException")) console.warn(e);
      } finally {
        if (!cancelled) setRendering(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [doc, page, mode, zoom, size]);

  // Prefetch next page.
  useEffect(() => {
    if (doc && page < doc.numPages) doc.getPage(page + 1).catch(() => undefined);
  }, [doc, page]);

  // Persist progress (debounced).
  useEffect(() => {
    setPageInput(String(page));
    if (!doc) return;
    const id = setTimeout(() => {
      api(`/manuals/${info.id}/progress`, { method: "PUT", body: { page, zoom: mode === "custom" ? zoom : effectiveScale, zoom_mode: mode } }).catch(() => undefined);
    }, 600);
    return () => clearTimeout(id);
  }, [page, zoom, mode, doc, info.id, effectiveScale]);

  const go = useCallback((p: number) => {
    setPage((cur) => {
      const next = Math.min(Math.max(1, p), total || cur);
      if (next !== cur) scrollRef.current?.scrollTo({ top: 0 });
      return next;
    });
  }, [total]);
  const zoomBy = useCallback((factor: number) => {
    setZoom(Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, effectiveScale * factor)));
    setMode("custom");
  }, [effectiveScale]);

  const toggleFullscreen = useCallback(() => {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined);
    else rootRef.current?.requestFullscreen?.().catch(() => undefined);
  }, []);
  useEffect(() => {
    const onFs = () => setFullscreen(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", onFs);
    return () => document.removeEventListener("fullscreenchange", onFs);
  }, []);

  // Keyboard controls.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.metaKey || e.ctrlKey || e.altKey) return;
      const el = scrollRef.current;
      const atBottom = el ? el.scrollTop + el.clientHeight >= el.scrollHeight - 4 : true;
      switch (e.key) {
        case "ArrowRight":
        case "PageDown":
          e.preventDefault();
          go(page + 1);
          break;
        case "ArrowLeft":
        case "PageUp":
          e.preventDefault();
          go(page - 1);
          break;
        case " ":
          if (atBottom) {
            e.preventDefault();
            go(page + (e.shiftKey ? -1 : 1));
          }
          break;
        case "Home":
          go(1);
          break;
        case "End":
          go(total);
          break;
        case "+":
        case "=":
          zoomBy(1.2);
          break;
        case "-":
          zoomBy(1 / 1.2);
          break;
        case "w":
        case "W":
          setMode("width");
          break;
        case "p":
        case "P":
          setMode("page");
          break;
        case "f":
        case "F":
          toggleFullscreen();
          break;
        case "Escape":
          if (!document.fullscreenElement) navigate(backTo);
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, page, total, zoomBy, toggleFullscreen, navigate, backTo]);

  // Touch: swipe to change page (when not zoomed in horizontally), pinch to zoom.
  const touch = useRef<{ x: number; y: number; t: number; dist?: number; scale?: number } | null>(null);
  const onTouchStart = (e: React.TouchEvent) => {
    if (e.touches.length === 2) {
      const [a, b] = [e.touches[0], e.touches[1]];
      touch.current = { x: 0, y: 0, t: Date.now(), dist: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY), scale: effectiveScale };
    } else if (e.touches.length === 1) {
      touch.current = { x: e.touches[0].clientX, y: e.touches[0].clientY, t: Date.now() };
    }
  };
  const onTouchMove = (e: React.TouchEvent) => {
    const s = touch.current;
    if (s?.dist && e.touches.length === 2 && canvasRef.current) {
      const [a, b] = [e.touches[0], e.touches[1]];
      const ratio = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) / s.dist;
      canvasRef.current.style.transform = `scale(${ratio})`;
      canvasRef.current.style.transformOrigin = "center top";
    }
  };
  const onTouchEnd = (e: React.TouchEvent) => {
    const s = touch.current;
    touch.current = null;
    if (!s) return;
    if (s.dist && canvasRef.current) {
      const m = /scale\(([\d.]+)\)/.exec(canvasRef.current.style.transform);
      canvasRef.current.style.transform = "";
      if (m) {
        setZoom(Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, (s.scale ?? 1) * Number(m[1]))));
        setMode("custom");
      }
      return;
    }
    const tch = e.changedTouches[0];
    const dx = tch.clientX - s.x;
    const dy = tch.clientY - s.y;
    const el = scrollRef.current;
    const canScrollX = el ? el.scrollWidth > el.clientWidth + 4 : false;
    if (!canScrollX && Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5 && Date.now() - s.t < 600) go(page + (dx < 0 ? 1 : -1));
  };

  const tb = "icon-btn text-neutral-200 hover:bg-white/10 dark:hover:bg-white/10";
  return (
    <div ref={rootRef} className="fixed inset-0 z-50 flex flex-col bg-neutral-900 text-white">
      <header className="flex h-14 shrink-0 items-center gap-1 border-b border-white/10 px-2">
        <Link to={backTo} className={tb} aria-label={t("common.back")}>
          <ArrowLeft className="h-5 w-5" />
        </Link>
        <div className="min-w-0 flex-1 px-1">
          <p className="truncate text-sm font-semibold">{info.set.name}</p>
          <p className="truncate text-xs text-neutral-400">#{info.set.set_number} · {info.name}</p>
        </div>
        {info.siblings.length > 1 && (
          <div className="relative">
            <button className={tb} onClick={() => setShowBooklets((v) => !v)} aria-label={t("reader.booklets")} title={t("reader.booklets")}>
              <BookCopy className="h-5 w-5" />
            </button>
            {showBooklets && (
              <div className="absolute right-0 top-12 z-10 w-64 rounded-xl border border-white/10 bg-neutral-800 p-1 shadow-xl">
                {info.siblings.map((s) => (
                  <Link key={s.id} to={`/read/${s.id}`} onClick={() => setShowBooklets(false)} className={`flex min-h-11 items-center justify-between gap-2 rounded-lg px-3 text-sm hover:bg-white/10 ${s.id === info.id ? "text-brand-400" : ""}`}>
                    <span className="truncate">{s.name}</span>
                    {s.page_count && <span className="text-xs text-neutral-400">{s.page_count}</span>}
                  </Link>
                ))}
              </div>
            )}
          </div>
        )}
        {!simple && <a className={tb} href={`/api/manuals/${info.id}/file?download=1`} aria-label={t("reader.download")} title={t("reader.download")}>
          <Download className="h-5 w-5" />
        </a>}
        <button className={tb} onClick={toggleFullscreen} aria-label={fullscreen ? t("reader.exitFullscreen") : t("reader.fullscreen")} title={fullscreen ? t("reader.exitFullscreen") : t("reader.fullscreen")}>
          {fullscreen ? <Minimize className="h-5 w-5" /> : <Maximize className="h-5 w-5" />}
        </button>
      </header>

      <div
        ref={scrollRef}
        className="relative flex-1 overflow-auto overscroll-contain"
        style={{ touchAction: "pan-x pan-y" }}
        onTouchStart={onTouchStart}
        onTouchMove={onTouchMove}
        onTouchEnd={onTouchEnd}
        onDoubleClick={() => setMode(mode === "width" ? "page" : "width")}
      >
        {error ? (
          <div className="flex h-full items-center justify-center p-6 text-center text-sm text-neutral-300">{t("reader.error")}</div>
        ) : (
          <div className="flex min-h-full min-w-fit items-start justify-center p-2">
            <canvas ref={canvasRef} className="bg-white shadow-2xl" aria-label={t("common.pageOf", { page, total })} />
          </div>
        )}
        {(!doc || rendering) && !error && (
          <div className="pointer-events-none absolute right-3 top-3">
            <Spinner className="text-white" />
          </div>
        )}
        {/* Large invisible tap zones for page turning on touch devices */}
        <button className="absolute inset-y-0 left-0 w-[12%] opacity-0 sm:hidden" onClick={() => go(page - 1)} aria-label={t("reader.prev")} tabIndex={-1} />
        <button className="absolute inset-y-0 right-0 w-[12%] opacity-0 sm:hidden" onClick={() => go(page + 1)} aria-label={t("reader.next")} tabIndex={-1} />
      </div>

      <footer className="safe-bottom shrink-0 border-t border-white/10 bg-neutral-900">
        <div className="flex items-center gap-1 px-2 py-1">
          <button className={tb} onClick={() => go(page - 1)} disabled={page <= 1} aria-label={t("reader.prev")}>
            <ChevronLeft className="h-6 w-6" />
          </button>
          <form
            className="flex items-center gap-1 text-sm"
            onSubmit={(e) => {
              e.preventDefault();
              go(Number(pageInput) || page);
              (document.activeElement as HTMLElement)?.blur();
            }}
          >
            <input className="h-10 w-14 rounded-lg border border-white/20 bg-white/5 text-center text-sm tabular-nums" inputMode="numeric" value={pageInput} onChange={(e) => setPageInput(e.target.value.replace(/\D/g, ""))} aria-label={t("reader.goTo")} />
            <span className="whitespace-nowrap text-neutral-400">/ {total || "…"}</span>
          </form>
          <button className={tb} onClick={() => go(page + 1)} disabled={page >= total} aria-label={t("reader.next")}>
            <ChevronRight className="h-6 w-6" />
          </button>
          <div className="flex-1" />
          <button className={tb} onClick={() => zoomBy(1 / 1.2)} aria-label={t("reader.zoomOut")} title={t("reader.zoomOut")}>
            <ZoomOut className="h-5 w-5" />
          </button>
          <span className="hidden w-12 text-center text-xs tabular-nums text-neutral-400 sm:block">{Math.round(effectiveScale * 100)}%</span>
          <button className={tb} onClick={() => zoomBy(1.2)} aria-label={t("reader.zoomIn")} title={t("reader.zoomIn")}>
            <ZoomIn className="h-5 w-5" />
          </button>
          <button className={`${tb} ${mode === "width" ? "bg-white/15" : ""}`} onClick={() => setMode("width")} aria-label={t("reader.fitWidth")} title={t("reader.fitWidth")} aria-pressed={mode === "width"}>
            <MoveHorizontal className="h-5 w-5" />
          </button>
          <button className={`${tb} ${mode === "page" ? "bg-white/15" : ""}`} onClick={() => setMode("page")} aria-label={t("reader.fitPage")} title={t("reader.fitPage")} aria-pressed={mode === "page"}>
            <Expand className="h-5 w-5" />
          </button>
        </div>
        {total > 0 && (
          <input
            type="range"
            min={1}
            max={total}
            value={page}
            onChange={(e) => go(Number(e.target.value))}
            className="block h-6 w-full cursor-pointer accent-brand-600 px-3 pb-1"
            aria-label={t("reader.goTo")}
          />
        )}
        <p className="hidden pb-1 text-center text-[10px] text-neutral-500 lg:block">{t("reader.keys")}</p>
      </footer>
    </div>
  );
}
