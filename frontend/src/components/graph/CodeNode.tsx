import { Handle, Position, type NodeProps } from "@xyflow/react";
import { Box, FileCode2, FlaskConical, Package, Wrench } from "lucide-react";

export interface CodeNodeData {
  label: string;
  nodeType: string;
  subtitle?: string;
  selected?: boolean;
  layoutDir?: "LR" | "TB";
  [key: string]: unknown;
}

const TYPE_STYLES: Record<string, { border: string; badge: string; icon: typeof FileCode2 }> = {
  File: {
    border: "border-blue-500/40 bg-[#111726]",
    badge: "bg-blue-500/15 text-blue-300 border-blue-500/30",
    icon: FileCode2,
  },
  Class: {
    border: "border-indigo-500/40 bg-[#131625]",
    badge: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
    icon: Box,
  },
  Function: {
    border: "border-cyan-500/40 bg-[#101922]",
    badge: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
    icon: Wrench,
  },
  Test: {
    border: "border-emerald-500/40 bg-[#101c1a]",
    badge: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    icon: FlaskConical,
  },
  Dependency: {
    border: "border-amber-500/35 bg-[#1b1710]",
    badge: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    icon: Package,
  },
  Module: {
    border: "border-amber-500/35 bg-[#1b1710]",
    badge: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    icon: Package,
  },
};

export function CodeNode({ data, selected }: NodeProps) {
  const typed = data as CodeNodeData;
  const style = TYPE_STYLES[typed.nodeType] ?? {
    border: "border-[#2a3142] bg-[#141822]",
    badge: "bg-slate-500/15 text-slate-300 border-slate-500/30",
    icon: FileCode2,
  };
  const Icon = style.icon;
  const isVertical = typed.layoutDir === "TB";

  return (
    <div
      className={`min-w-[180px] max-w-[230px] rounded-md border px-3 py-2 shadow-sm transition-colors ${
        style.border
      } ${selected ? "ring-2 ring-blue-400 border-blue-400" : ""}`}
    >
      <Handle
        type="target"
        position={isVertical ? Position.Top : Position.Left}
        className="!h-2 !w-2 !border-[#090b0f] !bg-slate-400"
      />
      <div className="flex items-center justify-between gap-2">
        <span
          className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium ${style.badge}`}
        >
          <Icon className="h-2.5 w-2.5" aria-hidden="true" />
          {typed.nodeType}
        </span>
      </div>
      <p className="mt-1.5 truncate font-mono text-xs font-medium text-slate-100" title={typed.label}>
        {typed.label}
      </p>
      {typed.subtitle ? (
        <p className="mt-0.5 truncate font-mono text-[10px] text-slate-400" title={typed.subtitle}>
          {typed.subtitle}
        </p>
      ) : null}
      <Handle
        type="source"
        position={isVertical ? Position.Bottom : Position.Right}
        className="!h-2 !w-2 !border-[#090b0f] !bg-blue-400"
      />
    </div>
  );
}
