export class ApiError extends Error {
  status: number;
  code: string;
  detail: unknown;
  constructor(status: number, detail: unknown) {
    const code =
      typeof detail === "string"
        ? detail
        : detail && typeof detail === "object" && "code" in detail
          ? String((detail as { code: unknown }).code)
          : `http_${status}`;
    super(code);
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
  get message_detail(): string {
    if (this.detail && typeof this.detail === "object" && "detail" in this.detail) {
      const d = (this.detail as { detail: unknown }).detail;
      if (typeof d === "string") return d;
    }
    return "";
  }
}

let unauthorizedHandler: (() => void) | null = null;
export function onUnauthorized(fn: () => void) {
  unauthorizedHandler = fn;
}

type Query = Record<string, string | number | boolean | null | undefined | (string | number)[]>;

export function qs(params: Query): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, String(x)));
    else sp.append(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; query?: Query; form?: FormData } = {}): Promise<T> {
  const method = opts.method ?? (opts.body !== undefined || opts.form ? "POST" : "GET");
  const headers: Record<string, string> = { "X-Requested-With": "jenga", Accept: "application/json" };
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await fetch(`/api${path}${opts.query ? qs(opts.query) : ""}`, { method, headers, body, credentials: "same-origin" });
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = undefined;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch {
    data = text;
  }
  if (!res.ok) {
    const detail = data && typeof data === "object" && "detail" in data ? (data as { detail: unknown }).detail : data;
    if (res.status === 401 && !path.startsWith("/auth/login") && unauthorizedHandler) unauthorizedHandler();
    throw new ApiError(res.status, detail);
  }
  return data as T;
}

export interface UploadHandle<T> {
  promise: Promise<T>;
  abort: () => void;
}

/** Multipart upload with progress reporting and cancellation (XHR, since fetch has no upload progress). */
export function uploadWithProgress<T>(path: string, form: FormData, onProgress: (loaded: number, total: number) => void): UploadHandle<T> {
  const xhr = new XMLHttpRequest();
  const promise = new Promise<T>((resolve, reject) => {
    xhr.open("POST", `/api${path}`);
    xhr.setRequestHeader("X-Requested-With", "jenga");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded, e.total);
    };
    xhr.onload = () => {
      let data: unknown = undefined;
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : undefined;
      } catch {
        data = xhr.responseText;
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as T);
      else {
        const detail = data && typeof data === "object" && "detail" in data ? (data as { detail: unknown }).detail : data;
        reject(new ApiError(xhr.status, detail));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, "network_error"));
    xhr.onabort = () => reject(new ApiError(0, "aborted"));
    xhr.send(form);
  });
  return { promise, abort: () => xhr.abort() };
}
