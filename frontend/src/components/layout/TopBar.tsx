import { RefreshCw } from "lucide-react";
import type { RepositorySummary } from "../../types/traceforge";
import { StatusBadge } from "../common/StatusBadge";
import { MobileMenuButton } from "./Sidebar";

interface TopBarProps {
  repositories: RepositorySummary[];
  selectedRepoId: string | null;
  onSelectRepo: (repoId: string) => void;
  onRefresh: () => void;
  refreshing: boolean;
  onOpenMobileMenu: () => void;
}

export function TopBar({
  repositories,
  selectedRepoId,
  onSelectRepo,
  onRefresh,
  refreshing,
  onOpenMobileMenu,
}: TopBarProps) {
  const activeRepo = repositories.find((r) => r.id === selectedRepoId) ?? null;

  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1f2430] bg-[#0b0d13] px-4 py-3 sm:px-6">
      <div className="flex items-center gap-3 min-w-0">
        <MobileMenuButton onOpen={onOpenMobileMenu} />
        <div className="flex items-center gap-2.5 min-w-0">
          <label
            htmlFor="active-repo-select"
            className="hidden text-xs font-medium text-slate-400 sm:inline"
          >
            Active Repository
          </label>
          <select
            id="active-repo-select"
            value={selectedRepoId ?? ""}
            onChange={(e) => onSelectRepo(e.target.value)}
            disabled={repositories.length === 0}
            className="max-w-[260px] rounded-md border border-[#232938] bg-[#121620] px-2.5 py-1.5 font-mono text-xs text-slate-200 disabled:opacity-50"
          >
            {repositories.length === 0 ? (
              <option value="">No repository analyzed</option>
            ) : (
              repositories.map((repo) => (
                <option key={repo.id} value={repo.id}>
                  {repo.owner}/{repo.name} {repo.is_sample ? "(Sample)" : ""}
                </option>
              ))
            )}
          </select>
          {activeRepo?.is_sample ? <StatusBadge variant="sample" label="SAMPLE DATA" /> : null}
          {activeRepo && !activeRepo.is_sample ? (
            <StatusBadge variant="neutral" label={activeRepo.branch} />
          ) : null}
        </div>
      </div>

      <div className="flex items-center gap-2">
        {activeRepo ? (
          <span className="hidden font-mono text-[11px] text-slate-500 md:inline">
            {activeRepo.file_count} files · {activeRepo.symbol_count} symbols ·{" "}
            {activeRepo.edge_count} edges
          </span>
        ) : null}
        <button
          type="button"
          onClick={onRefresh}
          disabled={refreshing}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#232938] bg-[#121620] px-2.5 py-1.5 text-xs font-medium text-slate-300 transition-colors hover:border-[#30384c] hover:bg-[#171c28] disabled:opacity-60"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${refreshing ? "animate-spin text-blue-400" : ""}`}
            aria-hidden="true"
          />
          <span>Sync</span>
        </button>
      </div>
    </header>
  );
}
