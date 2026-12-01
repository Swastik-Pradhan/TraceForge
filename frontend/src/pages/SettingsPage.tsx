import { useEffect, useState, type FormEvent } from "react";
import { Cpu, Database, HardDrive, KeyRound, Lock, ShieldCheck } from "lucide-react";
import { api, clearDemoToken, getDemoToken, setDemoToken } from "../api/client";
import { StatusBadge } from "../components/common/StatusBadge";
import type { SettingsStatusResponse } from "../types/traceforge";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function SettingsPage() {
  const [settings, setSettings] = useState<SettingsStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tokenInput, setTokenInput] = useState("");
  const [hasSavedToken, setHasSavedToken] = useState(() => Boolean(getDemoToken()));

  function handleSaveToken(e: FormEvent) {
    e.preventDefault();
    setDemoToken(tokenInput);
    setHasSavedToken(Boolean(getDemoToken()));
    setTokenInput("");
  }

  function handleClearToken() {
    clearDemoToken();
    setHasSavedToken(false);
    setTokenInput("");
  }

  useEffect(() => {
    api
      .settings()
      .then(setSettings)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load settings."));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">
          Settings &amp; System Diagnostics
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Runtime configuration read from backend environment variables. Secrets are never exposed to the browser.
        </p>
      </div>

      {error ? (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-200">
          {error}
        </div>
      ) : null}

      {settings ? (
        <div className="grid gap-5 md:grid-cols-2">
          {/* Primary: Relate by Neo4j */}
          <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <HardDrive className="h-4 w-4 text-blue-400" aria-hidden="true" />
                Relate by Neo4j
                {settings.graph_backend === "relate" ? (
                  <StatusBadge variant="sample" label="PRIMARY" />
                ) : null}
              </h2>
              <StatusBadge
                variant={settings.relate_connected ? "confirmed" : "critical"}
                label={settings.relate_connected ? "CONNECTED" : "DISCONNECTED"}
              />
            </div>
            <dl className="mt-4 space-y-2 text-xs">
              <div className="flex justify-between gap-2 border-b border-[#1b202c] pb-2">
                <dt className="text-slate-400">Installed Version</dt>
                <dd className="font-mono text-slate-200">
                  {settings.relate_version ? `relate-db v${settings.relate_version}` : "Unavailable"}
                </dd>
              </div>
              <div className="flex justify-between gap-2 border-b border-[#1b202c] pb-2">
                <dt className="text-slate-400">Persistent Store</dt>
                <dd className="truncate font-mono text-slate-200 max-w-[260px]" title={settings.relate_db_path}>
                  {settings.relate_db_path}
                </dd>
              </div>
              <div className="flex justify-between gap-2 border-b border-[#1b202c] pb-2">
                <dt className="text-slate-400">Storage Mode</dt>
                <dd className="font-mono text-slate-200">
                  {settings.relate_persistent
                    ? `Persistent on disk (${formatBytes(settings.relate_size_bytes)})`
                    : "In-memory"}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-400">Stored Graph Nodes</dt>
                <dd className="font-mono text-slate-200">{settings.relate_node_count}</dd>
              </div>
            </dl>
            {settings.relate_error ? (
              <p className="mt-3 rounded border border-rose-500/25 bg-rose-500/10 p-2 font-mono text-[11px] text-rose-300">
                {settings.relate_error}
              </p>
            ) : null}
          </section>

          {/* Optional Secondary Neo4j Server */}
          <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <Database className="h-4 w-4 text-slate-400" aria-hidden="true" />
                Neo4j Server (Optional)
              </h2>
              <StatusBadge
                variant={
                  settings.neo4j_connected
                    ? "confirmed"
                    : settings.neo4j_secondary_enabled || settings.graph_backend === "neo4j"
                      ? "critical"
                      : "neutral"
                }
                label={
                  settings.neo4j_connected
                    ? "CONNECTED"
                    : settings.neo4j_secondary_enabled || settings.graph_backend === "neo4j"
                      ? "DISCONNECTED"
                      : "DISABLED"
                }
              />
            </div>
            <dl className="mt-4 space-y-2 text-xs">
              <div className="flex justify-between border-b border-[#1b202c] pb-2">
                <dt className="text-slate-400">Bolt URI</dt>
                <dd className="font-mono text-slate-200">{settings.neo4j_uri}</dd>
              </div>
              <div className="flex justify-between border-b border-[#1b202c] pb-2">
                <dt className="text-slate-400">Database</dt>
                <dd className="font-mono text-slate-200">{settings.neo4j_database}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-400">Version</dt>
                <dd className="font-mono text-slate-200">
                  {settings.neo4j_version
                    ? `${settings.neo4j_version} (${settings.neo4j_edition})`
                    : settings.neo4j_secondary_enabled
                      ? "Unavailable"
                      : "Secondary backend off"}
                </dd>
              </div>
            </dl>
            {settings.neo4j_error ? (
              <p className="mt-3 rounded border border-rose-500/25 bg-rose-500/10 p-2 font-mono text-[11px] text-rose-300">
                {settings.neo4j_error}
              </p>
            ) : null}
          </section>

          <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <KeyRound className="h-4 w-4 text-blue-400" aria-hidden="true" />
                AI Provider Configuration
              </h2>
              <StatusBadge
                variant={settings.llm_api_key_configured ? "confirmed" : "neutral"}
                label={settings.llm_api_key_configured ? "KEY CONFIGURED" : "FALLBACK MODE"}
              />
            </div>
            <dl className="mt-4 space-y-2 text-xs">
              <div className="flex justify-between border-b border-[#1b202c] pb-2">
                <dt className="text-slate-400">Provider</dt>
                <dd className="font-mono text-slate-200">{settings.llm_provider}</dd>
              </div>
              <div className="flex justify-between border-b border-[#1b202c] pb-2">
                <dt className="text-slate-400">Configured Model</dt>
                <dd className="font-mono text-slate-200">{settings.llm_model}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-400">Mode</dt>
                <dd className="text-slate-300">
                  {settings.llm_api_key_configured
                    ? "Graph-Grounded LLM Synthesis"
                    : "Deterministic Graph Retrieval (No API Key Needed)"}
                </dd>
              </div>
            </dl>
          </section>

          <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Cpu className="h-4 w-4 text-blue-400" aria-hidden="true" />
              AST &amp; Tree-sitter Parsers
            </h2>
            <ul className="mt-3 space-y-1.5 text-xs text-slate-300">
              {settings.supported_languages.map((lang) => (
                <li key={lang} className="font-mono">
                  • {lang}
                </li>
              ))}
            </ul>
          </section>

          <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5 md:col-span-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <ShieldCheck className="h-4 w-4 text-emerald-400" aria-hidden="true" />
              Ingestion Security Guardrails
            </h2>
            <dl className="mt-3 grid gap-3 sm:grid-cols-3 text-xs">
              <div className="rounded border border-[#1b202c] bg-[#0b0e14] p-3">
                <dt className="text-slate-400">Max Repository Size</dt>
                <dd className="mt-1 font-mono text-slate-200">{settings.max_repo_size_mb} MB</dd>
              </div>
              <div className="rounded border border-[#1b202c] bg-[#0b0e14] p-3">
                <dt className="text-slate-400">Max Files Scanned</dt>
                <dd className="mt-1 font-mono text-slate-200">{settings.max_files_per_repo}</dd>
              </div>
              <div className="rounded border border-[#1b202c] bg-[#0b0e14] p-3">
                <dt className="text-slate-400">Clone Policy</dt>
                <dd className="mt-1 text-slate-300">HTTPS GitHub only · shell=False · symlinks off</dd>
              </div>
            </dl>
          </section>

          <section className="rounded-lg border border-[#222836] bg-[#10131a] p-5 md:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <Lock className="h-4 w-4 text-blue-400" aria-hidden="true" />
                Public Demo Access &amp; Rate Limiting
              </h2>
              <div className="flex items-center gap-2">
                <StatusBadge
                  variant={settings.demo_auth_required ? "confirmed" : "neutral"}
                  label={settings.demo_auth_required ? "TOKEN REQUIRED" : "OPEN (LOCAL DEV)"}
                />
                <StatusBadge
                  variant={settings.rate_limit_enabled ? "confirmed" : "neutral"}
                  label={settings.rate_limit_enabled ? "RATE LIMITS ON" : "RATE LIMITS OFF"}
                />
              </div>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              {settings.demo_auth_required
                ? "Public demo mode requires an X-Demo-Token for repository ingestion, deletion, impact analysis, and AI investigation."
                : "DEMO_ACCESS_TOKEN is unset on the backend (local dev mode). Set DEMO_ACCESS_TOKEN in .env before public exposure."}
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2 text-xs">
              <div className="rounded border border-[#1b202c] bg-[#0b0e14] p-3">
                <p className="text-slate-400">Per-IP Sliding Window Limits</p>
                <p className="mt-1 font-mono text-slate-200">
                  Ingest: {settings.rate_limit_ingest_per_min ?? 6}/min · AI/Impact: {settings.rate_limit_ai_per_min ?? 20}/min
                </p>
              </div>
              <form onSubmit={handleSaveToken} className="flex items-center gap-2 rounded border border-[#1b202c] bg-[#0b0e14] p-2.5">
                <input
                  type="password"
                  value={tokenInput}
                  onChange={(e) => setTokenInput(e.target.value)}
                  placeholder={hasSavedToken ? "Session demo token saved" : "Enter X-Demo-Token for this tab"}
                  className="min-w-0 flex-1 rounded border border-[#242b3b] bg-[#10131a] px-2.5 py-1.5 font-mono text-xs text-slate-100 placeholder:text-slate-600 focus:border-blue-500"
                />
                <button
                  type="submit"
                  disabled={!tokenInput.trim()}
                  className="rounded bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  Save
                </button>
                {hasSavedToken ? (
                  <button
                    type="button"
                    onClick={handleClearToken}
                    className="rounded border border-[#262d3e] bg-[#151a25] px-2.5 py-1.5 text-xs text-slate-300 hover:text-white"
                  >
                    Clear
                  </button>
                ) : null}
              </form>
            </div>
          </section>
        </div>
      ) : null}
    </div>
  );
}
