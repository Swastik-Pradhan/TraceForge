import { Activity, ArrowDownLeft, ArrowUpRight, Compass, Loader2, X } from "lucide-react";
import type { NodeDetailResponse } from "../../types/traceforge";
import { StatusBadge } from "../common/StatusBadge";

interface NodeInspectorProps {
  detail: NodeDetailResponse | null;
  loading: boolean;
  onClose: () => void;
  onFocusNode: (nodeId: string) => void;
  onAnalyzeImpact: (nodeId: string) => void;
}

export function NodeInspector({
  detail,
  loading,
  onClose,
  onFocusNode,
  onAnalyzeImpact,
}: NodeInspectorProps) {
  if (loading) {
    return (
      <aside className="flex h-full w-full flex-col items-center justify-center border-l border-[#1f2430] bg-[#0e1118] p-6 text-slate-400 lg:w-96">
        <Loader2 className="h-5 w-5 animate-spin text-blue-400" aria-hidden="true" />
        <p className="mt-2 text-xs">Loading node details from Relate by Neo4j...</p>
      </aside>
    );
  }

  if (!detail) {
    return (
      <aside className="flex h-full w-full flex-col items-center justify-center border-l border-[#1f2430] bg-[#0e1118] p-6 text-center lg:w-96">
        <p className="text-xs font-medium text-slate-300">Select a node in the graph</p>
        <p className="mt-1 text-xs text-slate-500">
          Inspect properties, incoming/outgoing Relate by Neo4j relationships, and source code excerpts.
        </p>
      </aside>
    );
  }

  const { node, incoming, outgoing, code_excerpt, excerpt_start_line } = detail;
  const canImpact =
    node.node_type === "File" ||
    node.node_type === "Class" ||
    node.node_type === "Function";

  return (
    <aside
      aria-label="Node inspector"
      className="flex h-full w-full flex-col border-l border-[#1f2430] bg-[#0e1118] lg:w-96 shrink-0"
    >
      <div className="flex items-start justify-between gap-2 border-b border-[#1f2430] p-4">
        <div className="min-w-0">
          <StatusBadge variant="neutral" label={node.node_type} />
          <h2 className="mt-2 break-all font-mono text-sm font-semibold text-slate-100">
            {node.label}
          </h2>
          {typeof node.properties.file_path === "string" ? (
            <p className="mt-0.5 truncate font-mono text-[11px] text-slate-400">
              {node.properties.file_path}
              {node.properties.start_line ? `:${String(node.properties.start_line)}` : ""}
            </p>
          ) : null}
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded p-1 text-slate-400 hover:bg-[#171c26] hover:text-slate-200"
          aria-label="Close node inspector"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-[#1f2430] px-4 py-2.5">
        <button
          type="button"
          onClick={() => onFocusNode(node.id)}
          className="inline-flex items-center gap-1.5 rounded border border-[#252c3d] bg-[#141822] px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-blue-500/40 hover:text-blue-300"
        >
          <Compass className="h-3.5 w-3.5" aria-hidden="true" />
          Explore Neighborhood
        </button>
        {canImpact ? (
          <button
            type="button"
            onClick={() => onAnalyzeImpact(node.id)}
            className="inline-flex items-center gap-1.5 rounded border border-blue-500/35 bg-blue-500/15 px-2.5 py-1 text-xs font-medium text-blue-200 hover:bg-blue-500/25"
          >
            <Activity className="h-3.5 w-3.5" aria-hidden="true" />
            Analyze Impact
          </button>
        ) : null}
      </div>

      <div className="scroll-region flex-1 space-y-5 p-4 text-xs">
        <section>
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Properties
          </h3>
          <dl className="mt-2 space-y-1.5 rounded-md border border-[#1f2430] bg-[#121620] p-2.5">
            {Object.entries(node.properties)
              .filter(([k, v]) => k !== "id" && k !== "repo_id" && v !== "" && v !== null)
              .slice(0, 10)
              .map(([k, v]) => (
                <div key={k} className="flex items-start justify-between gap-2">
                  <dt className="font-mono text-[11px] text-slate-500">{k}</dt>
                  <dd className="max-w-[200px] truncate text-right font-mono text-[11px] text-slate-200">
                    {String(v)}
                  </dd>
                </div>
              ))}
          </dl>
        </section>

        <section>
          <h3 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <ArrowDownLeft className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
            Incoming ({incoming.length})
          </h3>
          {incoming.length === 0 ? (
            <p className="mt-1.5 text-slate-500">No incoming relationships.</p>
          ) : (
            <ul className="mt-2 space-y-1.5">
              {incoming.map((rel, idx) => (
                <li key={`${rel.id}-${idx}`}>
                  <button
                    type="button"
                    onClick={() => onFocusNode(rel.id)}
                    className="flex w-full items-center justify-between gap-2 rounded border border-[#1f2430] bg-[#121620] px-2.5 py-1.5 text-left hover:border-[#2e374c]"
                  >
                    <span className="truncate font-mono text-[11px] text-slate-200">
                      {rel.label}
                    </span>
                    <span className="shrink-0 font-mono text-[10px] text-emerald-300">
                      {rel.relationship}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section>
          <h3 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <ArrowUpRight className="h-3.5 w-3.5 text-blue-400" aria-hidden="true" />
            Outgoing ({outgoing.length})
          </h3>
          {outgoing.length === 0 ? (
            <p className="mt-1.5 text-slate-500">No outgoing relationships.</p>
          ) : (
            <ul className="mt-2 space-y-1.5">
              {outgoing.map((rel, idx) => (
                <li key={`${rel.id}-${idx}`}>
                  <button
                    type="button"
                    onClick={() => onFocusNode(rel.id)}
                    className="flex w-full items-center justify-between gap-2 rounded border border-[#1f2430] bg-[#121620] px-2.5 py-1.5 text-left hover:border-[#2e374c]"
                  >
                    <span className="truncate font-mono text-[11px] text-slate-200">
                      {rel.label}
                    </span>
                    <span className="shrink-0 font-mono text-[10px] text-blue-300">
                      {rel.relationship}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {code_excerpt ? (
          <section>
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Source Excerpt {excerpt_start_line ? `(Line ${excerpt_start_line}+)` : ""}
            </h3>
            <pre
              role="region"
              aria-label="Source code excerpt"
              tabIndex={0}
              className="mt-2 max-h-64 overflow-auto rounded-md border border-[#1f2430] bg-[#090b0f] p-3 font-mono text-[11px] leading-relaxed text-slate-300"
            >
              <code>{code_excerpt}</code>
            </pre>
          </section>
        ) : null}
      </div>
    </aside>
  );
}
