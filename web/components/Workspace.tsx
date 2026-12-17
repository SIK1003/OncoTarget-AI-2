"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { apiGet, loadAnalysis, pushHistory, readHistory, saveAnalysis } from "@/lib/api";
import { Analysis, Finding, TargetRow, scoreText } from "@/lib/types";
import { ErrorNote, SignInNeeded, TierBadge, useSignedIn } from "@/components/ui";

const EXAMPLES = [
  "Identify potential therapeutic targets in EGFR-mutant non-small-cell lung cancer.",
  "Investigate the role of MET amplification in resistance to EGFR inhibitors.",
  "Identify biomarkers associated with treatment response in triple-negative breast cancer.",
];

export function Workspace() {
  const signedIn = useSignedIn();
  const [query, setQuery] = useState(EXAMPLES[0]);
  const [depth, setDepth] = useState(5);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [history, setHistory] = useState<string[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [year, setYear] = useState("all");
  const [study, setStudy] = useState("all");
  const [compare, setCompare] = useState("");

  useEffect(() => {
    const stored = loadAnalysis<Analysis>();
    if (stored?.analysis) {
      setAnalysis(stored.analysis);
      if (stored.analysis.query) setQuery(stored.analysis.query);
      setSelected(stored.analysis.target_ranking?.[0]?.target || "");
    }
    setHistory(readHistory());
  }, []);

  async function run(event?: FormEvent) {
    event?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams({ query, max_results: String(depth) });
      const result = await apiGet<Analysis>(`/research/intelligence?${params.toString()}`);
      setAnalysis(result);
      saveAnalysis(result);
      pushHistory(query);
      setHistory(readHistory());
      setSelected(result.target_ranking?.[0]?.target || "");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Research request failed.");
    } finally {
      setBusy(false);
    }
  }

  const findings = analysis?.scored_findings || [];
  const years = Array.from(new Set(findings.map((item) => item.publication_year).filter(Boolean))) as string[];
  const studies = Array.from(new Set(findings.map((item) => item.study_design).filter(Boolean))) as string[];
  const visible = useMemo(() => {
    return findings.filter((item) => {
      if (selected && !(item.targets || []).some((target) => target.toLowerCase() === selected.toLowerCase())) return false;
      if (year !== "all" && item.publication_year !== year) return false;
      if (study !== "all" && item.study_design !== study) return false;
      return true;
    });
  }, [findings, selected, year, study]);

  const current = (analysis?.target_ranking || []).find((item) => item.target === selected);
  const other = (analysis?.target_ranking || []).find((item) => item.target === compare);

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
      <section className="space-y-6">
        {signedIn === false && <SignInNeeded what="Running research needs an account." />}
        <form onSubmit={run} className="rounded-2xl border border-line bg-panel p-5">
          <p className="font-display text-2xl font-semibold">New research session</p>
          <p className="mt-2 max-w-3xl text-sm text-slate-400">
            The question is sent to PubMed. Targets and scores come back from the existing extractor and scoring engine.
          </p>
          <textarea
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className="mt-4 h-28 w-full rounded-xl border border-line bg-field p-3 text-sm outline-none"
          />
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <label className="text-sm text-slate-300">
              Literature depth
              <select value={depth} onChange={(event) => setDepth(Number(event.target.value))} className="ml-2 rounded-lg border border-line bg-field px-2 py-1">
                {[3, 5, 8, 12].map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <button disabled={busy} className="rounded-full bg-tide px-4 py-2 text-sm font-semibold text-on-accent disabled:opacity-60">
              {busy ? "Retrieving literature…" : "Run research"}
            </button>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {EXAMPLES.map((example) => (
              <button type="button" key={example} className="rounded-full border border-line px-3 py-1 text-left text-xs text-slate-300" onClick={() => setQuery(example)}>
                {example}
              </button>
            ))}
          </div>
          {history.length > 0 && (
            <div className="mt-4 text-xs text-slate-400">
              Recent questions: {history.map((item) => (
                <button type="button" key={item} className="mr-2 underline" onClick={() => setQuery(item)}>{item.slice(0, 48)}</button>
              ))}
            </div>
          )}
          {error && <ErrorNote text={error || ""} className="mt-4" />}
        </form>

        {analysis && (
          <>
            <div className="grid gap-3 sm:grid-cols-4">
              <Stat label="Papers retrieved" value={String(analysis.papers_found ?? "—")} />
              <Stat label="Findings" value={String(analysis.findings_extracted ?? "—")} />
              <Stat label="Ranked targets" value={String(analysis.targets_found ?? "—")} />
              <Stat label="Retrieved" value={(analysis.retrieved_at || "").slice(0, 19) || "—"} />
            </div>
            <p className="text-sm text-slate-400">{analysis.evidence_scope}</p>
            <p className="text-sm text-slate-400">{analysis.query_interpretation?.note}</p>

            <div className="rounded-2xl border border-line bg-panel p-5">
              <h2 className="font-display text-xl">Target ranking</h2>
              <div className="mt-4 space-y-3">
                {(analysis.target_ranking || []).map((target) => (
                  <button key={target.target} type="button" onClick={() => setSelected(target.target || "")} className="block w-full rounded-xl border border-line p-4 text-left hover:border-tide/50">
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="font-display text-lg">{target.rank}. {target.target}</span>
                      <span className="text-sm text-tide">{scoreText(target.score_presentation)}</span>
                    </div>
                    <div className="mt-2"><TierBadge tier={target.evidence_tier} /></div>
                    <p className="mt-1 text-xs text-slate-400">{target.score_presentation?.note}</p>
                    <p className="mt-2 text-xs text-slate-300">
                      {target.supporting_papers ?? 0} supporting papers · score band {target.evidence_level || "unavailable"} · confidence {target.evidence_confidence || "unavailable"}
                    </p>
                  </button>
                ))}
                {(analysis.target_ranking || []).length === 0 && <p className="text-sm text-slate-400">No ranked targets were returned.</p>}
              </div>
            </div>

            <div className="rounded-2xl border border-line bg-panel p-5">
              <div className="flex flex-wrap gap-3">
                <select value={year} onChange={(event) => setYear(event.target.value)} className="rounded-lg border border-line bg-field px-2 py-1 text-sm">
                  <option value="all">All years</option>
                  {years.map((item) => <option key={item}>{item}</option>)}
                </select>
                <select value={study} onChange={(event) => setStudy(event.target.value)} className="rounded-lg border border-line bg-field px-2 py-1 text-sm">
                  <option value="all">All study types</option>
                  {studies.map((item) => <option key={item}>{item}</option>)}
                </select>
              </div>
              <div className="mt-4 space-y-3">
                {visible.map((finding) => <EvidenceCard key={`${finding.pmid}-${finding.title}`} finding={finding} />)}
                {visible.length === 0 && <p className="text-sm text-slate-400">No literature rows match the current filters.</p>}
              </div>
            </div>

            <div className="rounded-2xl border border-line bg-panel p-5">
              <h2 className="font-display text-xl">Therapeutic hypotheses</h2>
              <p className="mt-1 text-xs text-slate-400">Shown only when the recommender extracted an explicit relationship. Clinical efficacy is not established.</p>
              <div className="mt-4 space-y-3">
                {(analysis.recommendations || []).map((item, index) => (
                  <article key={`${item.target}-${item.therapy}-${index}`} className="rounded-xl border border-line p-4">
                    <h3 className="font-display">{item.target} → {item.therapy}</h3>
                    <p className="mt-2 text-sm text-slate-300">{item.reason}</p>
                    <p className="mt-2 text-xs text-slate-400">{item.evidence_type} · {scoreText(item.score_presentation)}</p>
                    <p className="text-xs text-slate-500">{item.score_presentation?.note}</p>
                    <p className="mt-2 text-xs">PMIDs: {(item.pmids || []).join(", ") || "none recorded"}</p>
                  </article>
                ))}
                {(analysis.recommendations || []).length === 0 && <p className="text-sm text-slate-400">No explicit therapeutic hypothesis was returned.</p>}
              </div>
            </div>

            {current && other && (
              <div className="grid gap-3 md:grid-cols-2">
                <CompareCard row={current} />
                <CompareCard row={other} />
              </div>
            )}
          </>
        )}
      </section>

      <aside className="space-y-4">
        <div className="rounded-2xl border border-line bg-panel p-4">
          <h2 className="font-display text-lg">Research inspector</h2>
          {!current && <p className="mt-3 text-sm text-slate-400">Run a session and select a target.</p>}
          {current && (
            <div className="mt-3 space-y-2 text-sm">
              <p className="font-display text-xl">{current.target}</p>
              <TierBadge tier={current.evidence_tier} full />
              <p>Average: {scoreText(current.score_presentation)}</p>
              <p className="text-xs text-slate-400">{current.score_presentation?.note}</p>
              <p>Total: {scoreText(current.total_score_presentation)}</p>
              <p>Score band: {current.evidence_level || "unavailable"}</p>
              <p>Papers: {(current.paper_ids || []).join(", ") || "none"}</p>
              <p>Biomarkers: {(current.biomarkers || []).join(", ") || "none linked"}</p>
              <div>
                <p className="text-xs uppercase tracking-wide text-slate-500">Limitations</p>
                {(current.evidence_gaps || []).map((gap, index) => (
                  <p key={index} className="text-xs text-slate-300">{typeof gap === "string" ? gap : gap.gap}</p>
                ))}
              </div>
            </div>
          )}
          <label className="mt-4 block text-xs text-slate-400">
            Compare with
            <select value={compare} onChange={(event) => setCompare(event.target.value)} className="mt-1 w-full rounded-lg border border-line bg-field px-2 py-1 text-sm text-fg">
              <option value="">None</option>
              {(analysis?.target_ranking || []).filter((item) => item.target !== selected).map((item) => (
                <option key={item.target} value={item.target}>{item.target}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="rounded-2xl border border-line bg-panel p-4 text-sm">
          <h2 className="font-display text-lg">Contradictory wording</h2>
          {(analysis?.contradictory_evidence || []).length === 0 && <p className="mt-2 text-slate-400">None detected in the retrieved abstracts.</p>}
          {(analysis?.contradictory_evidence || []).slice(0, 6).map((item, index) => (
            <p key={index} className="mt-3 text-xs text-slate-300">PMID {item.pmid}: {item.passage}</p>
          ))}
        </div>
      </aside>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-line bg-panel p-3">
      <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 font-display text-lg">{value}</div>
    </div>
  );
}

function EvidenceCard({ finding }: { finding: Finding }) {
  const authors = (finding.authors || []).slice(0, 6).join(", ");
  return (
    <article className="rounded-xl border border-line p-4">
      <div className="flex items-start justify-between gap-4">
        <h3 className="font-display text-base">{finding.title || "Untitled record"}</h3>
        <span className="shrink-0 text-sm text-tide">{scoreText(finding.score_presentation)}</span>
      </div>
      <p className="mt-1 text-xs text-slate-500">{finding.score_presentation?.note}</p>
      <p className="mt-2 text-xs text-slate-300">
        {authors || "Authors were not present on the source record."}
        {finding.publication_year ? ` · ${finding.publication_year}` : ""}
        {finding.journal ? ` · ${finding.journal}` : ""}
      </p>
      <p className="mt-2 text-sm text-slate-300">{finding.abstract || "No abstract was stored."}</p>
      <p className="mt-2 text-xs text-slate-400">
        {finding.abstract_only !== false ? "Abstract-level record. Full text was not retrieved." : "Full text was present on the record."}
        {" "}Study type: {finding.study_design || "Unclassified"}.
      </p>
      <p className="mt-2 text-xs">
        Targets: {(finding.targets || []).join(", ") || "none extracted"} · Biomarkers: {(finding.biomarkers || []).join(", ") || "none extracted"}
      </p>
      <div className="mt-2 flex flex-wrap gap-3 text-xs">
        {finding.pmid && finding.pubmed_url && <a className="text-tide underline" href={finding.pubmed_url} target="_blank" rel="noreferrer">PMID {finding.pmid}</a>}
        {finding.doi && <span>DOI {finding.doi}</span>}
      </div>
    </article>
  );
}

function CompareCard({ row }: { row: TargetRow }) {
  return (
    <div className="rounded-xl border border-line p-4">
      <h3 className="font-display">{row.target}</h3>
      <p className="text-sm">{scoreText(row.score_presentation)}</p>
      <p className="text-xs text-slate-400">{row.evidence_level} · {row.supporting_papers} papers</p>
    </div>
  );
}
