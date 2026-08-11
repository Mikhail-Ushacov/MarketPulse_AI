/**
 * Data hooks for the console. Reads go through React Query; every mutation invalidates
 * the keys it can affect so lists never show stale rows after an action.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ApiError, get, send, type Page } from "@/api/client";
import type { components } from "@/api/schema";

type S = components["schemas"];

export type Product = S["Product"];
export type Listing = S["CompetitorListing"];
export type ListingSummary = S["CompetitorListingSummary"];
export type Snapshot = S["PriceSnapshot"];
export type PriceChange = S["PriceChangeLog"];
export type RepricingRule = S["RepricingRule"];
export type Incident = S["PriceIncidentList"];
export type IncidentDetail = S["PriceIncidentDetail"];
export type IncidentStatus = S["IncidentStatusEnum"];
export type Profile = S["ScraperProfile"];
export type ScrapeRun = S["ScrapeRun"];
export type ScrapeBatch = S["ScrapeBatch"];
export type HealingProposal = S["SelectorHealingProposal"];
export type ChaosConfig = S["ChaosConfig"];
export type SinkEvent = S["WebhookSinkEvent"];
export type ApiKey = S["ServiceApiKey"];
export type AuditEvent = S["AuditEvent"];
export type ImportJob = S["ImportJob"];
export type MatchSuggestion = S["MatchSuggestion"];
export type Competitor = S["Competitor"];
export type Webhook = S["WebhookEndpoint"];
export type DeliveryLog = S["IntegrationDeliveryLog"];
export type NotificationPref = S["NotificationPreference"];

export function toastError(error: Error): void {
  toast.error(error instanceof Error ? error.message : "Request failed");
}

/** Poll quickly while something is running, slowly otherwise. React Query pauses hidden tabs. */
export function adaptiveInterval(active: boolean, fast = 2_000, slow = 15_000): number {
  return active ? fast : slow;
}

// ---- catalog ---------------------------------------------------------------------

export const useProducts = (query: { search?: string; category?: string; page?: number }) =>
  useQuery({
    queryKey: ["products", query],
    queryFn: () => get<Page<Product>>("/api/v1/catalog/products/", query),
    placeholderData: keepPreviousData,
  });

export const useProduct = (id: string | undefined) =>
  useQuery({
    queryKey: ["product", id],
    enabled: Boolean(id),
    queryFn: () => get<Product>(`/api/v1/catalog/products/${id}/`),
  });

export const useCompetitors = () =>
  useQuery({
    queryKey: ["competitors"],
    queryFn: () => get<Page<Competitor>>("/api/v1/catalog/competitors/"),
  });

export const useListingSnapshots = (listingId: string | undefined) =>
  useQuery({
    queryKey: ["snapshots", listingId],
    enabled: Boolean(listingId),
    queryFn: () => get<Snapshot[]>(`/api/v1/catalog/listings/${listingId}/snapshots/`),
  });

export const useMarketIndex = () =>
  useQuery({
    queryKey: ["market-index"],
    queryFn: () =>
      get<{
        overall: number | null;
        categories: { category: string; index: number; products: number }[];
        products: { sku: string; title: string; category: string; index: number }[];
      }>("/api/v1/catalog/market-index/"),
  });

export function useInvalidate() {
  const qc = useQueryClient();
  return (...keys: string[]) => keys.forEach((key) => void qc.invalidateQueries({ queryKey: [key] }));
}

export function useSaveProduct() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id?: string; body: Partial<Product> }) =>
      v.id
        ? send<Product>("PATCH", `/api/v1/catalog/products/${v.id}/`, v.body)
        : send<Product>("POST", "/api/v1/catalog/products/", v.body),
    onSuccess: () => invalidate("products", "product"),
    onError: toastError,
  });
}

export function useDeleteProduct() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => send<void>("DELETE", `/api/v1/catalog/products/${id}/`),
    onSuccess: () => invalidate("products"),
    onError: toastError,
  });
}

export function useSaveListing() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id?: string; body: Record<string, unknown> }) =>
      v.id
        ? send<Listing>("PATCH", `/api/v1/catalog/listings/${v.id}/`, v.body)
        : send<Listing>("POST", "/api/v1/catalog/listings/", v.body),
    onSuccess: () => invalidate("products", "product"),
    onError: toastError,
  });
}

export function useDeleteListing() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => send<void>("DELETE", `/api/v1/catalog/listings/${id}/`),
    onSuccess: () => invalidate("products", "product"),
    onError: toastError,
  });
}

