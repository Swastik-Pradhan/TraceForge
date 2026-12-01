interface StatusBadgeProps {
  variant: "confirmed" | "estimate" | "sample" | "low" | "medium" | "high" | "critical" | "neutral";
  label: string;
}

const STYLES: Record<StatusBadgeProps["variant"], string> = {
  confirmed: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  estimate: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  sample: "border-blue-500/30 bg-blue-500/10 text-blue-300",
  low: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  medium: "border-blue-500/30 bg-blue-500/10 text-blue-300",
  high: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  critical: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  neutral: "border-[#2a3142] bg-[#161b24] text-slate-300",
};

export function StatusBadge({ variant, label }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${STYLES[variant]}`}
    >
      {label}
    </span>
  );
}
