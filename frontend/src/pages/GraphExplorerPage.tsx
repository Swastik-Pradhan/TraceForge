import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Loader2, Network, RotateCcw, Search } from "lucide-react";
import { api } from "../api/client";
import { EmptyState } from "../components/common/EmptyState";
import { GraphCanvas } from "../components/graph/GraphCanvas";
import { NodeInspector } from "../components/graph/NodeInspector";
import type {
  GraphSubgraphResponse,
  NavSection,
  NodeDetailResponse,
  RepositorySummary,
} from "../types/traceforge";

interface GraphExplorerPageProps {
  activeRepo: RepositorySummary | null;
  onNavigate: (section: NavSection) => void;
  onSelectForImpact: (componentId: string) => void;
}

const NODE_FILTER_OPTIONS = ["File", "Class", "Function", "Test", "Dependency", "Module"];
const EDGE_FILTER_OPTIONS = ["IMPORTS", "CALLS", "INSTANTIATES", "DEPENDS_ON", "TESTS", "CONTAINS"];

export function GraphExplorerPage({
  activeRepo,
  onNavigate,
  onSelectForImpact,
}: GraphExplorerPageProps) {
  const [nodeTypes, setNodeTypes] = useState<string[]>([
    "File",
    "Class",
    "Function",
    "Test",
    "Dependency",
  ]);
  const [edgeTypes, setEdgeTypes] = useState<string[]>([
    "IMPORTS",
    "CALLS",
    "INSTANTIATES",
    "DEPENDS_ON",
    "TESTS",
    "CONTAINS",
  ]);
  const [searchInput, setSearchInput] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [focusNodeId, setFocusNodeId] = useState<string | null>(null);
  const [depth, setDepth] = useState(1);
  const [nodeLimit, setNodeLimit] = useState(60);

  const [graph, setGraph] = useState<GraphSubgraphResponse | null>(null);
  const [loadingGraph, setLoadingGraph] = useState(false);
  const [graphError, setGraphError] = useState<string | null>(null);

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [nodeDetail, setNodeDetail] = useState<NodeDetailResponse | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const loadGraph = useCallback(async () => {
    if (!activeRepo) return;
    setLoadingGraph(true);
    setGraphError(null);
    try {
      const res = await api.getGraph(activeRepo.id, {
        nodeTypes,
        edgeTypes,
        search: appliedSearch,
        focusNodeId,
        depth,
        limit: nodeLimit,
      });
      setGraph(res);
    } catch (err) {
      setGraphError(err instanceof Error ? err.message : "Failed to load Relate subgraph.");
    } finally {
      setLoadingGraph(false);
    }
  }, [activeRepo, nodeTypes, edgeTypes, appliedSearch, focusNodeId, depth, nodeLimit]);

  useEffect(() => {
    setSelectedNodeId(null);
    setNodeDetail(null);
    setFocusNodeId(null);
  }, [activeRepo?.id]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  async function handleSelectNode(nodeId: string) {
    if (!activeRepo) return;
    setSelectedNodeId(nodeId);
    setLoadingDetail(true);
    try {
      const detail = await api.getNodeDetail(activeRepo.id, nodeId);
      setNodeDetail(detail);
    } catch {
      setNodeDetail(null);
    } finally {
      setLoadingDetail(false);
    }
  }

  function toggleItem(list: string[], setList: (v: string[]) => void, item: string) {
    if (list.includes(item)) {
      if (list.length === 1) return; // keep at least one active
      setList(list.filter((x) => x !== item));
    } else {
      setList([...list, item]);
    }
  }

  function handleSearchSubmit(e: FormEvent) {
    e.preventDefault();
    setFocusNodeId(null);
    setAppliedSearch(searchInput.trim());
  }

  if (!activeRepo) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">
          Dependency Graph Explorer
        </h1>
        <EmptyState
          icon={Network}
          title="Select or Analyze a Repository"
          description="Load the sample repository or analyze a public GitHub repository from the Dashboard to explore its Relate by Neo4j knowledge graph."
          action={
            <button
              type="button"
              onClick={() => onNavigate("dashboard")}
              className="rounded-md bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
            >
              Go to Dashboard
            </button>
          }
        />
      </div>
    );
  }

  return (
    <div className="flex h-[calc(100vh-8.5rem)] min-h-[540px] flex-col gap-3">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-slate-100">
            Dependency Graph Explorer
          </h1>
          <div className="flex flex-wrap items-center gap-2 font-mono text-xs text-slate-400">
            <span>
              {graph
                ? `Rendered ${graph.nodes.length} of ${graph.total_matching_nodes || graph.nodes.length} matching (${graph.total_nodes_in_repo} total repo entities) · ${graph.edges.length} of ${graph.total_edges_in_repo} edges`
                : "Querying Relate knowledge graph..."}
              {focusNodeId ? " · Neighborhood focus" : ""}
            </span>
            {graph?.truncated ? (
              <span className="rounded border border-amber-500/35 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                TRUNCATED AT {graph.applied_limit} NODES — FILTER OR INCREASE LIMIT
              </span>
            ) : null}
          </div>
        </div>

        <search>
          <form onSubmit={handleSearchSubmit} className="flex flex-wrap items-center gap-2">
            <label htmlFor="graph-search" className="sr-only">
              Search graph nodes
            </label>
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500"
                aria-hidden="true"
              />
              <input
                id="graph-search"
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Filter file, class, function..."
                className="w-56 rounded-md border border-[#242b3b] bg-[#10131a] py-1.5 pl-8 pr-2.5 font-mono text-xs text-slate-100 placeholder:text-slate-600 focus:border-blue-500"
              />
            </div>
            <button
              type="submit"
              className="rounded-md border border-[#262d3e] bg-[#141822] px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-blue-500/40"
            >
              Filter
            </button>
            {(focusNodeId || appliedSearch) ? (
              <button
                type="button"
                onClick={() => {
                  setFocusNodeId(null);
                  setSearchInput("");
                  setAppliedSearch("");
                }}
                className="inline-flex items-center gap-1 rounded-md border border-[#262d3e] bg-[#141822] px-2.5 py-1.5 text-xs text-slate-300 hover:text-white"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                Reset
              </button>
            ) : null}
          </form>
        </search>
      </div>

      {/* Filter Pills */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#1f2430] bg-[#10131a] px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 font-mono text-[11px] uppercase text-slate-500">Nodes:</span>
          {NODE_FILTER_OPTIONS.map((nt) => {
            const active = nodeTypes.includes(nt);
            return (
              <button
                key={nt}
                type="button"
                aria-pressed={active}
                onClick={() => toggleItem(nodeTypes, setNodeTypes, nt)}
                className={`rounded border px-2 py-0.5 font-mono text-[11px] transition-colors ${
                  active
                    ? "border-blue-500/40 bg-blue-500/15 text-blue-200"
                    : "border-[#232938] bg-[#0c0f15] text-slate-500 hover:text-slate-300"
                }`}
              >
                {nt}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 font-mono text-[11px] uppercase text-slate-500">Edges:</span>
          {EDGE_FILTER_OPTIONS.map((et) => {
            const active = edgeTypes.includes(et);
            return (
              <button
                key={et}
                type="button"
                aria-pressed={active}
                onClick={() => toggleItem(edgeTypes, setEdgeTypes, et)}
                className={`rounded border px-2 py-0.5 font-mono text-[11px] transition-colors ${
                  active
                    ? "border-cyan-500/35 bg-cyan-500/10 text-cyan-200"
                    : "border-[#232938] bg-[#0c0f15] text-slate-500 hover:text-slate-300"
                }`}
              >
                {et}
              </button>
            );
          })}
          <label className="ml-2 flex items-center gap-1.5 font-mono text-[11px] text-slate-400">
            Limit
            <select
              value={nodeLimit}
              onChange={(e) => setNodeLimit(Number(e.target.value))}
              className="rounded border border-[#242b3b] bg-[#0b0e14] px-1.5 py-0.5 text-slate-200"
            >
              <option value={60}>60</option>
              <option value={80}>80</option>
              <option value={140}>140</option>
              <option value={250}>250</option>
              <option value={350}>350</option>
            </select>
          </label>
          {focusNodeId ? (
            <label className="ml-2 flex items-center gap-1.5 font-mono text-[11px] text-slate-400">
              Hops
              <select
                value={depth}
                onChange={(e) => setDepth(Number(e.target.value))}
                className="rounded border border-[#242b3b] bg-[#0b0e14] px-1.5 py-0.5 text-slate-200"
              >
                <option value={1}>1</option>
                <option value={2}>2</option>
                <option value={3}>3</option>
              </select>
            </label>
          ) : null}
        </div>
      </div>

      {/* Canvas + Inspector Split */}
      <div className="relative flex flex-1 min-h-0 flex-col overflow-hidden rounded-lg border border-[#222836] bg-[#090b0f] lg:flex-row">
        <div className="relative flex-1 min-h-[340px]">
          {loadingGraph ? (
            <div className="flex h-full items-center justify-center text-xs text-slate-400">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-blue-400" aria-hidden="true" />
              Loading Relate by Neo4j graph...
            </div>
          ) : graphError ? (
            <div className="flex h-full items-center justify-center p-6 text-center text-xs text-rose-300">
              {graphError}
            </div>
          ) : graph && graph.nodes.length > 0 ? (
            <GraphCanvas
              nodes={graph.nodes}
              edges={graph.edges}
              selectedNodeId={selectedNodeId}
              onSelectNode={handleSelectNode}
            />
          ) : (
            <div className="flex h-full items-center justify-center p-6 text-center text-xs text-slate-500">
              No nodes match the current filter criteria.
            </div>
          )}
        </div>

        {(selectedNodeId || nodeDetail) ? (
          <NodeInspector
            detail={nodeDetail}
            loading={loadingDetail}
            onClose={() => {
              setSelectedNodeId(null);
              setNodeDetail(null);
            }}
            onFocusNode={(nid) => {
              setFocusNodeId(nid);
              handleSelectNode(nid);
            }}
            onAnalyzeImpact={(nid) => {
              onSelectForImpact(nid);
              onNavigate("impact");
            }}
          />
        ) : null}
      </div>
    </div>
  );
}