export function useScrapeNow() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (listingId: string) =>
      send<{ run_id: string }>("POST", `/api/v1/catalog/listings/${listingId}/scrape-now/`, undefined, {
        idempotencyKey: crypto.randomUUID(),
      }),
    onSuccess: () => {
      toast.success("Scrape queued");
      invalidate("scrape-runs", "product", "snapshots");
    },
    onError: toastError,
  });
}

export const useQuarantine = () =>
  useQuery({
    queryKey: ["quarantine"],
    queryFn: () =>
      get<Page<S["PriceSnapshotDetail"]>>("/api/v1/catalog/snapshots/", { quarantine_state: "PENDING" }),
  });

export function useReviewSnapshot() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id: string; accept: boolean }) =>
      send<unknown>("POST", `/api/v1/catalog/snapshots/${v.id}/${v.accept ? "accept" : "reject"}/`),
    onSuccess: () => invalidate("quarantine", "snapshots", "product"),
    onError: toastError,
  });
}

export const useMatches = () =>
  useQuery({
    queryKey: ["matches"],
    queryFn: () => get<Page<MatchSuggestion>>("/api/v1/catalog/matches/", { status: "PENDING" }),
  });

export function useDecideMatch() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id: string; confirm: boolean }) =>
      send<unknown>("POST", `/api/v1/catalog/matches/${v.id}/${v.confirm ? "confirm" : "reject"}/`),
    onSuccess: () => invalidate("matches", "products"),
    onError: toastError,
  });
}

// ---- import / export ---------------------------------------------------------------

export function useUploadImport() {
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.set("file", file);
      return send<ImportJob>("POST", "/api/v1/catalog/imports/upload/", undefined, { form });
    },
    onError: toastError,
  });
}

export function useCommitImport() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => send<ImportJob>("POST", `/api/v1/catalog/imports/${id}/commit/`),
    onSuccess: () => invalidate("products", "price-changes"),
    onError: toastError,
  });
}

// ---- repricing ---------------------------------------------------------------------

export const usePriceChanges = (query: { status?: string; product?: string; page?: number }) =>
  useQuery({
    queryKey: ["price-changes", query],
    queryFn: () => get<Page<PriceChange>>("/api/v1/crm/price-changes/", query),
    refetchInterval: 20_000,
  });

export function useProposePrice() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { product: string; new_price: string; reason?: string; incident?: string; source?: string }) =>
      send<PriceChange>("POST", "/api/v1/crm/price-changes/propose/", body, { idempotencyKey: crypto.randomUUID() }),
    onSuccess: () => invalidate("price-changes"),
    onError: toastError,
  });
}

export function useDecidePrice() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id: string; action: "approve" | "reject" | "rollback"; override?: boolean; reason?: string }) =>
      send<PriceChange>(
        "POST",
        `/api/v1/crm/price-changes/${v.id}/${v.action}/`,
        v.action === "rollback" ? undefined : { margin_override: v.override ?? false, reason: v.reason ?? "" },
      ),
    onSuccess: () => invalidate("price-changes", "products", "product"),
    onError: toastError,
  });
}

export const useRules = () =>
  useQuery({
    queryKey: ["rules"],
    queryFn: () => get<Page<RepricingRule>>("/api/v1/crm/repricing-rules/"),
  });

export interface RulePreviewRow {
  sku: string;
  title: string;
  current_price: string;
  target_price: string | null;
  floor_price: string;
  cheapest_competitor: string | null;
  changes: boolean;
  note: string;
}

export const useRulePreview = (id: string | null) =>
  useQuery({
    queryKey: ["rule-preview", id],
    enabled: Boolean(id),
    queryFn: () => get<RulePreviewRow[]>(`/api/v1/crm/repricing-rules/${id}/preview/`),
  });

export function useSaveRule() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id?: string; body: Partial<RepricingRule> }) =>
      v.id
        ? send<RepricingRule>("PATCH", `/api/v1/crm/repricing-rules/${v.id}/`, v.body)
        : send<RepricingRule>("POST", "/api/v1/crm/repricing-rules/", v.body),
    onSuccess: () => invalidate("rules"),
    onError: toastError,
  });
}

export function useRunRule() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => send<PriceChange[]>("POST", `/api/v1/crm/repricing-rules/${id}/run/`),
    onSuccess: (created) => {
      toast.success(`${created.length} price change(s) queued for approval`);
      invalidate("price-changes");
    },
    onError: toastError,
  });
}

