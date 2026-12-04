import { cn, fmtScore } from "@/lib/utils";

/** Circular score (0-10) like the reference design's score rings. */
export function ScoreRing({ value, label, size = 104, color = "hsl(var(--primary))", sub }: { value: number | null | undefined; label: string; size?: number; color?: string; sub?: string }) {
  const r = (size - 14) / 2;
  const c = 2 * Math.PI * r;
  const pct = value === null || value === undefined ? 0 : Math.max(0, Math.min(1, value / 10));
  return (
    <div className="flex flex-col items-center gap-2">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90" role="img" aria-label={`${label}: ${fmtScore(value)} out of 10`}>
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="hsl(var(--muted))" strokeWidth="9" />
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth="9" strokeLinecap="round"
            strokeDasharray={c} strokeDashoffset={c * (1 - pct)} style={{ transition: "stroke-dashoffset .8s ease" }} />
        </svg>
        <div className="absolute inset-0 grid place-items-center">
          <span className={cn("text-2xl font-semibold tabular-nums")}>{fmtScore(value)}</span>
        </div>
      </div>
      <div className="text-center">
        <p className="text-sm font-medium">{label}</p>
        {sub && <p className="text-xs text-muted-foreground">{sub}</p>}
      </div>
    </div>
  );
}

export function MetricBar({ label, value, max = 10, suffix = "", tone }: { label: string; value: number | null | undefined; max?: number; suffix?: string; tone?: string }) {
  const pct = value === null || value === undefined ? 0 : (value / max) * 100;
  const t = tone ?? (value === null || value === undefined ? "bg-muted" : value / max >= 0.75 ? "bg-primary" : value / max >= 0.45 ? "bg-warning" : "bg-destructive");
  return (
    <div className="space-y-1.5">
      <div className="flex justify-between text-sm"><span>{label}</span><span className="tabular-nums text-muted-foreground">{value === null || value === undefined ? "—" : `${value.toFixed(1)}${suffix}`}</span></div>
      <div className="h-2 overflow-hidden rounded-full bg-muted"><div className={cn("h-full rounded-full transition-all", t)} style={{ width: `${Math.min(100, pct)}%` }} /></div>
    </div>
  );
}
