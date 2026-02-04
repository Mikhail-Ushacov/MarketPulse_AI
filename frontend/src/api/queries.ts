import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, extractApiErrorMessage } from "@/api/client";
import type { components } from "@/api/schema";

export type Product = components["schemas"]["Product"];
export type CompetitorListing = components["schemas"]["CompetitorListing"];
export type PriceSnapshot = components["schemas"]["PriceSnapshot"];
export type PriceIncidentList = components["schemas"]["PriceIncidentList"];
export type PriceIncidentDetail = components["schemas"]["PriceIncidentDetail"];
export type IncidentStatusEnum = components["schemas"]["IncidentStatusEnum"];
export type SeverityEnum = components["schemas"]["SeverityEnum"];
export type ScraperProfile = components["schemas"]["ScraperProfile"];
export type ScrapeRun = components["schemas"]["ScrapeRun"];
export type ScrapeRunStatusEnum = components["schemas"]["ScrapeRunStatusEnum"];
export type WebhookEndpoint = components["schemas"]["WebhookEndpoint"];
export type IntegrationDeliveryLog = components["schemas"]["IntegrationDeliveryLog"];

export function useHealthQuery() {
  return useQuery({
    queryKey: ["health"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/health/");
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Healthcheck failed"));
      }
      return data;
    },
    refetchInterval: 60_000,
  });
}

export function useProductsQuery(params: {
  search?: string;
  category?: string;
  page?: number;
}) {
  return useQuery({
    queryKey: ["products", params],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/products/", {
        params: { query: params },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load products"));
      }
      return data;
    },
  });
}

export function useListingSnapshotsQuery(listingId: string | null) {
  return useQuery({
    queryKey: ["listing-snapshots", listingId],
    enabled: Boolean(listingId),
    queryFn: async () => {
      if (!listingId) {
        return [] as PriceSnapshot[];
      }
      const { data, error } = await api.GET("/api/v1/catalog/listings/{id}/snapshots/", {
        params: { path: { id: listingId } },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load snapshots"));
      }
      return data;
    },
  });
}

export function useScrapeListingMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (listingId: string) => {
      const { data, error } = await api.POST("/api/v1/catalog/listings/{id}/scrape-now/", {
        params: { path: { id: listingId } },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to enqueue scrape"));
      }
      return data;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["scrape-runs"] });
      void qc.invalidateQueries({ queryKey: ["products"] });
      void qc.invalidateQueries({ queryKey: ["incidents"] });
    },
  });
}

export function useIncidentStatsQuery() {
  return useQuery({
    queryKey: ["incident-stats"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/crm/incidents/stats/");
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load stats"));
      }
      return data;
    },
  });
}

export function useIncidentsQuery(params: {
  status?: IncidentStatusEnum;
  severity?: SeverityEnum;
  search?: string;
  page?: number;
}) {
  return useQuery({
    queryKey: ["incidents", params],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/crm/incidents/", {
        params: { query: params },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load incidents"));
      }
      return data;
    },
  });
}

export function useIncidentDetailQuery(incidentId: string | null) {
  return useQuery({
    queryKey: ["incident-detail", incidentId],
    enabled: Boolean(incidentId),
    queryFn: async () => {
      if (!incidentId) {
        throw new Error("Incident ID is required");
      }
      const { data, error } = await api.GET("/api/v1/crm/incidents/{id}/", {
        params: { path: { id: incidentId } },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load incident"));
      }
      return data;
    },
  });
}

export function useUsersDirectoryQuery() {
  return useQuery({
    queryKey: ["user-directory"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/auth/users/");
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load users"));
      }
      return data;
    },
  });
}

export function useScraperProfilesQuery() {
  return useQuery({
    queryKey: ["scraper-profiles"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/scrapers/profiles/");
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load profiles"));
      }
      return data;
    },
  });
}

export function useScrapeRunsQuery(params?: {
  status?: ScrapeRunStatusEnum;
  page?: number;
}) {
  return useQuery({
    queryKey: ["scrape-runs", params],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/scrapers/runs/", {
        params: { query: params },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load runs"));
      }
      return data;
    },
    refetchInterval: 15_000,
  });
}

export function useWebhooksQuery(enabled = true) {
  return useQuery({
    queryKey: ["webhooks"],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/integrations/webhooks/");
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load webhooks"));
      }
      return data;
    },
  });
}

export function useDeliveryLogsQuery(enabled = true) {
  return useQuery({
    queryKey: ["delivery-logs"],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/integrations/deliveries/");
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to load delivery logs"));
      }
      return data;
    },
  });
}