// ---- incidents ---------------------------------------------------------------------

export const useIncidents = (query: Record<string, unknown>) =>
  useQuery({
    queryKey: ["incidents", query],
    queryFn: () => get<Page<Incident>>("/api/v1/crm/incidents/", query),
    placeholderData: keepPreviousData,
  });

export const useIncidentStats = () =>
  useQuery({
    queryKey: ["incident-stats"],
    queryFn: () =>
      get<{ total_open: number; by_status: Record<string, number>; by_severity: Record<string, number> }>(
        "/api/v1/crm/incidents/stats/",
      ),
  });

export const useIncident = (id: string | null) =>
  useQuery({
    queryKey: ["incident", id],
    enabled: Boolean(id),
    queryFn: () => get<IncidentDetail>(`/api/v1/crm/incidents/${id}/`),
  });

export function useTransitionIncident() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; status: IncidentStatus; comment?: string }) =>
      send<IncidentDetail>("POST", `/api/v1/crm/incidents/${v.id}/transition/`, {
        status: v.status,
        comment: v.comment ?? "",
      }),
    // Move the card immediately; the refetch in onSettled corrects it if the server refused.
    onMutate: async (v) => {
      await qc.cancelQueries({ queryKey: ["incidents"] });
      const snapshots = qc.getQueriesData<Page<Incident>>({ queryKey: ["incidents"] });
      for (const [key, page] of snapshots) {
        if (!page) continue;
        qc.setQueryData<Page<Incident>>(key, {
          ...page,
          results: page.results.map((i) => (i.id === v.id ? { ...i, status: v.status } : i)),
        });
      }
      return { snapshots };
    },
    onError: (error, _v, ctx) => {
      ctx?.snapshots.forEach(([key, data]) => qc.setQueryData(key, data));
      toastError(error);
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["incidents"] });
      void qc.invalidateQueries({ queryKey: ["incident"] });
      void qc.invalidateQueries({ queryKey: ["incident-stats"] });
    },
  });
}

export function useAddNote() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id: string; body: string }) =>
      send<unknown>("POST", `/api/v1/crm/incidents/${v.id}/notes/`, { body: v.body }),
    onSuccess: () => invalidate("incident"),
    onError: toastError,
  });
}

export function useAnalyzeIncident() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => send<S["AIRecommendation"]>("POST", `/api/v1/crm/incidents/${id}/ai-analyze/`),
    onSuccess: () => invalidate("incident", "incidents"),
    onError: toastError,
  });
}

// ---- scrapers ----------------------------------------------------------------------

export const useProfiles = () =>
  useQuery({
    queryKey: ["profiles"],
    queryFn: () => get<Page<Profile>>("/api/v1/scrapers/profiles/"),
  });

export const useRuns = (query: { status?: string; profile?: string; page?: number } = {}, active = false) =>
  useQuery({
    queryKey: ["scrape-runs", query],
    queryFn: () => get<Page<ScrapeRun>>("/api/v1/scrapers/runs/", query),
    refetchInterval: adaptiveInterval(active),
    placeholderData: keepPreviousData,
  });

export function useSaveProfile() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id?: string; body: Partial<Profile> & { config_yaml: string } }) =>
      v.id
        ? send<Profile>("PATCH", `/api/v1/scrapers/profiles/${v.id}/`, v.body)
        : send<Profile>("POST", "/api/v1/scrapers/profiles/", v.body),
    onSuccess: () => invalidate("profiles"),
    onError: toastError,
  });
}

export function useProfileAction() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id: string; action: "reset-circuit" | "run-discovery" | "push-gitops" }) =>
      send<unknown>("POST", `/api/v1/scrapers/profiles/${v.id}/${v.action}/`),
    onSuccess: (_d, v) => {
      toast.success(v.action === "reset-circuit" ? "Circuit reset" : "Done");
      invalidate("profiles", "scrape-runs");
    },
    onError: toastError,
  });
}

export function useValidateYaml() {
  return useMutation({
    mutationFn: (config_yaml: string) =>
      send<{ valid: boolean; config_hash: string; engine: string }>("POST", "/api/v1/scrapers/profiles/validate-yaml/", {
        config_yaml,
      }),
  });
}

export const useBatch = (id: string | null) =>
  useQuery({
    queryKey: ["batch", id],
    enabled: Boolean(id),
    queryFn: () => get<ScrapeBatch>(`/api/v1/scrapers/batches/${id}/`),
    refetchInterval: (q) => (q.state.data?.finished ? false : 1_500),
  });

