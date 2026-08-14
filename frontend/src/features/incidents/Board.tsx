import { DndContext, PointerSensor, useDraggable, useDroppable, useSensor, useSensors, type DragEndEvent } from "@dnd-kit/core";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import type { Incident, IncidentStatus } from "@/api/hooks";
import { NEXT_STATUSES } from "@/features/incidents/IncidentSheet";
import { SeverityBadge } from "@/components/ui/status";
import { formatMoney, formatRelative } from "@/lib/formatters";
import { cn } from "@/lib/utils";

export const COLUMNS: IncidentStatus[] = ["NEW", "INVESTIGATING", "ACTION_TAKEN", "DISMISSED"];

function Card({ incident, onOpen }: { incident: Incident; onOpen: (id: string) => void }) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({ id: incident.id, data: { status: incident.status } });
  return (
    <div
      ref={setNodeRef}
      {...listeners}
      {...attributes}
      onClick={() => onOpen(incident.id)}
      onKeyDown={(e) => e.key === "Enter" && onOpen(incident.id)}
      style={transform ? { transform: `translate(${transform.x}px, ${transform.y}px)` } : undefined}
      className={cn(
        "cursor-grab touch-none rounded-md border border-line bg-surface p-2.5 text-xs shadow-sm active:cursor-grabbing",
        isDragging && "z-20 opacity-90 shadow-lg ring-1 ring-accent",
      )}
    >
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <SeverityBadge severity={incident.severity} />
        <span className="font-mono text-[10px] text-muted">{incident.product_sku}</span>
      </div>
      <div className="line-clamp-2 font-medium leading-snug">{incident.title}</div>
      <div className="mt-1.5 flex justify-between text-[11px] text-muted">
        <span>{incident.competitor_name}</span>
        <span className="tabular-nums">{formatMoney(incident.competitor_price)}</span>
      </div>
      <div className="mt-0.5 text-[10px] text-muted">{formatRelative(incident.created_at)}</div>
    </div>
  );
}

function Column({ status, items, onOpen }: { status: IncidentStatus; items: Incident[]; onOpen: (id: string) => void }) {
  const { t } = useTranslation();
  const { setNodeRef, isOver } = useDroppable({ id: status });
  return (
    <section ref={setNodeRef} aria-label={status} className={cn("flex min-h-64 w-64 shrink-0 flex-col rounded-lg border border-line bg-surface-2/60 sm:w-auto sm:flex-1", isOver && "border-accent bg-accent-soft/40")}>
      <header className="flex items-center justify-between px-3 py-2 text-xs font-medium capitalize">
        {t(`status.${status}`, status.replace("_", " ").toLowerCase())}
        <span className="rounded bg-surface px-1.5 text-[11px] tabular-nums text-muted">{items.length}</span>
      </header>
      <div className="flex-1 space-y-2 p-2 pt-0">
        {items.map((i) => <Card key={i.id} incident={i} onOpen={onOpen} />)}
      </div>
    </section>
  );
}

export function Board({ incidents, onMove, onOpen }: { incidents: Incident[]; onMove: (id: string, status: IncidentStatus) => void; onOpen: (id: string) => void }) {
  const { t } = useTranslation();
  // A small distance threshold keeps a plain click (open the sheet) from starting a drag.
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  function onDragEnd(event: DragEndEvent) {
    const target = event.over?.id as IncidentStatus | undefined;
    const from = event.active.data.current?.status as IncidentStatus | undefined;
    if (!target || !from || target === from) return;
    if (!NEXT_STATUSES[from].includes(target)) {
      toast.error(t("incident.notAllowed", "{{from}} cannot move straight to {{to}}", { from: from.toLowerCase(), to: target.toLowerCase() }));
      return;
    }
    onMove(String(event.active.id), target);
  }

  return (
    <DndContext sensors={sensors} onDragEnd={onDragEnd}>
      <div className="flex gap-3 overflow-x-auto pb-2">
        {COLUMNS.map((status) => <Column key={status} status={status} items={incidents.filter((i) => i.status === status)} onOpen={onOpen} />)}
      </div>
    </DndContext>
  );
}
