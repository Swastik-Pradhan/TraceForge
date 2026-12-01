import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, getDemoToken, setDemoToken } from "./api/client";
import { Sidebar } from "./components/layout/Sidebar";
import { TopBar } from "./components/layout/TopBar";
import { AiInvestigationPage } from "./pages/AiInvestigationPage";
import { DashboardPage } from "./pages/DashboardPage";
import { GraphExplorerPage } from "./pages/GraphExplorerPage";
import { ImpactAnalysisPage } from "./pages/ImpactAnalysisPage";
import { RepositoriesPage } from "./pages/RepositoriesPage";
import { SettingsPage } from "./pages/SettingsPage";
import type {
  AnalysisJobStatus,
  HealthResponse,
  NavSection,
  RepositorySummary,
} from "./types/traceforge";

export function App() {
  const [activeSection, setActiveSection] = useState<NavSection>("dashboard");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthLoaded, setHealthLoaded] = useState(false);
  const [repositories, setRepositories] = useState<RepositorySummary[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState<string | null>(null);
  const [jobs, setJobs] = useState<AnalysisJobStatus[]>([]);
  const [currentJob, setCurrentJob] = useState<AnalysisJobStatus | null>(null);
  const [preselectedImpactId, setPreselectedImpactId] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [demoTokenInput, setDemoTokenInput] = useState("");
  const [hasDemoToken, setHasDemoToken] = useState(() => Boolean(getDemoToken()));

  function handleSaveDemoToken(e: FormEvent) {
    e.preventDefault();
    setDemoToken(demoTokenInput);
    setHasDemoToken(Boolean(getDemoToken()));
    setDemoTokenInput("");
    setActionError(null);
  }

  const refreshState = useCallback(async () => {
    setRefreshing(true);
    try {
      const [h, recentJobs] = await Promise.all([api.health(), api.listJobs()]);
      setHealth(h);
      setJobs(recentJobs);

      const primaryConnected =
        h.graph_backend === "relate" ? h.relate?.connected : h.neo4j?.connected;
      if (primaryConnected) {
        const repos = await api.listRepositories();
        setRepositories(repos);
        setSelectedRepoId((prev) => {
          if (prev && repos.some((r) => r.id === prev)) return prev;
          return repos[0]?.id ?? null;
        });
      }
    } catch {
      // Backend unreachable or degraded
    } finally {
      setHealthLoaded(true);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    refreshState();
  }, [refreshState]);

  // Poll active background analysis job
  useEffect(() => {
    if (!currentJob) return;
    if (currentJob.status === "completed" || currentJob.status === "failed") return;

    const timer = window.setInterval(async () => {
      try {
        const updated = await api.getJob(currentJob.job_id);
        setCurrentJob(updated);
        if (updated.status === "completed") {
          await refreshState();
          if (updated.repository) {
            setSelectedRepoId(updated.repository.id);
          }
        } else if (updated.status === "failed") {
          await refreshState();
        }
      } catch {
        // retry on next tick
      }
    }, 900);

    return () => window.clearInterval(timer);
  }, [currentJob, refreshState]);

  async function handleAnalyzeGithub(url: string, branch: string) {
    setActionError(null);
    try {
      const job = await api.analyzeRepository(url, branch);
      setCurrentJob(job);
      setJobs((prev) => [job, ...prev]);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to start repository analysis.");
    }
  }

  async function handleLoadSample() {
    setActionError(null);
    try {
      const job = await api.loadSampleRepository();
      setCurrentJob(job);
      setJobs((prev) => [job, ...prev]);
      setActiveSection("dashboard");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to load sample repository.");
    }
  }

  async function handleDeleteRepo(repoId: string) {
    const res = await api.deleteRepository(repoId);
    if (res.warnings?.length) {
      setActionError(`Repository removed from graph with cleanup warnings: ${res.warnings.join("; ")}`);
    }
    await refreshState();
  }

  const activeRepo = repositories.find((r) => r.id === selectedRepoId) ?? null;
  const graphConnected = Boolean(
    health
      ? health.graph_backend === "relate"
        ? health.relate?.connected
        : health.neo4j?.connected
      : false
  );

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-[#090b0f] text-slate-100">
      <Sidebar
        activeSection={activeSection}
        onSelect={setActiveSection}
        health={health}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex flex-1 min-w-0 flex-col overflow-hidden">
        <TopBar
          repositories={repositories}
          selectedRepoId={selectedRepoId}
          onSelectRepo={(id) => {
            setSelectedRepoId(id);
            setPreselectedImpactId(null);
          }}
          onRefresh={refreshState}
          refreshing={refreshing}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
        />

        {health?.demo_auth_required && !hasDemoToken ? (
          <form
            onSubmit={handleSaveDemoToken}
            className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-500/25 bg-amber-500/10 px-4 py-2 text-xs text-amber-200 sm:px-6"
          >
            <span>
              Public demo protection is active. Enter the demo access passcode to run ingestion, deletion, or AI queries:
            </span>
            <div className="flex items-center gap-2">
              <input
                type="password"
                value={demoTokenInput}
                onChange={(e) => setDemoTokenInput(e.target.value)}
                placeholder="Demo passcode"
                className="rounded border border-amber-500/35 bg-[#0b0e14] px-2.5 py-1 font-mono text-xs text-slate-100 placeholder:text-slate-500 focus:border-blue-500"
              />
              <button
                type="submit"
                disabled={!demoTokenInput.trim()}
                className="rounded bg-blue-600 px-3 py-1 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
              >
                Unlock
              </button>
            </div>
          </form>
        ) : null}

        <main className="scroll-region flex-1 p-4 sm:p-6">
          <div className="mx-auto max-w-7xl">
            {activeSection === "dashboard" ? (
              <DashboardPage
                activeRepo={activeRepo}
                jobs={jobs}
                currentJob={currentJob}
                onAnalyzeGithub={handleAnalyzeGithub}
                onLoadSample={handleLoadSample}
                onNavigate={setActiveSection}
                neo4jConnected={graphConnected}
                healthLoaded={healthLoaded}
                actionError={actionError}
              />
            ) : null}

            {activeSection === "repositories" ? (
              <RepositoriesPage
                repositories={repositories}
                selectedRepoId={selectedRepoId}
                onSelectRepo={setSelectedRepoId}
                onDeleteRepo={handleDeleteRepo}
                onLoadSample={handleLoadSample}
                onNavigate={setActiveSection}
                neo4jConnected={graphConnected}
              />
            ) : null}

            {activeSection === "graph" ? (
              <GraphExplorerPage
                activeRepo={activeRepo}
                onNavigate={setActiveSection}
                onSelectForImpact={(componentId) => setPreselectedImpactId(componentId)}
              />
            ) : null}

            {activeSection === "impact" ? (
              <ImpactAnalysisPage
                activeRepo={activeRepo}
                preselectedComponentId={preselectedImpactId}
                health={health}
                onNavigate={setActiveSection}
              />
            ) : null}

            {activeSection === "investigate" ? (
              <AiInvestigationPage
                activeRepo={activeRepo}
                health={health}
                onNavigate={setActiveSection}
              />
            ) : null}

            {activeSection === "settings" ? <SettingsPage /> : null}
          </div>
        </main>
      </div>
    </div>
  );
}

export default App;
