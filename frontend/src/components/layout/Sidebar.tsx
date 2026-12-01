import {
  Activity,
  Bot,
  Database,
  FolderGit2,
  GitFork,
  LayoutDashboard,
  Menu,
  Network,
  Settings,
  X,
} from "lucide-react";
import type { HealthResponse, NavSection } from "../../types/traceforge";

interface SidebarProps {
  activeSection: NavSection;
  onSelect: (section: NavSection) => void;
  health: HealthResponse | null;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS: { id: NavSection; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "repositories", label: "Repositories", icon: FolderGit2 },
  { id: "graph", label: "Dependency Graph", icon: Network },
  { id: "impact", label: "Impact Analysis", icon: Activity },
  { id: "investigate", label: "AI Investigation", icon: Bot },
  { id: "settings", label: "Settings", icon: Settings },
];

export function Sidebar({
  activeSection,
  onSelect,
  health,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const isRelatePrimary = health?.graph_backend !== "neo4j";
  const relateUp = Boolean(health?.relate?.connected);
  const neo4jUp = Boolean(health?.neo4j?.connected);
  const primaryUp = isRelatePrimary ? relateUp : neo4jUp;
  const showSecondaryNeo4j =
    Boolean(health?.neo4j_secondary_enabled) || health?.graph_backend === "neo4j";

  const navContent = (
    <div className="flex h-full flex-col justify-between bg-[#0c0e14] border-r border-[#1f2430] w-60">
      <div>
        <div className="flex items-center justify-between border-b border-[#1f2430] px-4 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md border border-blue-500/30 bg-blue-500/10 text-blue-400">
              <GitFork className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <span className="block text-sm font-semibold tracking-wide text-slate-100">
                TRACEFORGE
              </span>
              <span className="block font-mono text-[10px] uppercase tracking-widest text-slate-500">
                Graph Intelligence
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded p-1 text-slate-400 hover:bg-[#171b24] hover:text-slate-200 lg:hidden"
            aria-label="Close navigation menu"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <nav aria-label="Primary navigation" className="p-2.5">
          <ul className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activeSection === item.id;
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => {
                      onSelect(item.id);
                      onCloseMobile();
                    }}
                    aria-current={isActive ? "page" : undefined}
                    className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm font-medium transition-colors ${
                      isActive
                        ? "border border-blue-500/25 bg-blue-500/10 text-blue-300"
                        : "border border-transparent text-slate-400 hover:bg-[#141822] hover:text-slate-200"
                    }`}
                  >
                    <Icon
                      className={`h-4 w-4 shrink-0 ${isActive ? "text-blue-400" : "text-slate-500"}`}
                      aria-hidden="true"
                    />
                    <span>{item.label}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>
      </div>

      <div className="border-t border-[#1f2430] p-3">
        <div className="rounded-md border border-[#1f2430] bg-[#10131b] p-2.5 text-xs space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 font-medium text-slate-300">
              <Database className="h-3.5 w-3.5 text-blue-400" aria-hidden="true" />
              Relate by Neo4j
            </span>
            <span className="flex items-center gap-1.5 font-mono text-[11px]">
              <span
                className={`h-2 w-2 rounded-full ${
                  relateUp ? "bg-emerald-400" : "bg-rose-400"
                }`}
                aria-hidden="true"
              />
              <span className={relateUp ? "text-emerald-300" : "text-rose-300"}>
                {relateUp ? "Connected" : "Disconnected"}
              </span>
            </span>
          </div>
          <p className="font-mono text-[10px] text-slate-400">
            {health?.relate?.version ? `v${health.relate.version} · ` : ""}
            {health?.relate?.persistent
              ? health.relate.exists_on_disk
                ? `Persistent (${health.relate.node_count} nodes)`
                : "Persistent (.rl store)"
              : "Unavailable"}
          </p>
          {showSecondaryNeo4j ? (
            <div className="flex items-center justify-between border-t border-[#1c212e] pt-1.5 font-mono text-[10px]">
              <span className="text-slate-500">Neo4j Server</span>
              <span className={neo4jUp ? "text-emerald-300" : "text-slate-400"}>
                {neo4jUp
                  ? `Connected${health?.neo4j?.version ? ` (v${health.neo4j.version})` : ""}`
                  : primaryUp
                    ? "Offline"
                    : "Disconnected"}
              </span>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block shrink-0">{navContent}</aside>
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full">{navContent}</aside>
        </div>
      ) : null}
    </>
  );
}

export function MobileMenuButton({ onOpen }: { onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className="rounded-md border border-[#222836] bg-[#11151e] p-2 text-slate-300 hover:bg-[#181d28] lg:hidden"
      aria-label="Open navigation menu"
    >
      <Menu className="h-4 w-4" aria-hidden="true" />
    </button>
  );
}
