import type { Tokens } from "./types";

const API_BASE = import.meta.env.VITE_API_URL ?? "";
const KEY = "vocahire.tokens";

export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string, public fields?: { field: string; message: string }[]) {
    super(message);
  }
}

export const tokenStore = {
  get(): Tokens | null {
    try {
      const raw = localStorage.getItem(KEY);
      return raw ? (JSON.parse(raw) as Tokens) : null;
    } catch {
      return null;
    }
  },
  set(t: Tokens | null) {
    try {
      if (t) localStorage.setItem(KEY, JSON.stringify(t));
      else localStorage.removeItem(KEY);
    } catch {
      /* storage unavailable: session-only login */
    }
  },
};

let refreshing: Promise<boolean> | null = null;

async function refreshTokens(): Promise<boolean> {
  const t = tokenStore.get();
  if (!t) return false;
  refreshing ??= fetch(`${API_BASE}/api/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: t.refresh_token }),
  })
    .then(async (r) => {
      if (!r.ok) return false;
      tokenStore.set((await r.json()) as Tokens);
      return true;
    })
    .catch(() => false)
    .finally(() => setTimeout(() => (refreshing = null), 0));
  return refreshing;
}

async function parseError(r: Response): Promise<ApiError> {
  let message = `Request failed (${r.status})`;
  let code: string | undefined;
  let fields: ApiError["fields"];
  try {
    const body = await r.json();
    const d = body.detail;
    if (typeof d === "string") message = d;
    else if (d && typeof d === "object") {
      message = d.message ?? message;
      code = d.code;
    }
    if (Array.isArray(body.errors)) {
      fields = body.errors;
      message = body.errors.map((e: { field: string; message: string }) => `${e.field}: ${e.message}`).join("; ");
    }
  } catch {
    /* non-JSON error */
  }
  if (r.status === 429) message = "Too many requests. Please wait a minute and try again.";
  return new ApiError(r.status, message, code, fields);
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown; raw?: boolean } = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  const t = tokenStore.get();
  if (t) headers.set("Authorization", `Bearer ${t.access_token}`);
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  let r: Response;
  try {
    r = await fetch(`${API_BASE}${path}`, { ...init, headers, body });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (r.status === 401 && retry && t && (await refreshTokens())) return api<T>(path, init, false);
  if (r.status === 401 && t) {
    tokenStore.set(null);
    window.dispatchEvent(new Event("vocahire:logout"));
  }
  if (!r.ok) throw await parseError(r);
  if (init.raw) return r as unknown as T;
  if (r.status === 204) return undefined as T;
  return (await r.json()) as T;
}

export function wsUrl(path: string): string {
  if (API_BASE) return API_BASE.replace(/^http/, "ws") + path;
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}${path}`;
}

export async function downloadFile(path: string, filename: string) {
  const r = await api<Response>(path, { raw: true });
  const blob = await r.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export { refreshTokens };
