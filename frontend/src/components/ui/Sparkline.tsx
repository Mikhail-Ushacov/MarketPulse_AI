interface SparklineProps {
  values: number[];
  width?: number;
  height?: number;
  tone?: "accent" | "ok" | "bad";
  label?: string;
}

/** Tiny inline trend line. Hand-rolled SVG, so a table row does not need a chart library. */
export function Sparkline({ values, width = 96, height = 28, tone = "accent", label }: SparklineProps) {
  if (values.length < 2) {
    return <span className="text-[11px] text-muted">—</span>;
  }
  const low = Math.min(...values);
  const high = Math.max(...values);
  const span = high - low || 1;
  const step = width / (values.length - 1);
  const points = values
    .map((v, i) => `${(i * step).toFixed(1)},${(height - 2 - ((v - low) / span) * (height - 4)).toFixed(1)}`)
    .join(" ");
  const colour = { accent: "var(--accent)", ok: "var(--ok)", bad: "var(--bad)" }[tone];
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label ?? "trend"}>
      <polyline points={points} fill="none" stroke={colour} strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
