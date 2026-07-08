import { useTranslation } from "react-i18next";
import { Badge, type Tone } from "@/components/ui/primitives";

const SEVERITY_TONE: Record<string, Tone> = {
  LOW: "neutral",
  MEDIUM: "warning",
  HIGH: "danger",
  CRITICAL: "danger",
};

export function SeverityBadge({ severity }: { severity: string }) {
  const { t } = useTranslation();
  return (
    <Badge tone={SEVERITY_TONE[severity] ?? "neutral"} className={severity === "CRITICAL" ? "font-semibold" : ""}>
      {t(`severity.${severity}`, severity.toLowerCase())}
    </Badge>
  );
}

const RUN_TONE: Record<string, Tone> = {
  SUCCESS: "success",
  QUARANTINED: "warning",
  RUNNING: "accent",
  QUEUED: "neutral",
  FAILED: "danger",
  SELECTOR_BROKEN: "danger",
  CIRCUIT_OPEN: "warning",
};

export function RunStatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return <Badge tone={RUN_TONE[status] ?? "neutral"}>{t(`run.${status}`, status.replace("_", " ").toLowerCase())}</Badge>;
}

const CIRCUIT_TONE: Record<string, Tone> = { CLOSED: "success", HALF_OPEN: "warning", OPEN: "danger" };

export function CircuitBadge({ state }: { state: string }) {
  const { t } = useTranslation();
  return <Badge tone={CIRCUIT_TONE[state] ?? "neutral"}>{t(`circuit.${state}`, state.replace("_", "-").toLowerCase())}</Badge>;
}

const CHANGE_TONE: Record<string, Tone> = {
  PENDING_APPROVAL: "warning",
  APPLIED: "success",
  REJECTED: "neutral",
  ROLLED_BACK: "neutral",
};

export function ChangeStatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return <Badge tone={CHANGE_TONE[status] ?? "neutral"}>{t(`change.${status}`, status.replace("_", " ").toLowerCase())}</Badge>;
}
