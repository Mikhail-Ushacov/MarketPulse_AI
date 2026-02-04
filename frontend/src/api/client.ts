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