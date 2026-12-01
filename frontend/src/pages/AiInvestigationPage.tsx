import { useMemo, useState, type FormEvent, type ReactNode } from "react";
import { AlertTriangle, Bot, FileCode2, GitCommitHorizontal, Loader2, Send, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { EmptyState } from "../components/common/EmptyState";
import { StatusBadge } from "../components/common/StatusBadge";
import type {
  ConversationTurnInput,
  HealthResponse,
  InvestigateResponse,
  NavSection,
  RepositorySummary,
} from "../types/traceforge";

interface AiInvestigationPageProps {
  activeRepo: RepositorySummary | null;
  health: HealthResponse | null;
  onNavigate: (section: NavSection) => void;
}

interface ChatTurn {
  id: string;
  question: string;
  response: InvestigateResponse;
}

function normalizeLatexArrows(text: string): string {
  return text
    .replace(/\$\\(?:rightarrow|to)\$/g, "→")
    .replace(/\$\\leftarrow\$/g, "←")
    .replace(/\$\\leftrightarrow\$/g, "↔")
    .replace(/\\(?:rightarrow|to)\b/g, "→")
    .replace(/\\leftarrow\b/g, "←")
    .replace(/\\leftrightarrow\b/g, "↔");
}

function renderInlineMarkdown(text: string): ReactNode[] {
  const normalized = normalizeLatexArrows(text);
  const tokens = normalized.split(/(`[^`]+`|\*\*[^*]+\*\*|(?<!\w)\*[^*\n]+\*(?!\w)|(?<!\w)_[^_\n]+_(?!\w))/g);
  return tokens.filter(Boolean).map((tok, idx) => {
    if (tok.startsWith("`") && tok.endsWith("`") && tok.length >= 2) {
      return (
        <code
          key={idx}
          className="rounded bg-[#0b0e14] px-1.5 py-0.5 font-mono text-[11px] text-blue-300"
        >
          {tok.slice(1, -1)}
        </code>
      );
    }
    if (tok.startsWith("**") && tok.endsWith("**") && tok.length >= 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-100">
          {renderInlineMarkdown(tok.slice(2, -2))}
        </strong>
      );
    }
    if (
      ((tok.startsWith("_") && tok.endsWith("_")) || (tok.startsWith("*") && tok.endsWith("*"))) &&
      tok.length >= 2
    ) {
      return (
        <em key={idx} className="text-slate-300">
          {renderInlineMarkdown(tok.slice(1, -1))}
        </em>
      );
    }
    return <span key={idx}>{tok}</span>;
  });
}

function FormattedAnswer({ content }: { content: string }) {
  const lines = content.split("\n");
  return (
    <div className="space-y-1.5 text-xs leading-relaxed text-slate-200">
      {lines.map((line, i) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={i} className="h-1" />;
        if (trimmed.startsWith("### ")) {
          return (
            <h3 key={i} className="pt-1.5 text-xs font-semibold text-slate-100">
              {renderInlineMarkdown(trimmed.slice(4))}
            </h3>
          );
        }
        if (trimmed.startsWith("## ")) {
          return (
            <h2 key={i} className="pt-2 text-sm font-semibold text-slate-100">
              {renderInlineMarkdown(trimmed.slice(3))}
            </h2>
          );
        }
        if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
          return (
            <div key={i} className="flex items-start gap-2 pl-1">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-blue-400" aria-hidden="true" />
              <p className="min-w-0 break-words">{renderInlineMarkdown(trimmed.slice(2))}</p>
            </div>
          );
        }
        return <p key={i}>{renderInlineMarkdown(trimmed)}</p>;
      })}
    </div>
  );
}

export function AiInvestigationPage({
  activeRepo,
  health,
  onNavigate,
}: AiInvestigationPageProps) {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [turnsByRepo, setTurnsByRepo] = useState<Record<string, ChatTurn[]>>({});

  const turns = activeRepo ? turnsByRepo[activeRepo.id] ?? [] : [];

  const suggestedPrompts = useMemo(() => {
    if (!activeRepo) return [];
    if (activeRepo.is_sample) {
      return [
        "How is CheckoutService connected to calculate_tax?",
        "What tests cover pricing and tax calculation?",
        "Are there important components without identifiable tests?",
      ];
    }
    if (activeRepo.name.toLowerCase() === "itsdangerous") {
      return [
        "How is Serializer connected to Signer and want_bytes?",
        "What tests cover TimestampSigner?",
        "Explain the architecture of this repository.",
      ];
    }
    return [
      `Explain the architecture of ${activeRepo.name}.`,
      `Which tests exist in ${activeRepo.name}?`,
      `Are there components without identifiable tests in ${activeRepo.name}?`,
    ];
  }, [activeRepo]);

  async function askQuestion(qText: string) {
    if (!activeRepo || !qText.trim() || loading) return;
    const trimmed = qText.trim();
    const repoId = activeRepo.id;
    const priorTurns = turnsByRepo[repoId] ?? [];
    // If immediately repeating an identical question, omit that matching turn from
    // history so the backend can serve its deterministic cache instead of re-calling the LLM.
    const effectiveHistoryTurns =
      priorTurns.length > 0 && priorTurns[priorTurns.length - 1].question === trimmed
        ? priorTurns.slice(0, -1)
        : priorTurns;
    const history: ConversationTurnInput[] = effectiveHistoryTurns.slice(-3).flatMap((t) => [
      { role: "user" as const, content: t.question },
      { role: "assistant" as const, content: t.response.answer.slice(0, 1200) },
    ]);

    setLoading(true);
    setError(null);
    try {
      const res = await api.investigate(repoId, trimmed, null, history);
      setTurnsByRepo((prev) => ({
        ...prev,
        [repoId]: [
          ...(prev[repoId] ?? []),
          { id: `${Date.now()}`, question: trimmed, response: res },
        ],
      }));
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Investigation request failed.");
    } finally {
      setLoading(false);
    }
  }

  function handleClearHistory() {
    if (!activeRepo) return;
    setTurnsByRepo((prev) => {
      const next = { ...prev };
      delete next[activeRepo.id];
      return next;
    });
    setError(null);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    askQuestion(question);
  }

  const providerLabel = health?.llm_configured
    ? `Configured: ${health.llm_provider} · ${health.llm_model ?? "configured"}`
    : "Deterministic Relate Retrieval (No API Key)";

  if (!activeRepo) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">
          AI Investigation
        </h1>
        <EmptyState
          icon={Bot}
          title="No Repository Loaded"
          description="Analyze a repository first so TRACEFORGE can ground answers in verified Relate graph nodes, relationships, and source excerpts."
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
    <div className="flex h-[calc(100vh-8.5rem)] min-h-[520px] flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-slate-100">
              AI Investigation
            </h1>
            <StatusBadge
              variant={health?.llm_configured ? "confirmed" : "neutral"}
              label={providerLabel}
            />
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Ask questions about <span className="font-mono text-slate-200">{activeRepo.name}</span>. Responses cite retrieved Relate by Neo4j graph relationships and source locations.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {suggestedPrompts.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => askQuestion(prompt)}
              disabled={loading}
              className="rounded border border-[#242b3b] bg-[#11151f] px-2.5 py-1 text-[11px] text-slate-300 hover:border-blue-500/40 hover:text-blue-200 disabled:opacity-50"
            >
              {prompt}
            </button>
          ))}
          {turns.length > 0 ? (
            <button
              type="button"
              onClick={handleClearHistory}
              className="inline-flex items-center gap-1 rounded border border-[#2a3142] bg-[#141822] px-2.5 py-1 text-[11px] text-slate-400 hover:text-slate-200"
            >
              <Trash2 className="h-3 w-3" aria-hidden="true" />
              Clear
            </button>
          ) : null}
        </div>
      </div>

      <div className="scroll-region flex-1 space-y-4 rounded-lg border border-[#222836] bg-[#0d1017] p-4">
        {turns.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <Bot className="h-7 w-7 text-blue-400" aria-hidden="true" />
            <p className="mt-3 text-sm font-medium text-slate-200">
              Graph-Grounded Repository Q&amp;A
            </p>
            <p className="mt-1 max-w-md text-xs text-slate-400">
              Ask about architecture, component connections, callers, or test coverage. Conversation history is scoped to{" "}
              <span className="font-mono text-slate-300">{activeRepo.name}</span>.
            </p>
          </div>
        ) : (
          turns.map((turn) => (
            <article
              key={turn.id}
              className="space-y-3 rounded-lg border border-[#202634] bg-[#11151e] p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#1c2230] pb-2.5">
                <p className="text-sm font-medium text-blue-200">{turn.question}</p>
                <div className="flex flex-wrap items-center gap-1.5">
                  {turn.response.cached ? (
                    <span title="Served from in-memory investigation cache for identical repository, question, and model">
                      <StatusBadge variant="sample" label="CACHED RESPONSE" />
                    </span>
                  ) : null}
                  {turn.response.mode === "llm_grounded" &&
                  health?.llm_model &&
                  turn.response.model &&
                  turn.response.model !== health.llm_model ? (
                    <StatusBadge
                      variant="medium"
                      label={`FALLBACK FROM ${health.llm_model}`}
                    />
                  ) : null}
                  <StatusBadge
                    variant={turn.response.mode === "llm_grounded" ? "confirmed" : "neutral"}
                    label={
                      turn.response.mode === "llm_grounded"
                        ? `${turn.response.provider.toUpperCase()} · ${turn.response.model ?? "LLM"}`
                        : "RELATE GRAPH FALLBACK"
                    }
                  />
                </div>
              </div>

              {turn.response.fallback_reason && turn.response.mode === "deterministic_graph_fallback" ? (
                <div className="flex items-start gap-2 rounded border border-amber-500/25 bg-amber-500/5 px-3 py-2 text-[11px] text-amber-200/90">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" aria-hidden="true" />
                  <span>{turn.response.fallback_reason}</span>
                </div>
              ) : null}

              <FormattedAnswer content={turn.response.answer} />

              {turn.response.graph_paths.length > 0 ? (
                <details className="rounded border border-[#1f2534] bg-[#0b0e14] p-3 text-xs">
                  <summary className="flex cursor-pointer items-center gap-1.5 font-medium text-slate-300">
                    <GitCommitHorizontal className="h-3.5 w-3.5 text-blue-400" aria-hidden="true" />
                    Retrieved Dependency Paths ({turn.response.graph_paths.length})
                  </summary>
                  <ul className="mt-2 space-y-1 font-mono text-[11px] text-slate-400">
                    {turn.response.graph_paths.map((gp, idx) => (
                      <li key={idx}>• {gp}</li>
                    ))}
                  </ul>
                </details>
              ) : null}

              {turn.response.evidence.length > 0 ? (
                <details className="rounded border border-[#1f2534] bg-[#0b0e14] p-3 text-xs">
                  <summary className="cursor-pointer font-medium text-slate-300">
                    Graph Evidence &amp; Source References ({turn.response.evidence.length})
                  </summary>
                  <ul className="mt-2.5 space-y-2">
                    {turn.response.evidence.map((ev) => (
                      <li
                        key={ev.node_id}
                        className="rounded border border-[#1b202d] bg-[#10131b] p-2.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="flex items-center gap-1.5 font-mono text-[11px] font-medium text-slate-100">
                            <FileCode2 className="h-3.5 w-3.5 text-blue-400" aria-hidden="true" />
                            [{ev.node_type}] {ev.name}
                          </span>
                          {ev.file_path ? (
                            <span className="font-mono text-[10px] text-slate-400">
                              {ev.file_path}
                              {ev.line ? `:${ev.line}` : ""}
                            </span>
                          ) : null}
                        </div>
                        {ev.relationship_summary ? (
                          <p className="mt-1 text-[11px] text-slate-400">
                            {ev.relationship_summary}
                          </p>
                        ) : null}
                        {ev.snippet ? (
                          <pre className="mt-2 max-h-36 overflow-auto rounded border border-[#1d2230] bg-[#090b0f] p-2 font-mono text-[10px] text-slate-300">
                            <code>{ev.snippet}</code>
                          </pre>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}

              {turn.response.limitations ? (
                <p className="text-[11px] text-slate-500">
                  Scope: {turn.response.limitations}
                </p>
              ) : null}
            </article>
          ))
        )}
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2">
        <label htmlFor="investigate-input" className="sr-only">
          Ask a question about the repository
        </label>
        <input
          id="investigate-input"
          type="text"
          required
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about architecture, dependencies, callers, or test coverage..."
          className="flex-1 rounded-md border border-[#242b3b] bg-[#10131a] px-3 py-2.5 text-xs text-slate-100 placeholder:text-slate-600 focus:border-blue-500"
        />
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
        >
          {loading ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          ) : (
            <Send className="h-3.5 w-3.5" aria-hidden="true" />
          )}
          <span>Ask</span>
        </button>
      </form>
      {error ? (
        <p role="alert" className="text-xs text-rose-400">
          {error}
        </p>
      ) : null}
    </div>
  );
}
