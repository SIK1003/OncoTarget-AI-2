"use client";

import { useEffect, useState } from "react";
import { loadAnalysis } from "@/lib/api";
import { Analysis } from "@/lib/types";

export type ResearchState = {
  status: "loading" | "empty" | "ready";
  savedAt: string;
  analysis: Analysis | null;
};

export function useResearchSession(): ResearchState {
  const [state, setState] = useState<ResearchState>({ status: "loading", savedAt: "", analysis: null });

  useEffect(() => {
    const read = () => {
      const stored = loadAnalysis<Analysis>();
      if (!stored?.analysis?.query) {
        setState({ status: "empty", savedAt: "", analysis: null });
        return;
      }
      setState({ status: "ready", savedAt: stored.savedAt, analysis: stored.analysis });
    };
    read();
    window.addEventListener("oncotarget-analysis", read);
    window.addEventListener("storage", read);
    return () => {
      window.removeEventListener("oncotarget-analysis", read);
      window.removeEventListener("storage", read);
    };
  }, []);

  return state;
}

export function SessionBanner({ state }: { state: ResearchState }) {
  if (state.status === "loading") {
    return <p className="text-sm text-slate-400">Loading the saved research result…</p>;
  }
  if (state.status === "empty" || !state.analysis) {
    return (
      <p className="rounded-xl border border-line bg-panel p-4 text-sm text-slate-300">
        No research result is saved in this browser. Open the research workspace and run a question first.
      </p>
    );
  }
  return (
    <p className="text-sm text-slate-400">
      Saved question: {state.analysis.query}
      {state.savedAt ? ` · stored ${state.savedAt.slice(0, 19)}` : ""}. Refresh keeps this result. It is the pipeline response, not a new search.
    </p>
  );
}
