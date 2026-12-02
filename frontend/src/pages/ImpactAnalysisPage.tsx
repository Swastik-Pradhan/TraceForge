import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  FlaskConical,
  GitCommitHorizontal,
  Loader2,
  ShieldAlert,
} from "lucide-react";
import { api } from "../api/client";
import { EmptyState } from "../components/common/EmptyState";
import { StatusBadge } from "../components/common/StatusBadge";
import { renderInlineMarkdown } from "../utils/markdown";
import type {
  ComponentOption,
  HealthResponse,
  ImpactAnalysisResponse,
  NavSection,
  RepositorySummary,
} from "../types/traceforge";

interface ImpactAnalysisPageProps {
  activeRepo: RepositorySummary | null;
  preselectedComponentId: string | null;
  health?: HealthResponse | null;
  onNavigate: (section: NavSection) => void;
}

export function ImpactAnalysisPage({
  activeRepo,
  preselectedComponentId,
  health,
  onNavigate,
}: ImpactAnalysisPageProps) {
  const [components, setComponents] = useState<ComponentOption[]>([]);
  const [filterText, setFilterText] = useState("");
  const [selectedComponentId, setSelectedComponentId] = useState<string>("");
  const [proposedChange, setProposedChange] = useState(
    "Modify function signature and return precision for downstream callers"
  );
  const [maxDepth, setMaxDepth] = useState(4);

  const [loadingComponents, setLoadingComponents] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<ImpactAnalysisResponse | null>(null);

  useEffect(() => {
    if (!activeRepo) return;
    let cancelled = false;
    setLoadingComponents(true);
    setReport(null);
    setError(null);

    api
      .getImpactComponents(activeRepo.id)
      .then((list) => {
        if (cancelled) return;
        setComponents(list);
        if (preselectedComponentId && list.some((c) => c.id === preselectedComponentId)) {
          setSelectedComponentId(preselectedComponentId);
        } else if (list.length > 0) {
          const preferred =
            list.find((c) => c.label.includes("calculate_tax")) ??
            list.find((c) => c.node_type === "Function") ??
            list[0];
          setSelectedComponentId(preferred.id);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load components.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingComponents(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeRepo, preselectedComponentId]);

  const filteredComponents = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return components;
    return components.filter(
      (c) =>
        c.label.toLowerCase().includes(q) ||
        c.file_path.toLowerCase().includes(q) ||
        c.node_type.toLowerCase().includes(q)
    );
  }, [components, filterText]);

  useEffect(() => {
    if (
      filteredComponents.length > 0 &&
      !filteredComponents.some((c) => c.id === selectedComponentId)
    ) {
      setSelectedComponentId(filteredComponents[0].id);
    }
  }, [filteredComponents, selectedComponentId]);

  async function handleAnalyze(e: FormEvent) {
    e.preventDefault();
    if (!activeRepo || !selectedComponentId || !proposedChange.trim()) return;
    setAnalyzing(true);
    setError(null);
    try {
      const res = await api.runImpactAnalysis(
        activeRepo.id,
        selectedComponentId,
        proposedChange.trim(),
        maxDepth
      );
      setReport(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impact analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  }

  if (!activeRepo) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">
          Change Impact Analysis
        </h1>
        <EmptyState
          icon={Activity}
          title="No Repository Selected"
          description="Analyze a repository first to traverse Relate by Neo4j dependencies and identify affected components and tests."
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
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">
          Change Impact Analysis
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Select a file, class, or function and describe a proposed change to traverse direct/indirect Relate by Neo4j dependencies and test coverage.
        </p>
      </div>

      {/* Analysis Form */}
      <form
        onSubmit={handleAnalyze}
        className="rounded-lg border border-[#222836] bg-[#10131a] p-5 space-y-4"
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <div>
            <label htmlFor="component-filter" className="block text-xs font-medium text-slate-300">
              Filter Components (
              {loadingComponents ? "loading..." : `${components.length} available`})
            </label>
            <input
              id="component-filter"
              type="search"
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Search file, class, or function..."
              className="mt-1.5 w-full rounded-md border border-[#242b3b] bg-[#0b0e14] px-3 py-2 font-mono text-xs text-slate-100 placeholder:text-slate-600 focus:border-blue-500"
            />
          </div>

          <div>
            <label htmlFor="component-select" className="block text-xs font-medium text-slate-300">
              Target Component
            </label>
            <select
              id="component-select"
              name="component_id"
              required
              disabled={loadingComponents || filteredComponents.length === 0}
              value={selectedComponentId}
              onChange={(e) => setSelectedComponentId(e.target.value)}
              className="mt-1.5 w-full rounded-md border border-[#242b3b] bg-[#0b0e14] px-3 py-2 font-mono text-xs text-slate-100 focus:border-blue-500"
            >
              {loadingComponents ? (
                <option value="">Loading components from Relate...</option>
              ) : (
                filteredComponents.map((c) => (
                  <option key={c.id} value={c.id}>
                    [{c.node_type}] {c.label} — {c.file_path}
                    {c.start_line ? `:${c.start_line}` : ""}
                  </option>
                ))
              )}
            </select>
          </div>
        </div>

        <div className="grid gap-4 lg:grid-cols-[1fr_140px]">
          <div>
            <label htmlFor="proposed-change" className="block text-xs font-medium text-slate-300">
              Proposed Code Change Description
            </label>
            <textarea
              id="proposed-change"
              name="proposed_change"
              rows={2}
              required
              value={proposedChange}
              onChange={(e) => setProposedChange(e.target.value)}
              placeholder="e.g., Change calculate_tax() to accept a TaxContext object and return a TaxBreakdown instead of Decimal"
              className="mt-1.5 w-full rounded-md border border-[#242b3b] bg-[#0b0e14] px-3 py-2 text-xs text-slate-100 placeholder:text-slate-600 focus:border-blue-500"
            />
          </div>

          <div>
            <label htmlFor="max-depth" className="block text-xs font-medium text-slate-300">
              Traversal Depth
            </label>
            <select
              id="max-depth"
              value={maxDepth}
              onChange={(e) => setMaxDepth(Number(e.target.value))}
              className="mt-1.5 w-full rounded-md border border-[#242b3b] bg-[#0b0e14] px-3 py-2 font-mono text-xs text-slate-100 focus:border-blue-500"
            >
              <option value={2}>2 hops</option>
              <option value={3}>3 hops</option>
              <option value={4}>4 hops</option>
              <option value={5}>5 hops</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[11px] text-slate-500">
            Queries Relate by Neo4j via multi-hop reverse traversal across{" "}
            <code className="font-mono text-slate-400">IMPORTS</code>,{" "}
            <code className="font-mono text-slate-400">CALLS</code>,{" "}
            <code className="font-mono text-slate-400">DEPENDS_ON</code>, and{" "}
            <code className="font-mono text-slate-400">TESTS</code>.
          </p>
          <button
            type="submit"
            disabled={analyzing || !selectedComponentId}
            className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
          >
            {analyzing ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Activity className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>Analyze Impact</span>
          </button>
        </div>

        {error ? (
          <p role="alert" className="text-xs text-rose-400">
            {error}
          </p>
        ) : null}
      </form>

      {/* Impact Report */}
      {report ? (
        <div className="space-y-5">
          {/* Summary Banner */}
          <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-sm font-semibold text-slate-100">
                    Impact Summary: {report.target_component.label}
                  </h2>
                  <StatusBadge variant="neutral" label="DETERMINISTIC GRAPH & HEURISTIC" />
                  <StatusBadge
                    variant={report.risk_level}
                    label={`HEURISTIC RISK: ${report.risk_level.toUpperCase()}`}
                  />
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-300">{report.summary}</p>
                {report.risk_explanation ? (
                  <p className="mt-1.5 rounded border border-amber-500/20 bg-amber-500/5 px-2.5 py-1.5 text-[11px] text-amber-200/90">
                    {report.risk_explanation}
                  </p>
                ) : null}
              </div>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-5">
              <div className="rounded-md border border-[#1d2230] bg-[#0b0e14] p-3">
                <p className="text-[10px] uppercase text-slate-500">Direct Affected</p>
                <p className="mt-1 font-mono text-lg font-semibold text-blue-300">
                  {report.metrics.direct_affected}
                </p>
              </div>
              <div className="rounded-md border border-[#1d2230] bg-[#0b0e14] p-3">
                <p className="text-[10px] uppercase text-slate-500">Indirect Affected</p>
                <p className="mt-1 font-mono text-lg font-semibold text-cyan-300">
                  {report.metrics.indirect_affected}
                </p>
              </div>
              <div className="rounded-md border border-[#1d2230] bg-[#0b0e14] p-3">
                <p className="text-[10px] uppercase text-slate-500">Existing Tests</p>
                <p className="mt-1 font-mono text-lg font-semibold text-emerald-300">
                  {report.metrics.existing_tests}
                </p>
              </div>
              <div className="rounded-md border border-[#1d2230] bg-[#0b0e14] p-3">
                <p className="text-[10px] uppercase text-slate-500">Suggested Tests</p>
                <p className="mt-1 font-mono text-lg font-semibold text-amber-300">
                  {report.metrics.suggested_tests}
                </p>
              </div>
              <div className="rounded-md border border-[#1d2230] bg-[#0b0e14] p-3">
                <p className="text-[10px] uppercase text-slate-500">Coverage Gaps</p>
                <p className="mt-1 font-mono text-lg font-semibold text-rose-300">
                  {report.metrics.untested_components}
                </p>
              </div>
            </div>

            <div className="mt-4 grid gap-2 text-[11px] sm:grid-cols-2">
              <div className="flex items-start gap-2 rounded border border-emerald-500/20 bg-emerald-500/5 p-2.5 text-emerald-200/90">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" aria-hidden="true" />
                <span>{report.confirmed_notice}</span>
              </div>
              <div className="flex items-start gap-2 rounded border border-amber-500/20 bg-amber-500/5 p-2.5 text-amber-200/90">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" aria-hidden="true" />
                <span>{report.estimate_notice}</span>
              </div>
            </div>
          </section>

          {/* AI-Assisted Change Assessment (Separated from Heuristic Risk) */}
          {report.ai_assessment ? (
            <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-slate-100">
                    AI-Assisted Change Assessment
                  </h3>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    {report.ai_assessment.notice}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {report.ai_assessment.mode === "llm_grounded" &&
                  health?.llm_model &&
                  report.ai_assessment.model &&
                  report.ai_assessment.model !== health.llm_model ? (
                    <StatusBadge
                      variant="sample"
                      label={`CONFIGURED: ${health.llm_model} → FALLBACK: ${report.ai_assessment.model}`}
                    />
                  ) : null}
                  <StatusBadge
                    variant={report.ai_assessment.mode === "llm_grounded" ? "confirmed" : "neutral"}
                    label={
                      report.ai_assessment.mode === "llm_grounded"
                        ? `AI ASSESSMENT (${report.ai_assessment.provider.toUpperCase()} · ${report.ai_assessment.model ?? "LLM"})`
                        : "DETERMINISTIC FALLBACK"
                    }
                  />
                </div>
              </div>

              <p className="text-xs leading-relaxed text-slate-200 break-words">
                {renderInlineMarkdown(report.ai_assessment.summary)}
              </p>

              <div className="grid gap-4 lg:grid-cols-3">
                <div className="min-w-0 rounded-md border border-[#1e2432] bg-[#0b0e14] p-3 text-xs">
                  <h4 className="font-semibold text-amber-300">Potential Failure Scenarios</h4>
                  {report.ai_assessment.failure_scenarios.length === 0 ? (
                    <p className="mt-2 text-[11px] text-slate-500">
                      No failure scenarios returned by provider.
                    </p>
                  ) : (
                    <ul className="mt-2 space-y-1.5 text-[11px] text-slate-300 break-words">
                      {report.ai_assessment.failure_scenarios.map((item, idx) => (
                        <li key={idx}>• {renderInlineMarkdown(item)}</li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="min-w-0 rounded-md border border-[#1e2432] bg-[#0b0e14] p-3 text-xs">
                  <h4 className="font-semibold text-emerald-300">Prioritized Test Actions</h4>
                  {report.ai_assessment.prioritized_tests.length === 0 ? (
                    <p className="mt-2 text-[11px] text-slate-500">
                      No existing connected tests found—see Recommended Tests &amp; Coverage Gaps below.
                    </p>
                  ) : (
                    <ul className="mt-2 space-y-1.5 text-[11px] text-slate-300 break-words">
                      {report.ai_assessment.prioritized_tests.map((item, idx) => (
                        <li key={idx}>• {renderInlineMarkdown(item)}</li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="min-w-0 rounded-md border border-[#1e2432] bg-[#0b0e14] p-3 text-xs">
                  <h4 className="font-semibold text-blue-300">Manual Review Areas</h4>
                  {report.ai_assessment.manual_review_areas.length === 0 ? (
                    <p className="mt-2 text-[11px] text-slate-500">
                      No additional manual review items returned.
                    </p>
                  ) : (
                    <ul className="mt-2 space-y-1.5 text-[11px] text-slate-300 break-words">
                      {report.ai_assessment.manual_review_areas.map((item, idx) => (
                        <li key={idx}>• {renderInlineMarkdown(item)}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              {report.ai_assessment.supporting_evidence.length > 0 ? (
                <div className="rounded border border-[#1c2230] bg-[#0b0e14] p-2.5 text-[11px] break-words">
                  <span className="font-semibold text-slate-300">Supporting Source &amp; Path Evidence: </span>
                  <span className="font-mono text-slate-400">
                    {report.ai_assessment.supporting_evidence.join(" | ")}
                  </span>
                </div>
              ) : null}
            </section>
          ) : null}

          {/* Direct & Indirect Affected Components */}
          <div className="grid gap-5 lg:grid-cols-2">
            <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-100">
                  Direct Dependencies ({report.direct_impacts.length})
                </h3>
                <StatusBadge variant="confirmed" label="CONFIRMED GRAPH" />
              </div>
              {report.direct_impacts.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">
                  No direct upstream callers or importers found in Relate by Neo4j.
                </p>
              ) : (
                <ul className="mt-3 space-y-2.5">
                  {report.direct_impacts.map((item) => (
                    <li
                      key={item.id}
                      className="rounded-md border border-[#1e2432] bg-[#0b0e14] p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="min-w-0 break-all font-mono font-medium text-slate-100">{item.name}</span>
                        <span className="shrink-0 font-mono text-[10px] text-blue-300">
                          {item.node_type} · {item.relationship_chain.join(" → ")}
                        </span>
                      </div>
                      <p className="mt-1 break-all font-mono text-[11px] text-slate-500">
                        {item.file_path}
                        {item.start_line ? `:${item.start_line}` : ""}
                      </p>
                      <p className="mt-1.5 text-[11px] text-slate-400">{item.reason}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-100">
                  Indirect Dependencies ({report.indirect_impacts.length})
                </h3>
                <StatusBadge variant="confirmed" label="MULTI-HOP GRAPH" />
              </div>
              {report.indirect_impacts.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">
                  No multi-hop indirect dependents found within {maxDepth} hops.
                </p>
              ) : (
                <ul className="mt-3 space-y-2.5">
                  {report.indirect_impacts.map((item) => (
                    <li
                      key={item.id}
                      className="rounded-md border border-[#1e2432] bg-[#0b0e14] p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="min-w-0 break-all font-mono font-medium text-slate-100">{item.name}</span>
                        <span className="shrink-0 font-mono text-[10px] text-cyan-300">
                          {item.hop_distance} hops · {item.relationship_chain.join(" → ")}
                        </span>
                      </div>
                      <p className="mt-1 break-all font-mono text-[11px] text-slate-500">
                        {item.file_path}
                        {item.start_line ? `:${item.start_line}` : ""}
                      </p>
                      {item.evidence_path.length > 0 ? (
                        <p className="mt-1.5 break-all font-mono text-[10px] text-slate-400">
                          Path: {item.evidence_path.map((n) => n.name).join(" → ")}
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          {/* Tests & Coverage Gaps */}
          <div className="grid gap-5 lg:grid-cols-2">
            <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
              <div className="flex items-center justify-between">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
                  <FlaskConical className="h-4 w-4 text-emerald-400" aria-hidden="true" />
                  Existing Connected Tests ({report.existing_tests.length})
                </h3>
                <StatusBadge variant="confirmed" label="CONFIRMED TESTS" />
              </div>
              {report.existing_tests.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">
                  {activeRepo.test_count === 0
                    ? "This repository was analyzed and has 0 discovered tests in Relate by Neo4j."
                    : `Tests exist in this repository (${activeRepo.test_count} discovered), but none are statically linked to these affected components in Relate by Neo4j.`}
                </p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {report.existing_tests.map((t, idx) => (
                    <li
                      key={`${t.id ?? t.name}-${idx}`}
                      className="rounded-md border border-emerald-500/20 bg-[#0b1210] p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="min-w-0 break-all font-mono font-medium text-emerald-200">{t.name}</span>
                        <span className="shrink-0 font-mono text-[10px] text-emerald-400">
                          {t.framework ?? "test"}
                        </span>
                      </div>
                      <p className="mt-1 break-all font-mono text-[11px] text-slate-400">{t.file_path}</p>
                      <p className="mt-1 text-[11px] text-slate-400">{t.reason}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
              <div className="flex items-center justify-between">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
                  <ShieldAlert className="h-4 w-4 text-amber-400" aria-hidden="true" />
                  Recommended Tests & Coverage Gaps
                </h3>
                <StatusBadge variant="estimate" label="SUGGESTED / ESTIMATE" />
              </div>

              {report.untested_components.length > 0 ? (
                <div className="mt-3 rounded-md border border-rose-500/25 bg-rose-500/5 p-3">
                  <p className="text-[11px] font-semibold text-rose-300">
                    Affected Components Without Identifiable Test Coverage ({report.untested_components.length})
                  </p>
                  <ul className="mt-1.5 space-y-1">
                    {report.untested_components.map((u) => (
                      <li key={u.id} className="break-all font-mono text-[11px] text-rose-200/90">
                        • [{u.node_type}] {u.name} ({u.file_path})
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <ul className="mt-3 space-y-2">
                {report.suggested_tests.map((t, idx) => (
                  <li
                    key={`${t.name}-${idx}`}
                    className="rounded-md border border-amber-500/20 bg-[#14110b] p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="min-w-0 break-all font-mono font-medium text-amber-200">{t.name}</span>
                      <span className="shrink-0 font-mono text-[10px] text-amber-400">
                        {t.framework ?? "suggested"}
                      </span>
                    </div>
                    <p className="mt-1 break-all font-mono text-[11px] text-slate-400">
                      Suggested location: {t.file_path}
                    </p>
                    <p className="mt-1 break-words text-[11px] text-slate-400">{t.reason}</p>
                  </li>
                ))}
              </ul>
            </section>
          </div>

          {/* Evidence Paths */}
          {report.dependency_paths.length > 0 ? (
            <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
                <GitCommitHorizontal className="h-4 w-4 text-blue-400" aria-hidden="true" />
                Relate Dependency Path Evidence
              </h3>
              <ul className="mt-3 space-y-1.5">
                {report.dependency_paths.map((dp, idx) => (
                  <li
                    key={idx}
                    className="rounded border border-[#1c2230] bg-[#0b0e14] px-3 py-2 font-mono text-[11px] text-slate-300"
                  >
                    {dp.nodes.map((node, nIdx) => (
                      <span key={`${node.id}-${nIdx}`}>
                        <span className="text-slate-100">{node.name}</span>
                        {nIdx < dp.relationships.length ? (
                          <span className="mx-1.5 text-blue-400">
                            -[:{dp.relationships[nIdx]}]-&gt;
                          </span>
                        ) : null}
                      </span>
                    ))}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
