import { useState, type FormEvent } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Code2,
  FileCode2,
  FlaskConical,
  GitBranch,
  Loader2,
  Network,
  Play,
  Sparkles,
} from "lucide-react";
import type {
  AnalysisJobStatus,
  NavSection,
  RepositorySummary,
} from "../types/traceforge";
import { EmptyState } from "../components/common/EmptyState";
import { MetricCard } from "../components/common/MetricCard";
import { StatusBadge } from "../components/common/StatusBadge";

interface DashboardPageProps {
  activeRepo: RepositorySummary | null;
  jobs: AnalysisJobStatus[];
  currentJob: AnalysisJobStatus | null;
  onAnalyzeGithub: (url: string, branch: string) => Promise<void>;
  onLoadSample: () => Promise<void>;
  onNavigate: (section: NavSection) => void;
  neo4jConnected: boolean;
  healthLoaded?: boolean;
  actionError: string | null;
}

export function DashboardPage({
  activeRepo,
  jobs,
  currentJob,
  onAnalyzeGithub,
  onLoadSample,
  onNavigate,
  neo4jConnected,
  healthLoaded = true,
  actionError,
}: DashboardPageProps) {
  const [githubUrl, setGithubUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const isJobRunning =
    currentJob !== null &&
    currentJob.status !== "completed" &&
    currentJob.status !== "failed";

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!githubUrl.trim() || submitting) return;
    setSubmitting(true);
    try {
      await onAnalyzeGithub(githubUrl.trim(), branch.trim());
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">
            Codebase Intelligence Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Ingest a public GitHub repository into Relate by Neo4j, explore its dependency graph, and run impact analysis.
          </p>
        </div>
        {activeRepo ? (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onNavigate("graph")}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#252c3d] bg-[#121620] px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-blue-500/40"
            >
              <Network className="h-3.5 w-3.5 text-blue-400" aria-hidden="true" />
              Open Graph Explorer
            </button>
            <button
              type="button"
              onClick={() => onNavigate("impact")}
              className="inline-flex items-center gap-1.5 rounded-md border border-blue-500/40 bg-blue-600/20 px-3 py-1.5 text-xs font-medium text-blue-200 hover:bg-blue-600/30"
            >
              <Activity className="h-3.5 w-3.5" aria-hidden="true" />
              Run Impact Analysis
            </button>
          </div>
        ) : null}
      </div>

      {healthLoaded && !neo4jConnected ? (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
          <div>
            <p className="font-semibold">Graph Store Unavailable</p>
            <p className="mt-1 text-rose-200/80">
              TRACEFORGE could not verify connectivity to the active graph backend. Check Settings or{" "}
              <code className="rounded bg-black/30 px-1.5 py-0.5 font-mono">
                /api/health
              </code>{" "}
              for details.
            </p>
          </div>
        </div>
      ) : null}

      {/* Repository Ingestion Card */}
      <section
        aria-labelledby="ingest-heading"
        className="rounded-lg border border-[#222836] bg-[#10131a] p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="ingest-heading" className="text-sm font-semibold text-slate-100">
              Analyze Public GitHub Repository
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Supports Python (.py) and JavaScript/TypeScript (.js, .jsx, .ts, .tsx). Shallow-cloned safely without executing repository code.
            </p>
          </div>
          <button
            type="button"
            onClick={onLoadSample}
            disabled={isJobRunning || !neo4jConnected}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#2a3346] bg-[#151a25] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-blue-500/40 hover:text-blue-200 disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5 text-blue-400" aria-hidden="true" />
            Load Sample Demo Repo (pulse_commerce)
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 grid gap-3 sm:grid-cols-[1fr_180px_auto] sm:items-end">
          <div>
            <label htmlFor="github-url-input" className="block text-xs font-medium text-slate-300">
              Public GitHub URL
            </label>
            <input
              id="github-url-input"
              name="github_url"
              type="url"
              required
              value={githubUrl}
              onChange={(e) => setGithubUrl(e.target.value)}
              placeholder="https://github.com/pallets/flask"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              className="mt-1.5 w-full rounded-md border border-[#242b3b] bg-[#0b0e14] px-3 py-2 font-mono text-xs text-slate-100 placeholder:text-slate-600 focus:border-blue-500"
            />
          </div>

          <div>
            <label htmlFor="branch-input" className="block text-xs font-medium text-slate-300">
              Branch (optional)
            </label>
            <input
              id="branch-input"
              name="branch"
              type="text"
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              placeholder="default branch"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              className="mt-1.5 w-full rounded-md border border-[#242b3b] bg-[#0b0e14] px-3 py-2 font-mono text-xs text-slate-100 placeholder:text-slate-600 focus:border-blue-500"
            />
          </div>

          <button
            type="submit"
            disabled={submitting || isJobRunning || !neo4jConnected}
            className="inline-flex h-[34px] items-center justify-center gap-1.5 rounded-md bg-blue-600 px-4 text-xs font-semibold text-white transition-colors hover:bg-blue-500 disabled:opacity-50"
          >
            {submitting || isJobRunning ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>Analyze Repository</span>
          </button>
        </form>

        {actionError ? (
          <p role="alert" className="mt-3 text-xs text-rose-400">
            {actionError}
          </p>
        ) : null}

        {currentJob ? (
          <div
            role="status"
            aria-live="polite"
            className="mt-4 rounded-md border border-[#222938] bg-[#0c0f16] p-3"
          >
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="flex items-center gap-2 font-medium text-slate-200">
                {currentJob.status === "completed" ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" aria-hidden="true" />
                ) : currentJob.status === "failed" ? (
                  <AlertTriangle className="h-4 w-4 text-rose-400" aria-hidden="true" />
                ) : (
                  <Loader2 className="h-4 w-4 animate-spin text-blue-400" aria-hidden="true" />
                )}
                <span>{currentJob.stage_label}</span>
              </span>
              <span className="font-mono text-[11px] text-slate-400">{currentJob.progress}%</span>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[#1a202c]">
              <div
                className={`h-full transition-all duration-300 ${
                  currentJob.status === "failed"
                    ? "bg-rose-500"
                    : currentJob.status === "completed"
                      ? "bg-emerald-500"
                      : "bg-blue-500"
                }`}
                style={{ width: `${currentJob.progress}%` }}
              />
            </div>
            <p className="mt-2 text-xs text-slate-400">
              {currentJob.error ? currentJob.error : currentJob.message}
            </p>
          </div>
        ) : null}
      </section>

      {/* Active Repository Metrics */}
      {activeRepo ? (
        <>
          <section aria-label="Repository metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              label="Files Analyzed"
              value={activeRepo.file_count}
              sublabel={`${activeRepo.unsupported_files} unsupported skipped · ${activeRepo.parse_errors} parse warnings`}
              icon={FileCode2}
              accent="blue"
            />
            <MetricCard
              label="Functions & Classes"
              value={activeRepo.symbol_count}
              sublabel={`${activeRepo.class_count} classes · ${activeRepo.function_count} functions`}
              icon={Code2}
              accent="slate"
            />
            <MetricCard
              label="Dependencies Identified"
              value={activeRepo.dependency_count}
              sublabel={`${activeRepo.edge_count} total graph edges`}
              icon={GitBranch}
              accent="amber"
            />
            <MetricCard
              label="Tests Discovered"
              value={activeRepo.test_count}
              sublabel={
                activeRepo.test_count > 0
                  ? "Linked via Relate TESTS & IMPORTS"
                  : "Analyzed · 0 matching test files found"
              }
              icon={FlaskConical}
              accent={activeRepo.test_count > 0 ? "emerald" : "amber"}
            />
          </section>

          <div className="grid gap-5 lg:grid-cols-2">
            {/* Language & Overview */}
            <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-100">
                  Repository Overview
                </h2>
                {activeRepo.is_sample ? (
                  <StatusBadge variant="sample" label="SAMPLE REPOSITORY" />
                ) : (
                  <StatusBadge variant="confirmed" label="GITHUB REPO" />
                )}
              </div>

              <dl className="mt-4 space-y-2 text-xs">
                <div className="flex justify-between gap-2 border-b border-[#1b202c] pb-2">
                  <dt className="text-slate-400">Repository</dt>
                  <dd className="font-mono text-slate-200">
                    {activeRepo.owner}/{activeRepo.name}
                  </dd>
                </div>
                <div className="flex justify-between gap-2 border-b border-[#1b202c] pb-2">
                  <dt className="text-slate-400">Source URL</dt>
                  <dd className="truncate font-mono text-slate-300 max-w-[260px]">
                    {activeRepo.url}
                  </dd>
                </div>
                <div className="flex justify-between gap-2 border-b border-[#1b202c] pb-2">
                  <dt className="text-slate-400">Branch</dt>
                  <dd className="font-mono text-slate-200">{activeRepo.branch}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-400">Languages Parsed</dt>
                  <dd className="flex flex-wrap justify-end gap-1.5">
                    {Object.entries(activeRepo.languages).map(([lang, count]) => (
                      <span
                        key={lang}
                        className="rounded border border-[#242b3b] bg-[#151a24] px-2 py-0.5 font-mono text-[11px] text-slate-200"
                      >
                        {lang}: {count}
                      </span>
                    ))}
                  </dd>
                </div>
              </dl>

              {activeRepo.warnings.length > 0 ? (
                <details className="mt-4 rounded border border-[#252b38] bg-[#0c0f15] p-2.5 text-xs">
                  <summary className="cursor-pointer font-medium text-amber-300">
                    Analysis Warnings ({activeRepo.warnings.length})
                  </summary>
                  <ul className="mt-2 space-y-1 font-mono text-[11px] text-slate-400">
                    {activeRepo.warnings.slice(0, 8).map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </section>

            {/* Recent Analysis Activity */}
            <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-100">
                  Recent Analysis Activity
                </h2>
                <button
                  type="button"
                  onClick={() => onNavigate("repositories")}
                  className="inline-flex items-center gap-1 text-xs text-blue-400 hover:text-blue-300"
                >
                  All repos <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </button>
              </div>
              {jobs.length === 0 ? (
                <p className="mt-4 text-xs text-slate-500">
                  Analysis jobs executed in this session appear here. Loaded from Relate by Neo4j:{" "}
                  <span className="font-mono text-slate-300">{activeRepo.name}</span>.
                </p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {jobs.slice(0, 5).map((job) => (
                    <li
                      key={job.job_id}
                      className="flex items-center justify-between gap-3 rounded-md border border-[#1d2230] bg-[#0c0f16] px-3 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-mono text-slate-200">
                          {job.repository ? `${job.repository.owner}/${job.repository.name}` : job.repo_id}
                        </p>
                        <p className="truncate text-[11px] text-slate-500">{job.message}</p>
                      </div>
                      <StatusBadge
                        variant={
                          job.status === "completed"
                            ? "confirmed"
                            : job.status === "failed"
                              ? "critical"
                              : "medium"
                        }
                        label={job.status.toUpperCase()}
                      />
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      ) : (
        <EmptyState
          icon={Network}
          title="No Repository Analyzed Yet"
          description="Enter any public GitHub repository URL above, or load the bundled pulse_commerce sample repository to populate the Relate by Neo4j knowledge graph and explore change impact."
          action={
            <button
              type="button"
              onClick={onLoadSample}
              disabled={!neo4jConnected || isJobRunning}
              className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Analyze Sample Repository
            </button>
          }
        />
      )}
    </div>
  );
}
