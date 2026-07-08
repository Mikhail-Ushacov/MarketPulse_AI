import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Toaster } from "sonner";
import { AppShell } from "@/components/layout/AppShell";
import { LoginPage } from "@/features/auth/LoginPage";
import { useThemeStore } from "@/lib/theme";
import { useAuthStore } from "@/stores/authStore";

const OverviewPage = lazy(() => import("@/features/overview/OverviewPage"));
const ProductsPage = lazy(() => import("@/features/products/ProductsPage"));
const ProductDetailPage = lazy(() => import("@/features/products/ProductDetailPage"));
const RepricingPage = lazy(() => import("@/features/repricing/RepricingPage"));
const IncidentsPage = lazy(() => import("@/features/incidents/IncidentsPage"));
const ScrapersPage = lazy(() => import("@/features/scrapers/ScrapersPage"));
const PlaygroundPage = lazy(() => import("@/features/scrapers/PlaygroundPage"));
const OpsPage = lazy(() => import("@/features/ops/OpsPage"));
const ChaosPage = lazy(() => import("@/features/sandbox/ChaosPage"));
const SinkPage = lazy(() => import("@/features/sandbox/SinkPage"));
const IntegrationsPage = lazy(() => import("@/features/settings/IntegrationsPage"));
const ApiKeysPage = lazy(() => import("@/features/settings/ApiKeysPage"));
const AuditPage = lazy(() => import("@/features/settings/AuditPage"));
const SettingsPage = lazy(() => import("@/features/settings/SettingsPage"));
const StatusPage = lazy(() => import("@/features/ops/StatusPage"));

export const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 20_000, retry: 1, refetchOnWindowFocus: false } },
});

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const accessToken = useAuthStore((s) => s.accessToken);
  if (!accessToken) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function AdminRoute({ children }: { children: React.ReactNode }) {
  const role = useAuthStore((s) => s.user?.role);
  if (role !== "ADMIN") return <Navigate to="/overview" replace />;
  return <>{children}</>;
}

export function App() {
  const theme = useThemeStore((s) => s.choice);
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Suspense fallback={null}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/status" element={<StatusPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <AppShell />
                </ProtectedRoute>
              }
            >
              <Route index element={<Navigate to="/overview" replace />} />
              <Route path="overview" element={<OverviewPage />} />
              <Route path="products" element={<ProductsPage />} />
              <Route path="products/:id" element={<ProductDetailPage />} />
              <Route path="repricing" element={<RepricingPage />} />
              <Route path="incidents" element={<IncidentsPage />} />
              <Route path="scrapers" element={<ScrapersPage />} />
              <Route path="playground" element={<PlaygroundPage />} />
              <Route path="ops" element={<OpsPage />} />
              <Route path="chaos" element={<AdminRoute><ChaosPage /></AdminRoute>} />
              <Route path="sink" element={<AdminRoute><SinkPage /></AdminRoute>} />
              <Route path="integrations" element={<AdminRoute><IntegrationsPage /></AdminRoute>} />
              <Route path="api-keys" element={<AdminRoute><ApiKeysPage /></AdminRoute>} />
              <Route path="audit" element={<AdminRoute><AuditPage /></AdminRoute>} />
              <Route path="settings" element={<SettingsPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/overview" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
      <Toaster
        position="bottom-right"
        theme={theme === "system" ? "system" : theme}
        toastOptions={{ className: "text-xs" }}
      />
    </QueryClientProvider>
  );
}
