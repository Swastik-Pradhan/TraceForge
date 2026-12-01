import type {
  AnalysisJobStatus,
  ComponentOption,
  ConversationTurnInput,
  DeleteRepositoryResponse,
  GraphSubgraphResponse,
  HealthResponse,
  ImpactAnalysisResponse,
  InvestigateResponse,
  NodeDetailResponse,
  RepositorySummary,
  SettingsStatusResponse,
} from "../types/traceforge";

declare global {
  interface Window {
    __TRACEFORGE_CONFIG__?: {
      API_BASE_URL?: string;
    };
  }
}

const DEMO_TOKEN_STORAGE_KEY = "traceforge_demo_token";

export function getDemoToken(): string {
  try {
    return window.sessionStorage.getItem(DEMO_TOKEN_STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setDemoToken(token: string): void {
  try {
    const trimmed = token.trim();
    if (trimmed) {
      window.sessionStorage.setItem(DEMO_TOKEN_STORAGE_KEY, trimmed);
    } else {
      window.sessionStorage.removeItem(DEMO_TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors in restricted contexts
  }
}

export function clearDemoToken(): void {
  setDemoToken("");
}

function resolveApiBase(): string {
  const runtimeUrl = window.__TRACEFORGE_CONFIG__?.API_BASE_URL?.trim();
  const buildUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();
  return (runtimeUrl || buildUrl || "http://localhost:8000").replace(/\/+$/, "");
}

const API_BASE = resolveApiBase();

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const demoToken = getDemoToken();
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(demoToken ? { "X-Demo-Token": demoToken } : {}),
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") {
        detail = data.detail;
      } else if (Array.isArray(data?.detail)) {
        detail = data.detail.map((d: { msg?: string }) => d.msg || "").join("; ");
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => requestJson<HealthResponse>("/api/health"),
  settings: () => requestJson<SettingsStatusResponse>("/api/settings"),

  listRepositories: () => requestJson<RepositorySummary[]>("/api/repositories"),
  listJobs: () => requestJson<AnalysisJobStatus[]>("/api/repositories/jobs"),
  getJob: (jobId: string) => requestJson<AnalysisJobStatus>(`/api/repositories/jobs/${jobId}`),
  analyzeRepository: (githubUrl: string, branch?: string) =>
    requestJson<AnalysisJobStatus>("/api/repositories/analyze", {
      method: "POST",
      body: JSON.stringify({ github_url: githubUrl, branch: branch || null }),
    }),
  loadSampleRepository: () =>
    requestJson<AnalysisJobStatus>("/api/repositories/sample", {
      method: "POST",
    }),
  deleteRepository: (repoId: string) =>
    requestJson<DeleteRepositoryResponse>(
      `/api/repositories/${encodeURIComponent(repoId)}`,
      {
        method: "DELETE",
      }
    ),

  getGraph: (
    repoId: string,
    opts?: {
      nodeTypes?: string[];
      edgeTypes?: string[];
      search?: string;
      focusNodeId?: string | null;
      depth?: number;
      limit?: number;
    }
  ) => {
    const params = new URLSearchParams();
    if (opts?.nodeTypes?.length) params.set("node_types", opts.nodeTypes.join(","));
    if (opts?.edgeTypes?.length) params.set("edge_types", opts.edgeTypes.join(","));
    if (opts?.search) params.set("search", opts.search);
    if (opts?.focusNodeId) params.set("focus_node_id", opts.focusNodeId);
    if (opts?.depth) params.set("depth", String(opts.depth));
    if (opts?.limit) params.set("limit", String(opts.limit));
    const qs = params.toString();
    return requestJson<GraphSubgraphResponse>(
      `/api/graph/${encodeURIComponent(repoId)}${qs ? `?${qs}` : ""}`
    );
  },

  getNodeDetail: (repoId: string, nodeId: string) =>
    requestJson<NodeDetailResponse>(
      `/api/graph/${encodeURIComponent(repoId)}/node?node_id=${encodeURIComponent(nodeId)}`
    ),

  getImpactComponents: (repoId: string, search?: string) => {
    const qs = search ? `?search=${encodeURIComponent(search)}` : "";
    return requestJson<ComponentOption[]>(
      `/api/impact/${encodeURIComponent(repoId)}/components${qs}`
    );
  },

  runImpactAnalysis: (
    repoId: string,
    componentId: string,
    proposedChange: string,
    maxDepth = 4
  ) =>
    requestJson<ImpactAnalysisResponse>(
      `/api/impact/${encodeURIComponent(repoId)}/analyze`,
      {
        method: "POST",
        body: JSON.stringify({
          component_id: componentId,
          proposed_change: proposedChange,
          max_depth: maxDepth,
        }),
      }
    ),

  investigate: (
    repoId: string,
    question: string,
    focusNodeId?: string | null,
    history: ConversationTurnInput[] = []
  ) =>
    requestJson<InvestigateResponse>(
      `/api/investigate/${encodeURIComponent(repoId)}`,
      {
        method: "POST",
        body: JSON.stringify({
          question,
          focus_node_id: focusNodeId || null,
          history,
        }),
      }
    ),
};
