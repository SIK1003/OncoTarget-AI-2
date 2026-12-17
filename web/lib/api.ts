const STORAGE_KEY = "oncotarget.analysis";
const TOKEN_KEY = "oncotarget.token";
const HISTORY_KEY = "oncotarget.history";

// Storage can be blocked, full or hold hand-edited text. None of that may crash a page.
// Values that cannot be stored are kept in memory until the tab closes.
const memory = new Map<string, string>();

function store(name: "localStorage" | "sessionStorage"): Storage | null {
  try {
    return typeof window === "undefined" ? null : window[name];
  } catch {
    return null;
  }
}

function read(key: string, name: "localStorage" | "sessionStorage" = "localStorage"): string | null {
  const held = memory.get(key);
  if (held !== undefined) return held;
  try {
    return store(name)?.getItem(key) ?? null;
  } catch {
    return null;
  }
}

function write(key: string, value: string, name: "localStorage" | "sessionStorage" = "localStorage"): boolean {
  try {
    const target = store(name);
    if (!target) return false;
    target.setItem(key, value);
    return true;
  } catch {
    remove(key, name); // never leave an older value behind to be shown as current
    return false;
  }
}

function remove(key: string, name: "localStorage" | "sessionStorage" = "localStorage") {
  try {
    store(name)?.removeItem(key);
  } catch {
    // storage is unavailable; there is nothing to remove
  }
}

export function apiBase(): string {
  return (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
}

export function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = { "X-OncoTarget-Client": "web" };
  if (typeof window !== "undefined") {
    const token = read(TOKEN_KEY);
    if (token) headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

export function errorDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return fallback;
}

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(`${apiBase()}${path}`, { headers: authHeaders() });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorDetail(body, `Request failed (${response.status})`));
  return body as T;
}

export async function apiDelete<T>(path: string): Promise<T> {
  const response = await fetch(`${apiBase()}${path}`, { method: "DELETE", headers: authHeaders() });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorDetail(body, `Request failed (${response.status})`));
  return body as T;
}

export async function apiPut<T>(path: string, payload: unknown): Promise<T> {
  const response = await fetch(`${apiBase()}${path}`, {
    method: "PUT",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorDetail(body, `Request failed (${response.status})`));
  return body as T;
}

export async function apiPost<T>(path: string, payload: unknown): Promise<T> {
  const response = await fetch(`${apiBase()}${path}`, {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorDetail(body, `Request failed (${response.status})`));
  return body as T;
}

export type StoredAnalysis<T> = {
  savedAt: string;
  analysis: T;
};

export function saveAnalysis(value: unknown) {
  const encoded = JSON.stringify({ savedAt: new Date().toISOString(), analysis: value });
  memory.delete(STORAGE_KEY);
  const local = write(STORAGE_KEY, encoded);
  const session = write(STORAGE_KEY, encoded, "sessionStorage");
  if (!local && !session) memory.set(STORAGE_KEY, encoded);
  window.dispatchEvent(new Event("oncotarget-analysis"));
}

export function loadAnalysis<T>(): StoredAnalysis<T> | null {
  if (typeof window === "undefined") return null;
  const raw = read(STORAGE_KEY) || read(STORAGE_KEY, "sessionStorage");
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as StoredAnalysis<T> | T;
    if (parsed && typeof parsed === "object" && "analysis" in parsed && "savedAt" in parsed) {
      return parsed as StoredAnalysis<T>;
    }
    return { savedAt: "", analysis: parsed as T };
  } catch {
    return null;
  }
}

export function readHistory(): string[] {
  try {
    const parsed: unknown = JSON.parse(read(HISTORY_KEY) || "[]");
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

export function pushHistory(query: string) {
  const next = JSON.stringify([query, ...readHistory().filter((item) => item !== query)].slice(0, 8));
  memory.delete(HISTORY_KEY);
  if (!write(HISTORY_KEY, next)) memory.set(HISTORY_KEY, next);
}

export function hasToken(): boolean {
  return typeof window !== "undefined" && Boolean(read(TOKEN_KEY));
}

export const AUTH_EVENT = "oncotarget-auth";

export function saveToken(token: string) {
  memory.delete(TOKEN_KEY);
  if (!write(TOKEN_KEY, token)) memory.set(TOKEN_KEY, token);
  if (typeof window !== "undefined") window.dispatchEvent(new Event(AUTH_EVENT));
}

export function clearToken() {
  memory.delete(TOKEN_KEY);
  remove(TOKEN_KEY);
  if (typeof window !== "undefined") window.dispatchEvent(new Event(AUTH_EVENT));
}
