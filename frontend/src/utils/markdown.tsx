import type { ReactNode } from "react";

export function normalizeLatexArrows(text: string): string {
  return text
    .replace(/\$\\(?:rightarrow|to)\$/g, "→")
    .replace(/\$\\leftarrow\$/g, "←")
    .replace(/\$\\leftrightarrow\$/g, "↔")
    .replace(/\\(?:rightarrow|to)\b/g, "→")
    .replace(/\\leftarrow\b/g, "←")
    .replace(/\\leftrightarrow\b/g, "↔");
}

/** Render inline backtick code spans, bold, and italic tokens without external markdown deps. */
export function renderInlineMarkdown(text: string): ReactNode[] {
  const normalized = normalizeLatexArrows(text);
  const tokens = normalized.split(
    /(`[^`]+`|\*\*[^*]+\*\*|(?<!\w)\*[^*\n]+\*(?!\w)|(?<!\w)_[^_\n]+_(?!\w))/g
  );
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
      ((tok.startsWith("_") && tok.endsWith("_")) ||
        (tok.startsWith("*") && tok.endsWith("*"))) &&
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
