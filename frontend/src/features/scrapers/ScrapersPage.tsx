import { Play } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useDecideHealing, useHealing, useProfileAction, useProfiles, useRuns, type Profile, type ScrapeRun } from "@/api/hooks";
import { DiffView } from "@/components/ui/DiffView";
import { Sheet, Tabs } from "@/components/ui/overlays";
import { Badge, Button, Card, CardHeader, EmptyState, PageHeader, Select, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { CircuitBadge, RunStatusBadge } from "@/components/ui/status";
import { BatchDialog } from "@/features/scrapers/BatchDialog";
import { ProfileSheet } from "@/features/scrapers/ProfileSheet";
import { formatDateTime, formatDuration, formatRelative } from "@/lib/formatters";
import { useAuthStore } from "@/stores/authStore";

function ProfilesTab({ isAdmin }: { isAdmin: boolean }) {
  const { t } = useTranslation();
  const profiles = useProfiles();
  const action = useProfileAction();
  const [editing, setEditing] = useState<Profile | "new" | null>(null);

  return (
    <>
      {isAdmin ? <div className="mb-3 flex justify-end"><Button onClick={() => setEditing("new")}>{t("profiles.add", "New profile")}</Button></div> : null}
      <Card>
        {profiles.isLoading ? <Skeleton className="m-4 h-24" /> : profiles.data?.results.length === 0 ? (
          <EmptyState title={t("profiles.empty", "No scraper profiles")} description={t("profiles.emptyHint", "A profile is a YAML file that describes how to read one competitor.")} />
        ) : (
          <Table>
            <thead><tr><Th>{t("profiles.profile", "Profile")}</Th><Th>{t("profiles.engine", "Engine")}</Th><Th>{t("profiles.schedule", "Schedule")}</Th><Th>{t("profiles.circuit", "Circuit")}</Th><Th>{t("profiles.lastRun", "Last scheduled")}</Th><Th /></tr></thead>
            <tbody>
              {profiles.data?.results.map((p) => (
                <tr key={p.id}>
                  <Td><div className="font-medium">{p.slug}</div><div className="text-[11px] text-muted">{p.competitor_name}</div></Td>
                  <Td><Badge>{(p.engine ?? "").replace("_", " + ").toLowerCase()}</Badge></Td>
                  <Td className="font-mono text-[11px]">{p.schedule_cron}{!p.is_enabled ? <Badge className="ml-2">{t("rules.inactive", "off")}</Badge> : null}</Td>
                  <Td>
                    <CircuitBadge state={p.circuit_state} />
                    {p.consecutive_failures > 0 ? <span className="ml-1.5 text-[11px] text-muted">{p.consecutive_failures} {t("profiles.failures", "failures")}</span> : null}
                  </Td>
                  <Td className="text-muted">{formatRelative(p.last_scheduled_at)}</Td>
                  <Td className="text-right">
                    <span className="flex justify-end gap-1">
                      {isAdmin && p.circuit_state !== "CLOSED" ? <Button size="sm" variant="outline" disabled={action.isPending} onClick={() => action.mutate({ id: p.id, action: "reset-circuit" })}>{t("profiles.reset", "Reset circuit")}</Button> : null}
                      {isAdmin && p.engine === "SCRAPY" ? <Button size="sm" variant="ghost" disabled={action.isPending} onClick={() => action.mutate({ id: p.id, action: "run-discovery" })}><Play className="h-3 w-3" />{t("profiles.discover", "Discover")}</Button> : null}
                      {isAdmin ? <Button size="sm" variant="ghost" onClick={() => setEditing(p)}>YAML</Button> : null}
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      {editing ? <ProfileSheet profile={editing === "new" ? null : editing} onClose={() => setEditing(null)} /> : null}
    </>
  );
}

function RunSheet({ run, onClose }: { run: ScrapeRun; onClose: () => void }) {
  const { t } = useTranslation();
  return (
    <Sheet open onOpenChange={(o) => !o && onClose()} title={`${run.profile_slug} · ${formatDateTime(run.created_at)}`} description={run.listing_url || undefined}>
      <div className="space-y-4 text-xs">
        <div className="flex flex-wrap items-center gap-2"><RunStatusBadge status={run.status} /><Badge>{run.engine}</Badge><Badge>{formatDuration(run.duration_ms)}</Badge><Badge>{run.triggered_by.toLowerCase()}</Badge></div>
        {run.error_message ? <pre className="whitespace-pre-wrap rounded-md bg-bad-soft p-3 font-mono text-[11px] text-bad">{run.error_type}: {run.error_message}</pre> : null}
        {run.visual_distance !== null ? <p className="text-muted">{t("runs.visual", "Page layout differs from the previous capture by {{n}} / 64 bits.", { n: run.visual_distance })}</p> : null}
        {run.screenshot_url ? <a href={run.screenshot_url} target="_blank" rel="noreferrer"><img src={run.screenshot_url} alt={t("runs.screenshot", "Page screenshot")} className="w-full rounded-md border border-line" /></a> : null}
        {run.dom_snippet_url ? <a className="text-accent hover:underline" href={run.dom_snippet_url} target="_blank" rel="noreferrer">{t("runs.dom", "Open the saved HTML")} ↗</a> : null}
      </div>
    </Sheet>
  );
}

function RunsTab() {
  const { t } = useTranslation();
  const [status, setStatus] = useState("");
  const [open, setOpen] = useState<ScrapeRun | null>(null);
  const probe = useRuns({});
  const live = Boolean(probe.data?.results.some((r) => r.status === "RUNNING" || r.status === "QUEUED"));
  const runs = useRuns({ status: status || undefined }, live);
  return (
    <>
      <div className="mb-3 flex items-center gap-2">
        <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label={t("runs.status", "Status")}>
          <option value="">{t("runs.all", "All statuses")}</option>
          {["SUCCESS", "FAILED", "SELECTOR_BROKEN", "QUARANTINED", "CIRCUIT_OPEN", "RUNNING", "QUEUED"].map((s) => <option key={s} value={s}>{t(`run.${s}`, s.replace("_", " ").toLowerCase())}</option>)}
        </Select>
        {live ? <Badge tone="accent">{t("runs.live", "live")}</Badge> : null}
      </div>
      <Card>
        {runs.data?.results.length === 0 ? <EmptyState title={t("runs.empty", "No runs")} /> : (
          <Table>
            <thead><tr><Th>{t("runs.when", "When")}</Th><Th>{t("profiles.profile", "Profile")}</Th><Th>{t("runs.target", "Target")}</Th><Th>{t("runs.status", "Status")}</Th><Th className="text-right">{t("runs.duration", "Duration")}</Th></tr></thead>
            <tbody>
              {runs.data?.results.map((r) => (
                <tr key={r.id} className="cursor-pointer hover:bg-surface-2/60" onClick={() => setOpen(r)}>
                  <Td className="text-muted">{formatDateTime(r.created_at)}</Td>
                  <Td className="font-mono text-[11px]">{r.profile_slug}</Td>
                  <Td className="max-w-64 truncate text-muted">{r.listing_url || t("runs.catalog", "catalog crawl")}</Td>
                  <Td><RunStatusBadge status={r.status} /></Td>
                  <Td className="text-right tabular-nums">{formatDuration(r.duration_ms)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      {open ? <RunSheet run={open} onClose={() => setOpen(null)} /> : null}
    </>
  );
}

function HealingTab({ isAdmin }: { isAdmin: boolean }) {
  const { t } = useTranslation();
  const healing = useHealing();
  const decide = useDecideHealing();
  if (!healing.data?.results.length) {
    return <Card><EmptyState title={t("healing.empty", "No selector repairs proposed")} description={t("healing.emptyHint", "When a page layout changes and a selector stops matching, a validated fix appears here. Try the “Site redesign” chaos preset.")} /></Card>;
  }
  return (
    <div className="space-y-3">
      {healing.data.results.map((p) => (
        <Card key={p.id}>
          <CardHeader
            title={`${p.profile_slug} · ${p.selector_name}`}
            description={p.validation_note}
            actions={
              <>
                <Badge tone={p.source === "HEURISTIC" ? "accent" : "neutral"}>{p.source.toLowerCase()}</Badge>
                <Badge>{Math.round(p.confidence * 100)}%</Badge>
                <Badge tone={p.status === "PENDING" ? "warning" : p.status === "APPLIED" ? "success" : "neutral"}>{p.status.toLowerCase()}</Badge>
              </>
            }
          />
          <div className="space-y-3 p-4">
            <div className="text-xs text-muted">{t("healing.extracted", "On the saved page the new selector reads")} <b className="text-fg">{p.extracted_value || "—"}</b></div>
            <DiffView diff={p.yaml_diff} />
            {p.pull_request_url ? <a className="text-xs text-accent hover:underline" href={p.pull_request_url} target="_blank" rel="noreferrer">{t("healing.pr", "Pull request")} ↗</a> : null}
            {isAdmin && p.status === "PENDING" ? (
              <div className="flex justify-end gap-2">
                <Button size="sm" variant="outline" disabled={decide.isPending} onClick={() => decide.mutate({ id: p.id, approve: false })}>{t("healing.reject", "Reject")}</Button>
                <Button size="sm" variant="outline" disabled={decide.isPending} onClick={() => decide.mutate({ id: p.id, approve: true, pullRequest: true })}>{t("healing.applyPr", "Apply and open PR")}</Button>
                <Button size="sm" disabled={decide.isPending} onClick={() => decide.mutate({ id: p.id, approve: true })}>{t("healing.apply", "Apply and re-scrape")}</Button>
              </div>
            ) : null}
          </div>
        </Card>
      ))}
    </div>
  );
}

export default function ScrapersPage() {
  const { t } = useTranslation();
  const isAdmin = useAuthStore((s) => s.user?.role) === "ADMIN";
  const [tab, setTab] = useState("profiles");
  const [batch, setBatch] = useState(false);
  const healing = useHealing();
  const pendingFixes = healing.data?.results.filter((p) => p.status === "PENDING").length;

  return (
    <div>
      <PageHeader
        title={t("scrapers.title", "Scrapers")}
        description={t("scrapers.subtitle", "Profiles, runs and automatic selector repairs")}
        actions={<Button onClick={() => setBatch(true)}><Play className="h-3.5 w-3.5" />{t("batch.title", "Batch scrape")}</Button>}
      />
      <Tabs
        value={tab}
        onValueChange={setTab}
        items={[
          { value: "profiles", label: t("scrapers.profiles", "Profiles") },
          { value: "runs", label: t("scrapers.runs", "Runs") },
          { value: "healing", label: t("scrapers.healing", "Selector repairs"), count: pendingFixes || undefined },
        ]}
      />
      {tab === "profiles" ? <ProfilesTab isAdmin={isAdmin} /> : null}
      {tab === "runs" ? <RunsTab /> : null}
      {tab === "healing" ? <HealingTab isAdmin={isAdmin} /> : null}
      {batch ? <BatchDialog onClose={() => setBatch(false)} /> : null}
    </div>
  );
}