export function useLaunchBatch() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { scope: string; competitor?: string; category?: string; listing_ids?: string[] }) =>
      send<ScrapeBatch>("POST", "/api/v1/scrapers/batches/", body, { idempotencyKey: crypto.randomUUID() }),
    onSuccess: () => invalidate("scrape-runs"),
    onError: toastError,
  });
}

export const useHealing = () =>
  useQuery({
    queryKey: ["healing"],
    queryFn: () => get<Page<HealingProposal>>("/api/v1/scrapers/healing/"),
  });

export function useDecideHealing() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id: string; approve: boolean; pullRequest?: boolean }) =>
      send<HealingProposal>(
        "POST",
        `/api/v1/scrapers/healing/${v.id}/${v.approve ? "approve" : "reject"}/`,
        v.approve ? { open_pull_request: v.pullRequest ?? false } : undefined,
      ),
    onSuccess: () => invalidate("healing", "profiles", "scrape-runs"),
    onError: toastError,
  });
}

export type PlaygroundResult = S["SelectorPlaygroundResponse"];

export function usePlayground() {
  return useMutation({
    mutationFn: (body: { url?: string; html?: string; selectors: Record<string, string>; engine?: string; price_source?: string }) =>
      send<PlaygroundResult>("POST", "/api/v1/scrapers/playground/", body),
  });
}

// ---- ops ---------------------------------------------------------------------------

export interface LatencyBucket {
  runs: number;
  success_rate: number | null;
  p50_ms: number | null;
  p95_ms: number | null;
  p99_ms: number | null;
}

export interface OpsMetrics {
  generated_at: string;
  scrapes: Record<string, { overall: LatencyBucket; by_engine: Record<string, LatencyBucket>; by_profile: Record<string, LatencyBucket> }>;
  queue: { pending: number; scheduled: number };
  circuits: { profile: string; state: string; consecutive_failures: number; opened_at: string | null }[];
  deliveries: Record<string, { total: number; failed: number; success_rate: number; p95_ms: number | null }>;
  quarantine_pending: number;
  open_incidents: Record<string, number>;
  heatmap: { profile: string; cells: { runs: number; ok: number }[] }[];
  trends: { incidents: number[]; runs: number[] };
}

export const useMetrics = () =>
  useQuery({
    queryKey: ["metrics"],
    queryFn: () => get<OpsMetrics>("/api/v1/ops/metrics/"),
    refetchInterval: 5_000,
  });

export const useChaos = () =>
  useQuery({
    queryKey: ["chaos"],
    queryFn: () => get<ChaosConfig[]>("/api/v1/sandbox/chaos/"),
  });

export const useChaosPresets = () =>
  useQuery({
    queryKey: ["chaos-presets"],
    queryFn: () => get<S["ChaosPreset"][]>("/api/v1/sandbox/chaos/presets/"),
  });

export function useUpdateChaos() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { target: string; body: Partial<ChaosConfig> }) =>
      send<ChaosConfig>("PATCH", `/api/v1/sandbox/chaos/${v.target}/`, v.body),
    onSuccess: () => invalidate("chaos"),
    onError: toastError,
  });
}

export function useChaosAction() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { kind: "preset"; preset: string } | { kind: "reset"; target: string }) =>
      v.kind === "preset"
        ? send<unknown>("POST", "/api/v1/sandbox/chaos/apply-preset/", { preset: v.preset })
        : send<unknown>("POST", `/api/v1/sandbox/chaos/${v.target}/reset/`),
    onSuccess: () => invalidate("chaos"),
    onError: toastError,
  });
}

export const useSinkEvents = () =>
  useQuery({
    queryKey: ["sink-events"],
    queryFn: () => get<Page<SinkEvent>>("/api/v1/sandbox/sink-events/"),
    refetchInterval: adaptiveInterval(false, 2_000, 5_000),
  });

export function useSinkAction() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { kind: "replay"; id: string } | { kind: "clear" }) =>
      v.kind === "replay"
        ? send<unknown>("POST", `/api/v1/sandbox/sink-events/${v.id}/replay/`)
        : send<unknown>("POST", "/api/v1/sandbox/sink-events/clear/"),
    onSuccess: () => invalidate("sink-events"),
    onError: toastError,
  });
}

export const useWebhooks = () =>
  useQuery({ queryKey: ["webhooks"], queryFn: () => get<Page<Webhook>>("/api/v1/integrations/webhooks/") });

