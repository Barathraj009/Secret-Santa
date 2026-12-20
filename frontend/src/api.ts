const BASE: string = (import.meta.env.VITE_API_URL as string) ?? "http://localhost:3001";
const KEY = "ss_token";

export const session = {
  get token() { return localStorage.getItem(KEY); },
  set(t: string | null) { t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY); },
};

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(BASE + path, {
    method,
    headers: { "Content-Type": "application/json", ...(session.token ? { Authorization: `Bearer ${session.token}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = res.status === 204 ? null : await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && session.token) { session.set(null); location.hash = "#/login"; }
    throw new Error((data && data.error) || "Request failed");
  }
  return data as T;
}
