import { cn } from "@/lib/utils";

interface Row {
  left: string | null;
  right: string | null;
  kind: "same" | "del" | "add" | "change";
}

/** Turn a unified diff into aligned old/new rows. Hunk headers are dropped. */
export function parseUnifiedDiff(diff: string): Row[] {
  const rows: Row[] = [];
  let removed: string[] = [];
  let added: string[] = [];

  const flush = () => {
    const n = Math.max(removed.length, added.length);
    for (let i = 0; i < n; i++) {
      const left = removed[i] ?? null;
      const right = added[i] ?? null;
      rows.push({ left, right, kind: left !== null && right !== null ? "change" : left !== null ? "del" : "add" });
    }
    removed = [];
    added = [];
  };

  for (const line of diff.split("\n")) {
    if (line.startsWith("---") || line.startsWith("+++") || line.startsWith("@@")) continue;
    if (line.startsWith("-")) removed.push(line.slice(1));
    else if (line.startsWith("+")) added.push(line.slice(1));
    else {
      flush();
      if (line !== "" || rows.length) rows.push({ left: line.slice(1), right: line.slice(1), kind: "same" });
    }
  }
  flush();
  while (rows.length && rows[rows.length - 1]?.kind === "same" && rows[rows.length - 1]?.left === "") rows.pop();
  return rows;
}

export function DiffView({ diff }: { diff: string }) {
  const rows = parseUnifiedDiff(diff);
  const cell = (text: string | null, side: "left" | "right", kind: Row["kind"]) => (
    <pre
      className={cn(
        "min-h-5 overflow-x-auto whitespace-pre px-2 py-0.5 font-mono text-[11px] leading-5",
        text === null && "bg-surface-2/50",
        kind !== "same" && text !== null && (side === "left" ? "bg-bad-soft text-bad" : "bg-ok-soft text-ok"),
      )}
    >
      {text}
    </pre>
  );
  return (
    <div className="grid grid-cols-2 divide-x divide-line overflow-hidden rounded-md border border-line" role="table" aria-label="YAML diff">
      {rows.map((row, i) => (
        <div key={i} className="contents" role="row">
          {cell(row.left, "left", row.kind)}
          {cell(row.right, "right", row.kind)}
        </div>
      ))}
    </div>
  );
}