export const useDeliveries = (query: { provider?: string; status?: string; page?: number } = {}) =>
  useQuery({
    queryKey: ["deliveries", query],
    queryFn: () => get<Page<DeliveryLog>>("/api/v1/integrations/deliveries/", query),
    placeholderData: keepPreviousData,
  });

export function useWebhookAction() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { id: string; action: "test-ping" | "rotate-secret" }) =>
      send<{ secret_key?: string }>(
        "POST",
        `/api/v1/integrations/webhooks/${v.id}/${v.action}/`,
        v.action === "rotate-secret" ? { grace_hours: 24 } : undefined,
      ),
    onSuccess: () => invalidate("webhooks", "deliveries", "sink-events"),
    onError: toastError,
  });
}

export const useApiKeys = () =>
  useQuery({ queryKey: ["api-keys"], queryFn: () => get<Page<ApiKey>>("/api/v1/auth/api-keys/") });

export function useCreateApiKey() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { name: string; scopes: string[]; rate_limit_rpm: number; expires_at?: string | null }) =>
      send<S["ServiceApiKeyCreated"]>("POST", "/api/v1/auth/api-keys/", body),
    onSuccess: () => invalidate("api-keys"),
    onError: toastError,
  });
}

export function useRevokeApiKey() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => send<void>("DELETE", `/api/v1/auth/api-keys/${id}/`),
    onSuccess: () => invalidate("api-keys"),
    onError: toastError,
  });
}

export const useAudit = (query: { action?: string; page?: number } = {}) =>
  useQuery({
    queryKey: ["audit", query],
    queryFn: () => get<Page<AuditEvent>>("/api/v1/ops/audit-events/", query),
    placeholderData: keepPreviousData,
  });

export const useNotificationPrefs = () =>
  useQuery({ queryKey: ["notification-prefs"], queryFn: () => get<NotificationPref[]>("/api/v1/auth/notifications/") });

export function useSaveNotificationPrefs() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: NotificationPref[]) => send<NotificationPref[]>("PUT", "/api/v1/auth/notifications/", body),
    onSuccess: () => {
      toast.success("Saved");
      invalidate("notification-prefs");
    },
    onError: toastError,
  });
}

export interface PublicStatus {
  overall: "operational" | "degraded" | "major_outage";
  window_days: number;
  profiles: {
    slug: string;
    competitor: string;
    engine: string;
    state: string;
    uptime_pct: number | null;
    days: { date: string; total: number; up: number }[];
  }[];
}

export const usePublicStatus = () =>
  useQuery({
    queryKey: ["public-status"],
    queryFn: async () => {
      const res = await fetch("/api/v1/ops/status/");
      if (!res.ok) throw new ApiError(res.status, null, "Status is unavailable");
      return (await res.json()) as PublicStatus;
    },
    refetchInterval: 60_000,
  });

declare module "@tanstack/react-query" {
  interface Register {
    defaultError: Error;
  }
}

// ---- watchlist --------------------------------------------------------------------

export type WatchlistItem = S["WatchlistItem"];

export const useWatchlist = () =>
  useQuery({
    queryKey: ["watchlist"],
    queryFn: () => get<WatchlistItem[]>("/api/v1/catalog/watchlist/"),
  });

export function useAddWatch() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (v: { product: string; threshold_pct?: string }) =>
      send<WatchlistItem>("POST", "/api/v1/catalog/watchlist/", v),
    onSuccess: () => invalidate("watchlist"),
    onError: toastError,
  });
}

export function useRemoveWatch() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => send<void>("DELETE", `/api/v1/catalog/watchlist/${id}/`),
    onSuccess: () => invalidate("watchlist"),
    onError: toastError,
  });
}

// ---- two-factor and sessions --------------------------------------------------------

export type TwoFactorStatus = S["TwoFactorStatus"];
export type TwoFactorSetup = S["TwoFactorSetup"];
export type Session = S["Session"];

export const useTwoFactor = () =>
  useQuery({ queryKey: ["two-factor"], queryFn: () => get<TwoFactorStatus>("/api/v1/auth/2fa/") });

export const useSessions = () =>
  useQuery({ queryKey: ["sessions"], queryFn: () => get<Session[]>("/api/v1/auth/sessions/") });

export function useRevokeSession() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: number) => send<void>("DELETE", `/api/v1/auth/sessions/${id}/`),
    onSuccess: () => invalidate("sessions"),
    onError: toastError,
  });
}
