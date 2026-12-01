import type { LucideIcon } from "lucide-react";

interface MetricCardProps {
  label: string;
  value: number | string;
  sublabel?: string;
  icon: LucideIcon;
  accent?: "blue" | "emerald" | "amber" | "slate";
}

const ACCENT_MAP: Record<NonNullable<MetricCardProps["accent"]>, string> = {
  blue: "text-blue-400 bg-blue-500/10 border-blue-500/20",
  emerald: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
  amber: "text-amber-400 bg-amber-500/10 border-amber-500/20",
  slate: "text-slate-300 bg-slate-500/10 border-slate-500/20",
};

export function MetricCard({
  label,
  value,
  sublabel,
  icon: Icon,
  accent = "blue",
}: MetricCardProps) {
  return (
    <article className="rounded-lg border border-[#222836] bg-[#10131a] p-4 transition-colors hover:border-[#2e364a]">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
            {label}
          </p>
          <p className="mt-2 font-mono text-2xl font-semibold tracking-tight text-slate-100">
            {value}
          </p>
          {sublabel ? (
            <p className="mt-1 truncate text-xs text-slate-500">{sublabel}</p>
          ) : null}
        </div>
        <div className={`rounded-md border p-2 ${ACCENT_MAP[accent]}`}>
          <Icon className="h-4 w-4" aria-hidden="true" />
        </div>
      </div>
    </article>
  );
}
