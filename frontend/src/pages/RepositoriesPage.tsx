import { useState } from "react";
import { FolderGit2, Network, Sparkles, Trash2 } from "lucide-react";
import type { NavSection, RepositorySummary } from "../types/traceforge";
import { EmptyState } from "../components/common/EmptyState";
import { StatusBadge } from "../components/common/StatusBadge";

interface RepositoriesPageProps {
  repositories: RepositorySummary[];
  selectedRepoId: string | null;
  onSelectRepo: (repoId: string) => void;
  onDeleteRepo: (repoId: string) => Promise<void>;
  onLoadSample: () => Promise<void>;
  onNavigate: (section: NavSection) => void;
  neo4jConnected: boolean;
}

export function RepositoriesPage({
  repositories,
  selectedRepoId,
  onSelectRepo,
  onDeleteRepo,
  onLoadSample,
  onNavigate,
  neo4jConnected,
}: RepositoriesPageProps) {
  const [deletingId, setDeletingId] = useState<string | null>(null);

  async function handleDelete(repoId: string) {
    setDeletingId(repoId);
    try {
      await onDeleteRepo(repoId);
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">
            Analyzed Repositories
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Repositories persisted in Relate by Neo4j. Switch active workspace, inspect graphs, or delete nodes.
          </p>
        </div>
        <button
          type="button"
          onClick={onLoadSample}
          disabled={!neo4jConnected}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#2a3346] bg-[#141923] px-3 py-2 text-xs font-medium text-slate-200 hover:border-blue-500/40 disabled:opacity-50"
        >
          <Sparkles className="h-3.5 w-3.5 text-blue-400" aria-hidden="true" />
          Load Sample Repo
        </button>
      </div>

      {repositories.length === 0 ? (
        <EmptyState
          icon={FolderGit2}
          title="No Repositories Stored in Relate by Neo4j"
          description="Analyze a public GitHub URL from the Dashboard or load the bundled pulse_commerce sample repository."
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
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {repositories.map((repo) => {
            const isSelected = repo.id === selectedRepoId;
            return (
              <article
                key={repo.id}
                className={`rounded-lg border p-5 transition-colors ${
                  isSelected
                    ? "border-blue-500/45 bg-[#111622]"
                    : "border-[#222836] bg-[#10131a] hover:border-[#2e364a]"
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="truncate font-mono text-sm font-semibold text-slate-100">
                        {repo.owner}/{repo.name}
                      </h2>
                      {repo.is_sample ? (
                        <StatusBadge variant="sample" label="SAMPLE DATA" />
                      ) : (
                        <StatusBadge variant="neutral" label={repo.branch} />
                      )}
                      {isSelected ? <StatusBadge variant="confirmed" label="ACTIVE" /> : null}
                    </div>
                    <p className="mt-1 truncate font-mono text-[11px] text-slate-500">
                      {repo.url}
                    </p>
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-4 gap-2 rounded-md border border-[#1d2230] bg-[#0b0e14] p-2.5 text-center">
                  <div>
                    <p className="font-mono text-sm font-semibold text-slate-100">{repo.file_count}</p>
                    <p className="text-[10px] text-slate-500">Files</p>
                  </div>
                  <div>
                    <p className="font-mono text-sm font-semibold text-slate-100">{repo.symbol_count}</p>
                    <p className="text-[10px] text-slate-500">Symbols</p>
                  </div>
                  <div>
                    <p className="font-mono text-sm font-semibold text-slate-100">{repo.dependency_count}</p>
                    <p className="text-[10px] text-slate-500">Deps</p>
                  </div>
                  <div>
                    <p className="font-mono text-sm font-semibold text-slate-100">{repo.test_count}</p>
                    <p
                      className="text-[10px] text-slate-500"
                      title={
                        repo.test_count > 0
                          ? "Discovered test files/cases in Relate"
                          : "Analyzed; 0 matching test files discovered"
                      }
                    >
                      {repo.test_count > 0 ? "Tests" : "Tests (0 found)"}
                    </p>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        onSelectRepo(repo.id);
                        onNavigate("graph");
                      }}
                      className="inline-flex items-center gap-1.5 rounded border border-blue-500/35 bg-blue-500/15 px-2.5 py-1.5 text-xs font-medium text-blue-200 hover:bg-blue-500/25"
                    >
                      <Network className="h-3.5 w-3.5" aria-hidden="true" />
                      Explore Graph
                    </button>
                    {!isSelected ? (
                      <button
                        type="button"
                        onClick={() => onSelectRepo(repo.id)}
                        className="rounded border border-[#262d3e] bg-[#151a25] px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:border-[#364057]"
                      >
                        Set Active
                      </button>
                    ) : null}
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDelete(repo.id)}
                    disabled={deletingId === repo.id}
                    className="inline-flex items-center gap-1 rounded border border-rose-500/25 bg-rose-500/10 px-2.5 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20 disabled:opacity-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    {deletingId === repo.id ? "Removing..." : "Delete"}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
