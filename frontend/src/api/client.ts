/**
 * Typed openapi-fetch client with single-flight JWT refresh middleware.
 *
 * Clones outbound Request objects in `onRequest` so that a 401 retry can
 * safely replay POST/PATCH JSON bodies after refreshing the access token.
 */
import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "@/api/schema";
import { useAuthStore } from "@/stores/authStore";

const requestClones = new WeakMap<Request, Request>();
let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const { refreshToken, setAccessToken, clearSession } = useAuthStore.getState();
  if (!refreshToken) {
    clearSession();
    return null;
  }

  const res = await fetch("/api/v1/auth/token/refresh/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh: refreshToken }),
  });

  if (!res.ok) {
    clearSession();
    return null;
  }

  const data = (await res.json()) as { access: string; refresh?: string };
  setAccessToken(data.access, data.refresh);
  return data.access;
}

const jwtAuthMiddleware: Middleware = {
  async onRequest({ request }) {
    const url = new URL(request.url, window.location.origin);
    const isAuthExchange =
      url.pathname.endsWith("/api/v1/auth/token/") ||
      url.pathname.endsWith("/api/v1/auth/token/refresh/");

    if (!isAuthExchange) {
      requestClones.set(request, request.clone());
      const token = useAuthStore.getState().accessToken;
      if (token) {
        request.headers.set("Authorization", `Bearer ${token}`);
      }
    }
    return request;
  },

  async onResponse({ request, response }) {
    if (response.status !== 401) {
      return response;
    }

    const url = new URL(request.url, window.location.origin);
    if (url.pathname.includes("/api/v1/auth/token")) {
      return response;
    }

    const cloned = requestClones.get(request);
    if (!cloned) {
      return response;
    }

    if (!refreshInFlight) {
      refreshInFlight = refreshAccessToken().finally(() => {
        refreshInFlight = null;
      });
    }
    const newAccess = await refreshInFlight;
    if (!newAccess) {
      return response;
    }

    cloned.headers.set("Authorization", `Bearer ${newAccess}`);
    return fetch(cloned);
  },
};

export const api = createClient<paths>({ baseUrl: "" });
api.use(jwtAuthMiddleware);

export interface ApiErrorShape {
  code?: string;
  detail?: string;
  provider?: string;
  missing_env_vars?: string[];
}

export function extractApiErrorMessage(error: unknown, fallback = "Request failed"): string {
  if (error && typeof error === "object") {
    const obj = error as ApiErrorShape & Record<string, unknown>;
    if (typeof obj.detail === "string" && obj.detail.length > 0) {
      return obj.detail;
    }
    const firstKey = Object.keys(obj)[0];
    if (firstKey) {
      const val = obj[firstKey];
      if (Array.isArray(val) && typeof val[0] === "string") {
        return `${firstKey}: ${val[0]}`;
      }
    }
  }
  return fallback;
}

/** RFC 9457 problem+json as sent by the backend, plus the legacy `detail`-only shape. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: { field: string; message: string }[];

  constructor(status: number, body: unknown, fallback: string) {
    const obj = (body && typeof body === "object" ? body : {}) as Record<string, unknown>;
    const errors = Array.isArray(obj.errors) ? obj.errors : [];
    const fieldErrors = errors.flatMap((e) =>
      e && typeof e === "object" && "field" in e && "message" in e
        ? [{ field: String((e as { field: unknown }).field), message: String((e as { message: unknown }).message) }]
        : [],
    );
    const first = fieldErrors[0];
    super(first ? `${first.field}: ${first.message}` : extractApiErrorMessage(obj, fallback));
    this.status = status;
    this.code = typeof obj.code === "string" ? obj.code : "";
    this.fieldErrors = fieldErrors;
  }
}

async function authorizedFetch(path: string, init: RequestInit): Promise<Response> {
  const build = (token: string | null): RequestInit => {
    const headers = new Headers(init.headers);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return { ...init, headers };
  };
  let res = await fetch(path, build(useAuthStore.getState().accessToken));
  if (res.status === 401) {
    refreshInFlight ??= refreshAccessToken().finally(() => {
      refreshInFlight = null;
    });
    const token = await refreshInFlight;
    if (token) res = await fetch(path, build(token));
  }
  return res;
}

function withQuery(path: string, query?: Record<string, unknown>): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
}

async function parse<T>(res: Response, fallback: string): Promise<T> {
  const text = await res.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = { detail: text.slice(0, 200) };
    }
  }
  if (!res.ok) throw new ApiError(res.status, body, fallback);
  return body as T;
}

export async function get<T>(path: string, query?: Record<string, unknown>): Promise<T> {
  return parse<T>(await authorizedFetch(withQuery(path, query), { method: "GET" }), "Request failed");
}

export interface SendOptions {
  idempotencyKey?: string;
  form?: FormData;
}

export async function send<T>(
  method: "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  body?: unknown,
  options: SendOptions = {},
): Promise<T> {
  const headers = new Headers();
  if (options.idempotencyKey) headers.set("Idempotency-Key", options.idempotencyKey);
  let payload: BodyInit | undefined;
  if (options.form) {
    payload = options.form;
  } else if (body !== undefined) {
    headers.set("Content-Type", "application/json");
    payload = JSON.stringify(body);
  }
  return parse<T>(await authorizedFetch(path, { method, headers, body: payload }), "Request failed");
}

/** Download a binary response (xlsx, csv) through the authenticated channel. */
export async function download(path: string, filename: string): Promise<void> {
  const res = await authorizedFetch(path, { method: "GET" });
  if (!res.ok) throw new ApiError(res.status, await res.json().catch(() => ({})), "Download failed");
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
