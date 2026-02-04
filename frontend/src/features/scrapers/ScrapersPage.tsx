import { useMutation, useQueryClient } from "@tanstack/react-query";
import { GitCommitHorizontal, Play } from "lucide-react";
import { useEffect, useState } from "react";
import { api, extractApiErrorMessage } from "@/api/client";
import { useScraperProfilesQuery, useScrapeRunsQuery } from "@/api/queries";
import { Badge, Button, Card, Notice, Textarea } from "@/components/ui/primitives";
import { formatDateTime } from "@/lib/formatters";
import { useAuthStore } from "@/stores/authStore";

export function ScrapersPage() {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const isAdmin = user?.role === "ADMIN";
  const { data: profiles } = useScraperProfilesQuery();
  const { data: runs } = useScrapeRunsQuery();

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [yamlDraft, setYamlDraft] = useState("");
  const [feedback, setFeedback] = useState<{ tone: "success" | "danger"; msg: string } | null>(
    null,
  );

  const selectedProfile = profiles?.results.find((p) => p.id === selectedId) ?? profiles?.results[0];

  useEffect(() => {
    if (selectedProfile) {
      setYamlDraft(selectedProfile.config_yaml);
      if (!selectedId) setSelectedId(selectedProfile.id);
    }
  }, [selectedProfile, selectedId]);

  const saveYamlMutation = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.PATCH("/api/v1/scrapers/profiles/{id}/", {
        params: { path: { id: selectedProfile!.id } },
        body: { config_yaml: yamlDraft },
      });
      if (error || !data) throw new Error(extractApiErrorMessage(error, "Invalid YAML"));
      return data;
    },
    onSuccess: (updated) => {
      setFeedback({ tone: "success", msg: `Saved YAML (hash ${updated.config_hash.slice(0, 12)})` });
      void qc.invalidateQueries({ queryKey: ["scraper-profiles"] });
    },
    onError: (err) => setFeedback({ tone: "danger", msg: err.message }),
  });

  const pushGitOpsMutation = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/scrapers/profiles/{id}/push-gitops/", {
        params: { path: { id: selectedProfile!.id } },
      });
      if (error || !data) throw new Error(extractApiErrorMessage(error, "GitOps push failed"));
      return data as { path?: string; commit_sha?: string };
    },
    onSuccess: (res) => {
      setFeedback({
        tone: "success",
        msg: `Committed ${res.path ?? "YAML"} to GitHub (sha=${String(res.commit_sha ?? "").slice(0, 8)})`,
      });
      void qc.invalidateQueries({ queryKey: ["scraper-profiles"] });
    },
    onError: (err) => setFeedback({ tone: "danger", msg: err.message }),
  });

  const discoveryMutation = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/scrapers/profiles/{id}/run-discovery/", {
        params: { path: { id: selectedProfile!.id } },
      });
      if (error || !data) throw new Error(extractApiErrorMessage(error, "Failed to launch Scrapy"));
      return data;
    },
    onSuccess: (res) => {
      setFeedback({ tone: "success", msg: `Queued Scrapy discovery run ${res.run_id}` });
      void qc.invalidateQueries({ queryKey: ["scrape-runs"] });
    },
    onError: (err) => setFeedback({ tone: "danger", msg: err.message }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-base font-semibold tracking-tight">ScraperOps & GitOps YAML</h1>
        <p className="text-xs text-zinc-500">
          Declarative CSS selector rules (`configs/scrapers/*.yaml`) and execution audit runs
        </p>
      </div>

      {feedback ? <Notice tone={feedback.tone}>{feedback.msg}</Notice> : null}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card className="space-y-2 p-3 lg:col-span-4">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
            Profiles
          </div>
          {profiles?.results.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => {
                setFeedback(null);
                setSelectedId(p.id);
              }}
              className={`w-full rounded border px-3 py-2 text-left text-xs transition-colors cursor-pointer ${
                selectedProfile?.id === p.id
                  ? "border-zinc-900 bg-zinc-900 text-white"
                  : "border-zinc-200 bg-white hover:bg-zinc-50"
              }`}
            >
              <div className="flex items-center justify-between font-mono font-medium">
                <span>{p.slug}</span>
                <span>{p.engine}</span>
              </div>
              <div className="mt-0.5 text-[11px] opacity-75">
                cron: {p.schedule_cron} · hash: {p.config_hash.slice(0, 8)}
              </div>
            </button>
          ))}
        </Card>

        <Card className="space-y-3 p-4 lg:col-span-8">
          {selectedProfile ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-mono text-xs font-semibold">{selectedProfile.slug}</div>
                  <div className="font-mono text-[11px] text-zinc-500">
                    {selectedProfile.yaml_path} · Git sync:{" "}
                    {formatDateTime(selectedProfile.last_synced_to_git_at)}
                  </div>
                </div>
                {isAdmin ? (
                  <div className="flex flex-wrap gap-2">
                    {selectedProfile.engine === "SCRAPY" ? (
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={discoveryMutation.isPending}
                        onClick={() => discoveryMutation.mutate()}
                      >
                        <Play className="h-3 w-3" />
                        Run Scrapy Discovery
                      </Button>
                    ) : null}
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={pushGitOpsMutation.isPending}
                      onClick={() => pushGitOpsMutation.mutate()}
                    >
                      <GitCommitHorizontal className="h-3.5 w-3.5" />
                      Push to GitHub
                    </Button>
                    <Button
                      size="sm"
                      disabled={saveYamlMutation.isPending}
                      onClick={() => saveYamlMutation.mutate()}
                    >
                      Save YAML
                    </Button>
                  </div>
                ) : null}
              </div>

              <Textarea
                rows={13}
                readOnly={!isAdmin}
                className="font-mono text-[11px] leading-relaxed"
                value={yamlDraft}
                onChange={(e) => setYamlDraft(e.target.value)}
              />
            </>
          ) : null}
        </Card>
      </div>

      <Card className="overflow-hidden">
        <div className="border-b border-zinc-200 px-4 py-2.5 text-xs font-semibold">
          Recent Scrape Runs
        </div>
        <table className="w-full border-collapse text-left text-xs">
          <thead className="border-b border-zinc-200 bg-zinc-50 text-[11px] text-zinc-500">
            <tr>
              <th className="px-3 py-2">Profile / Trigger</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">Duration</th>
              <th className="px-3 py-2">Error / Artifacts</th>
              <th className="px-3 py-2">Started</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100">
            {runs?.results.map((run) => (
              <tr key={run.id}>
                <td className="px-3 py-2 font-mono">
                  <div>{run.profile_slug}</div>
                  <div className="text-[10px] text-zinc-500">
                    {run.engine} · {run.triggered_by}
                  </div>
                </td>
                <td className="px-3 py-2">
                  <Badge
                    tone={
                      run.status === "SUCCESS"
                        ? "success"
                        : run.status === "SELECTOR_BROKEN" || run.status === "FAILED"
                          ? "danger"
                          : "neutral"
                    }
                  >
                    {run.status}
                  </Badge>
                </td>
                <td className="px-3 py-2 font-mono tabular-nums">
                  {run.duration_ms !== null ? `${run.duration_ms} ms` : "—"}
                </td>
                <td className="max-w-xs px-3 py-2 text-[11px]">
                  {run.error_message ? (
                    <div className="truncate text-rose-700">{run.error_message}</div>
                  ) : null}
                  <div className="flex gap-2 font-mono">
                    {run.screenshot_url ? (
                      <a
                        href={run.screenshot_url}
                        target="_blank"
                        rel="noreferrer"
                        className="underline"
                      >
                        PNG ↗
                      </a>
                    ) : null}
                    {run.dom_snippet_url ? (
                      <a
                        href={run.dom_snippet_url}
                        target="_blank"
                        rel="noreferrer"
                        className="underline"
                      >
                        DOM ↗
                      </a>
                    ) : null}
                  </div>
                </td>
                <td className="px-3 py-2 font-mono text-[11px] text-zinc-500">
                  {formatDateTime(run.created_at)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}