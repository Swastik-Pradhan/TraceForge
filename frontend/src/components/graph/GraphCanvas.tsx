import { useEffect, useMemo } from "react";
import dagre from "@dagrejs/dagre";
import {
  Background,
  BackgroundVariant,
  Controls,
  MarkerType,
  MiniMap,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import { Maximize2 } from "lucide-react";
import type { GraphEdgeDTO, GraphNodeDTO } from "../../types/traceforge";
import { CodeNode } from "./CodeNode";

interface GraphCanvasProps {
  nodes: GraphNodeDTO[];
  edges: GraphEdgeDTO[];
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
}

const NODE_TYPES = { codeNode: CodeNode };

const EDGE_COLORS: Record<string, string> = {
  IMPORTS: "#3b82f6",
  CALLS: "#22d3ee",
  INSTANTIATES: "#a855f7",
  DEPENDS_ON: "#f59e0b",
  TESTS: "#10b981",
  CONTAINS: "#475569",
};

const LEGEND_ITEMS = [
  { label: "IMPORTS", color: "#3b82f6" },
  { label: "CALLS", color: "#22d3ee" },
  { label: "INSTANTIATES", color: "#a855f7" },
  { label: "DEPENDS_ON", color: "#f59e0b" },
  { label: "TESTS", color: "#10b981" },
  { label: "CONTAINS", color: "#475569" },
];

function layoutWithDagre(
  rawNodes: GraphNodeDTO[],
  rawEdges: GraphEdgeDTO[],
  selectedNodeId: string | null
): { nodes: Node[]; edges: Edge[] } {
  const uniqueNodes = Array.from(new Map(rawNodes.map((n) => [n.id, n])).values());
  const layoutDir: "LR" | "TB" = uniqueNodes.length > 20 ? "TB" : "LR";
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({
    rankdir: layoutDir,
    nodesep: layoutDir === "TB" ? 26 : 36,
    ranksep: layoutDir === "TB" ? 84 : 100,
    edgesep: 18,
    marginx: 24,
    marginy: 24,
  });

  for (const n of uniqueNodes) {
    g.setNode(n.id, { width: 224, height: 76 });
  }
  for (const e of rawEdges) {
    if (g.hasNode(e.source) && g.hasNode(e.target)) {
      g.setEdge(e.source, e.target);
    }
  }

  dagre.layout(g);

  const flowNodes: Node[] = uniqueNodes.map((n) => {
    const pos = g.node(n.id) ?? { x: 0, y: 0 };
    const filePath =
      typeof n.properties.file_path === "string"
        ? n.properties.file_path
        : typeof n.properties.language === "string"
          ? n.properties.language
          : undefined;
    return {
      id: n.id,
      type: "codeNode",
      position: { x: pos.x - 112, y: pos.y - 38 },
      selected: n.id === selectedNodeId,
      data: {
        label: n.label,
        nodeType: n.node_type,
        subtitle: filePath,
        layoutDir,
      },
    };
  });

  const hideContainsLabels = rawEdges.length > 20;
  const hideAllLabels = rawEdges.length > 85;

  const flowEdges: Edge[] = rawEdges.map((e) => {
    const stroke = EDGE_COLORS[e.relationship] ?? "#64748b";
    const showLabel =
      !hideAllLabels && !(hideContainsLabels && e.relationship === "CONTAINS");
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      label: showLabel ? e.relationship : undefined,
      animated: e.relationship === "CALLS" && rawEdges.length <= 120,
      style: {
        stroke,
        strokeWidth: e.relationship === "CONTAINS" ? 1 : 1.7,
        opacity: e.relationship === "CONTAINS" ? 0.48 : 0.9,
      },
      labelStyle: {
        fill: "#cbd5e1",
        fontSize: 10,
        fontFamily: "JetBrains Mono, monospace",
      },
      labelBgStyle: {
        fill: "#0b0e14",
        fillOpacity: 0.92,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: stroke,
        width: 14,
        height: 14,
      },
    };
  });

  return { nodes: flowNodes, edges: flowEdges };
}

function GraphCanvasInner({
  nodes,
  edges,
  selectedNodeId,
  onSelectNode,
}: GraphCanvasProps) {
  const { fitView } = useReactFlow();
  const layout = useMemo(
    () => layoutWithDagre(nodes, edges, selectedNodeId),
    [nodes, edges, selectedNodeId]
  );

  // Build a signature of the current graph structure so fitView runs reliably
  // whenever repositories, filters, or focus neighborhoods change.
  const graphSignature = useMemo(
    () => `${nodes.length}:${edges.length}:${nodes[0]?.id ?? ""}:${nodes[nodes.length - 1]?.id ?? ""}`,
    [nodes, edges]
  );

  useEffect(() => {
    const raf = window.requestAnimationFrame(() => {
      fitView({ padding: 0.12, maxZoom: 1.15, duration: 220 });
    });
    return () => window.cancelAnimationFrame(raf);
  }, [graphSignature, fitView]);

  return (
    <div className="h-full w-full bg-[#090b0f]">
      <ReactFlow
        nodes={layout.nodes}
        edges={layout.edges}
        nodeTypes={NODE_TYPES}
        onNodeClick={(_evt, node) => onSelectNode(node.id)}
        fitView
        fitViewOptions={{ padding: 0.12, maxZoom: 1.15 }}
        minZoom={0.08}
        maxZoom={1.75}
        proOptions={{ hideAttribution: true }}
      >
        <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="#1f2533" />
        <Controls />
        <MiniMap
          className="hidden md:block"
          nodeColor={(n) => {
            const nt = (n.data as { nodeType?: string })?.nodeType;
            if (nt === "Test") return "#10b981";
            if (nt === "Function") return "#22d3ee";
            if (nt === "Class") return "#818cf8";
            if (nt === "Dependency") return "#f59e0b";
            return "#3b82f6";
          }}
          maskColor="rgba(9, 11, 15, 0.75)"
        />
        <Panel position="top-right" className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => fitView({ padding: 0.12, maxZoom: 1.15, duration: 240 })}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#262d3e] bg-[#10131a]/95 px-2.5 py-1.5 font-mono text-[11px] font-medium text-slate-200 shadow-sm backdrop-blur hover:border-blue-500/50 hover:text-white"
            title="Reset zoom and center graph to viewport"
          >
            <Maximize2 className="h-3 w-3 text-blue-400" aria-hidden="true" />
            Fit View
          </button>
        </Panel>
        <Panel
          position="top-left"
          className="hidden sm:flex flex-wrap items-center gap-2.5 rounded-md border border-[#202634] bg-[#0d1017]/90 px-2.5 py-1.5 backdrop-blur"
        >
          {LEGEND_ITEMS.map((item) => (
            <span key={item.label} className="inline-flex items-center gap-1.5 font-mono text-[10px] text-slate-400">
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: item.color }}
                aria-hidden="true"
              />
              {item.label}
            </span>
          ))}
        </Panel>
      </ReactFlow>
    </div>
  );
}

export function GraphCanvas(props: GraphCanvasProps) {
  return (
    <ReactFlowProvider>
      <GraphCanvasInner {...props} />
    </ReactFlowProvider>
  );
}
