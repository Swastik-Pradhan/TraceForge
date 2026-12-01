export type NavSection =
  | "dashboard"
  | "repositories"
  | "graph"
  | "impact"
  | "investigate"
  | "settings";

export interface RelateHealth {
  connected: boolean;
  engine: string;
  version: string | null;
  db_path: string;
  persistent: boolean;
  exists_on_disk: boolean;
  size_bytes: number;
  node_count: number;
  error: string | null;
}

export interface Neo4jHealth {
  connected: boolean;
  uri: string;
  database: string;
  server: string | null;
  version: string | null;
  edition: string | null;
  error: string | null;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  app: string;
  version: string;
  graph_backend: string;
  relate: RelateHealth;
  neo4j: Neo4jHealth;
  neo4j_secondary_enabled: boolean;
  llm_configured: boolean;
  llm_provider: string;
  llm_model?: string;
  demo_auth_required?: boolean;
  rate_limit_enabled?: boolean;
}

export interface RepositorySummary {
  id: string;
  name: string;
  owner: string;
  url: string;
  branch: string;
  status: string;
  is_sample: boolean;
  analyzed_at: string;
  file_count: number;
  class_count: number;
  function_count: number;
  symbol_count: number;
  dependency_count: number;
  test_count: number;
  edge_count: number;
  languages: Record<string, number>;
  unsupported_files: number;
  parse_errors: number;
  warnings: string[];
}

export interface AnalysisJobStatus {
  job_id: string;
  repo_id: string;
  status: "queued" | "cloning" | "parsing" | "building_graph" | "completed" | "failed";
  stage_label: string;
  progress: number;
  message: string;
  started_at: string;
  completed_at: string | null;
  error: string | null;
  repository: RepositorySummary | null;
}

export interface GraphNodeDTO {
  id: string;
  label: string;
  node_type: string;
  properties: Record<string, unknown>;
}

export interface GraphEdgeDTO {
  id: string;
  source: string;
  target: string;
  relationship: string;
  properties: Record<string, unknown>;
}

export interface GraphSubgraphResponse {
  repo_id: string;
  total_nodes_in_repo: number;
  total_edges_in_repo: number;
  total_matching_nodes: number;
  applied_limit: number;
  truncated: boolean;
  nodes: GraphNodeDTO[];
  edges: GraphEdgeDTO[];
}

export interface NeighborLink {
  id: string;
  node_type: string;
  label: string;
  relationship: string;
  properties: Record<string, unknown>;
}

export interface NodeDetailResponse {
  node: GraphNodeDTO;
  incoming: NeighborLink[];
  outgoing: NeighborLink[];
  code_excerpt: string | null;
  excerpt_start_line: number | null;
}

export interface ComponentOption {
  id: string;
  node_type: "File" | "Class" | "Function";
  label: string;
  qualified_name: string;
  file_path: string;
  start_line: number | null;
  end_line: number | null;
  language: string | null;
}

export interface DependencyPathNode {
  id: string;
  node_type: string;
  name: string;
  file_path: string;
  start_line?: number | null;
}

export interface DependencyPathItem {
  nodes: DependencyPathNode[];
  relationships: string[];
  hop_count: number;
}

export interface ImpactedItem {
  id: string;
  name: string;
  node_type: string;
  file_path: string;
  start_line: number | null;
  hop_distance: number;
  impact_kind: "direct" | "indirect";
  confidence: "confirmed_graph" | "heuristic_estimate";
  relationship_chain: string[];
  evidence_path: DependencyPathNode[];
  reason: string;
}

export interface TestRecommendationItem {
  id: string | null;
  name: string;
  file_path: string;
  kind: "existing_test" | "suggested_test";
  framework: string | null;
  confidence: "confirmed_graph" | "heuristic_estimate" | "ai_estimate";
  target_component: string;
  reason: string;
  path_summary: string | null;
}

export interface UntestedComponentItem {
  id: string;
  name: string;
  node_type: string;
  file_path: string;
  impact_kind: "direct" | "indirect";
  reason: string;
}

export interface AIChangeAssessment {
  mode: "llm_grounded" | "deterministic_fallback";
  provider: string;
  model: string | null;
  summary: string;
  failure_scenarios: string[];
  prioritized_tests: string[];
  manual_review_areas: string[];
  supporting_evidence: string[];
  notice: string;
  limitations: string | null;
}

export interface ImpactAnalysisResponse {
  repo_id: string;
  target_component: ComponentOption;
  proposed_change: string;
  risk_level: "low" | "medium" | "high" | "critical";
  risk_explanation: string;
  summary: string;
  confirmed_notice: string;
  estimate_notice: string;
  metrics: {
    direct_affected: number;
    indirect_affected: number;
    existing_tests: number;
    suggested_tests: number;
    untested_components: number;
    dependency_paths: number;
  };
  direct_impacts: ImpactedItem[];
  indirect_impacts: ImpactedItem[];
  existing_tests: TestRecommendationItem[];
  suggested_tests: TestRecommendationItem[];
  untested_components: UntestedComponentItem[];
  dependency_paths: DependencyPathItem[];
  ai_change_assessment: string | null;
  ai_assessment?: AIChangeAssessment | null;
}

export interface ConversationTurnInput {
  role: "user" | "assistant";
  content: string;
}

export interface EvidenceReference {
  node_id: string;
  node_type: string;
  name: string;
  file_path: string | null;
  line: number | null;
  relationship_summary: string | null;
  snippet: string | null;
}

export interface DeleteRepositoryResponse {
  repo_id: string;
  graph_deleted: boolean;
  disk_deleted: boolean;
  removed_paths: string[];
  warnings: string[];
}

export interface InvestigateResponse {
  repo_id: string;
  question: string;
  answer: string;
  mode: "llm_grounded" | "deterministic_graph_fallback";
  provider: string;
  model: string | null;
  evidence: EvidenceReference[];
  graph_paths: string[];
  limitations: string | null;
  fallback_reason?: string | null;
  cached?: boolean;
  timestamp: string;
}

export interface SettingsStatusResponse {
  graph_backend: string;
  relate_connected: boolean;
  relate_version: string | null;
  relate_db_path: string;
  relate_persistent: boolean;
  relate_size_bytes: number;
  relate_node_count: number;
  relate_error: string | null;
  neo4j_secondary_enabled: boolean;
  neo4j_uri: string;
  neo4j_database: string;
  neo4j_connected: boolean;
  neo4j_version: string | null;
  neo4j_edition: string | null;
  neo4j_error: string | null;
  llm_provider: string;
  llm_model: string;
  llm_api_key_configured: boolean;
  demo_auth_required?: boolean;
  rate_limit_enabled?: boolean;
  rate_limit_ingest_per_min?: number;
  rate_limit_ai_per_min?: number;
  supported_languages: string[];
  max_repo_size_mb: number;
  max_files_per_repo: number;
}
