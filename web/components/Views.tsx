"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { ManageAccount } from "@/components/Account";
import { Card, ErrorNote, Notice, PasswordField, SignInNeeded, Spinner, TierBadge, field, plain, strong, useSignedIn } from "@/components/ui";
import { MoleculeViewer } from "@/components/MoleculeViewer";
import { AUTH_EVENT, apiBase, apiDelete, apiGet, apiPost, authHeaders, clearToken, hasToken, saveToken } from "@/lib/api";
import { SessionBanner, useResearchSession } from "@/lib/session";
import { Analysis, Finding, pubmedLink, scoreText } from "@/lib/types";

function useStoredAnalysis() {
  return useResearchSession().analysis;
}

export function TargetExplorer() {
  const session = useResearchSession();
  const analysis = session.analysis;
  const rows = analysis?.target_ranking || [];
  const findings = analysis?.scored_findings || [];
  return (
    <section className="space-y-4">
      <h1 className="font-display text-3xl">Target explorer</h1>
      <SessionBanner state={session} />
      {session.status === "ready" && rows.length === 0 && (
        <p className="text-sm text-slate-300">The pipeline returned no ranked targets for this question.</p>
      )}
      {rows.map((row) => {
        const related = findings.filter((finding) =>
          (finding.targets || []).some((target) => target.toLowerCase() === (row.target || "").toLowerCase()),
        );
        return (
          <article key={row.target} className="rounded-2xl border border-line bg-panel p-4">
            <h2 className="font-display text-xl">{row.rank ? `#${row.rank} ` : ""}{row.target}</h2>
            <div className="mt-2"><TierBadge tier={row.evidence_tier} full /></div>
            <p className="mt-3 text-sm">Literature score: {scoreText(row.score_presentation)} · score band {row.evidence_level || "unavailable"}</p>
            {row.ranking_score !== undefined && (
              <p className="text-sm">Ranking score: {row.ranking_score.toFixed(2)} (average adjusted for the number of papers)</p>
            )}
            <p className="mt-2 text-xs text-slate-400">{row.score_presentation?.note}</p>
            <p className="mt-2 text-sm">Biomarkers: {(row.biomarkers || []).join(", ") || "None explicitly linked."}</p>
            <div className="mt-2 text-sm">
              Supporting papers:{" "}
              {(row.paper_ids || []).length === 0 && "None recorded."}
              {(row.paper_ids || []).map((pmid) => {
                const href = pubmedLink(pmid);
                return href ? (
                  <a key={pmid} className="mr-3 text-tide underline" href={href} target="_blank" rel="noreferrer">PMID {pmid}</a>
                ) : (
                  <span key={pmid} className="mr-3">PMID unavailable</span>
                );
              })}
            </div>
            {related.map((finding) => (
              <p key={`${finding.pmid}-${finding.title}`} className="mt-2 text-xs text-slate-400">{finding.title}</p>
            ))}
          </article>
        );
      })}
    </section>
  );
}

export function BiomarkerExplorer() {
  const session = useResearchSession();
  const rows = session.analysis?.biomarkers || [];
  return (
    <section className="space-y-4">
      <h1 className="font-display text-3xl">Biomarker explorer</h1>
      <SessionBanner state={session} />
      {session.status === "ready" && rows.length === 0 && (
        <p className="text-sm text-slate-300">No biomarker could be tied to a target in this result.</p>
      )}
      {rows.map((row) => (
        <article key={row.biomarker} className="rounded-2xl border border-line bg-panel p-4">
          <h2 className="font-display text-xl">{row.biomarker}</h2>
          <p className="text-sm">Supporting papers: {row.supporting_papers ?? "unavailable"}</p>
          <p className="text-sm">Targets: {(row.targets || []).join(", ") || "not linked"}</p>
          <div className="mt-2 text-sm">
            {(row.pmids || []).length === 0 && <span>No PMID was stored for this biomarker.</span>}
            {(row.pmids || []).map((pmid) => {
              const href = pubmedLink(pmid);
              return href ? (
                <a key={pmid} className="mr-3 text-tide underline" href={href} target="_blank" rel="noreferrer">PMID {pmid}</a>
              ) : null;
            })}
          </div>
        </article>
      ))}
    </section>
  );
}

type StructureResponse = {
  status: string;
  message: string;
  identity?: {
    gene_symbol?: string;
    protein_name?: string;
    accession?: string;
    ensembl_ids?: string[];
    organism?: string;
    source_url?: string;
  };
  structures?: Array<{
    pdb_id: string;
    chain_id?: string;
    experimental_method?: string;
    resolution?: number;
    coverage?: number;
    unp_start?: number;
    unp_end?: number;
    ligands?: Array<{ ligand_id?: string; name?: string; context?: string }>;
    pdb_url?: string;
    download_url?: string;
    limitations?: string[];
    title?: string;
  }>;
};

export function MolecularExplorer() {
  const analysis = useStoredAnalysis();
  const [gene, setGene] = useState("");
  const [data, setData] = useState<StructureResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pdb, setPdb] = useState<string | null>(null);
  const [pick, setPick] = useState<string>("");

  useEffect(() => {
    const first = analysis?.target_ranking?.[0]?.target;
    if (first) setGene(first);
  }, [analysis]);

  async function resolve(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setData(null);
    setPdb(null);
    try {
      const result = await apiGet<StructureResponse>(`/structures/resolve?gene=${encodeURIComponent(gene)}`);
      setData(result);
      setPdb(result.structures?.[0]?.pdb_id || null);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Structure lookup failed.");
    }
  }

  const current = data?.structures?.find((item) => item.pdb_id === pdb) || null;
  const ligands = (current?.ligands || []).map((item) => String(item.ligand_id || "").toUpperCase()).filter(Boolean);

  return (
    <section className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
      <div>
        <h1 className="font-display text-3xl">Molecular explorer</h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-400">Type a gene symbol such as EGFR, then resolve. A structure appears only after UniProt and PDBe confirm that gene.</p>
        <form onSubmit={resolve} className="mt-4 flex flex-wrap gap-2">
          <input value={gene} onChange={(event) => setGene(event.target.value)} className="min-w-48 rounded-lg border border-line bg-panel px-3 py-2" placeholder="EGFR" />
          <button className="rounded-full bg-tide px-4 py-2 text-sm font-semibold text-on-accent">Resolve structure</button>
        </form>
        {error && <p className="mt-3 text-sm text-danger">{error}</p>}
        {data && <p className="mt-3 text-sm text-slate-300">{data.message}</p>}
        <div className="mt-4">
          {pdb ? (
            <MoleculeViewer pdbId={pdb} ligandIds={ligands} onPick={(value) => setPick(value ? `${value.kind} ${value.resn || ""} ${value.resi || ""} chain ${value.chain || ""} — ${value.note}` : "")} />
          ) : (
            <div className="rounded-2xl border border-dashed border-line px-4 py-10 text-sm text-slate-400">
              {data ? "No verified matching structure was found for this target." : "The 3D viewer stays empty until a structure is verified."}
            </div>
          )}
        </div>
      </div>
      <aside className="rounded-2xl border border-line bg-panel p-4 text-sm">
        <h2 className="font-display text-lg">Structure record</h2>
        {!data && <p className="mt-3 text-slate-400">No lookup yet. Enter a gene symbol and press Resolve structure.</p>}
        {data && !current && <p className="mt-3 text-slate-400">No verified matching structure was found for this target.</p>}
        {data?.identity && (
          <div className="mt-3 space-y-1">
            <p>{data.identity.protein_name || "Protein name unavailable"}</p>
            <p>Gene: {data.identity.gene_symbol}</p>
            <p>UniProt: {data.identity.accession}</p>
            <p>Ensembl: {(data.identity.ensembl_ids || []).join(", ") || "not returned"}</p>
            <p>Organism: {data.identity.organism || "unavailable"}</p>
            {data.identity.source_url && <a className="text-tide underline" href={data.identity.source_url}>UniProt record</a>}
          </div>
        )}
        {current && (
          <div className="mt-4 space-y-1">
            <label className="block text-xs">
              Structure
              <select value={pdb || ""} onChange={(event) => setPdb(event.target.value)} className="mt-1 w-full rounded-lg border border-line bg-field px-2 py-1">
                {data?.structures?.map((item) => <option key={item.pdb_id}>{item.pdb_id}</option>)}
              </select>
            </label>
            <p>Method: {current.experimental_method || "unavailable"}</p>
            <p>Resolution: {current.resolution ?? "unavailable"}</p>
            <p>Chain: {current.chain_id || "unavailable"}</p>
            <p>Mapped span: {current.unp_start ?? "?"}–{current.unp_end ?? "?"}</p>
            <p>Coverage: {current.coverage ?? "unavailable"}</p>
            <p className="text-xs text-slate-400">{current.title}</p>
            {(current.ligands || []).map((ligand, index) => (
              <p key={index} className="text-xs">Ligand {ligand.ligand_id}: {ligand.name}. {ligand.context}</p>
            ))}
            {(current.limitations || []).map((item) => <p key={item} className="text-xs text-slate-500">{item}</p>)}
            <div className="flex gap-3 pt-2 text-xs">
              {current.pdb_url && <a className="underline" href={current.pdb_url}>RCSB</a>}
              {current.download_url && <a className="underline" href={current.download_url}>PDB file</a>}
            </div>
          </div>
        )}
        {pick && <p className="mt-4 text-xs text-slate-300">{pick}</p>}
      </aside>
    </section>
  );
}

type PathwayResponse = {
  status: string;
  message: string;
  pathways?: Array<{ st_id: string; name?: string; source_url?: string; evidence_class?: string }>;
  edges?: Array<{ source: string; target: string; relation: string; evidence_class: string; event_id?: string }>;
  limitations?: string[];
};

const NODE_W = 200;
const NODE_H = 34;
const COL_GAP = 80;
const ROW_GAP = 16;
const MAX_COLUMNS = 5;

// Places pathway nodes in columns from inputs to outputs, one box per row, so nothing overlaps.
function layoutPathway(edges: Array<{ source: string; target: string }>) {
  const names: string[] = [];
  const seen = new Set<string>();
  for (const edge of edges) {
    for (const name of [edge.source, edge.target]) {
      if (!seen.has(name)) {
        seen.add(name);
        names.push(name);
      }
    }
  }
  const column = new Map<string, number>(names.map((name) => [name, 0]));
  for (let pass = 0; pass < names.length; pass += 1) {
    let changed = false;
    for (const edge of edges) {
      if (edge.source === edge.target) continue;
      const wanted = Math.min(MAX_COLUMNS - 1, (column.get(edge.source) || 0) + 1);
      if (wanted > (column.get(edge.target) || 0)) {
        column.set(edge.target, wanted);
        changed = true;
      }
    }
    if (!changed) break;
  }
  const rows = new Map<number, number>();
  const positions = new Map<string, { x: number; y: number }>();
  for (const name of names) {
    const col = column.get(name) || 0;
    const row = rows.get(col) || 0;
    rows.set(col, row + 1);
    positions.set(name, { x: 20 + col * (NODE_W + COL_GAP), y: 20 + row * (NODE_H + ROW_GAP) });
  }
  const columns = Math.max(1, ...Array.from(column.values()).map((value) => value + 1));
  const tallest = Math.max(1, ...Array.from(rows.values()));
  return {
    positions,
    width: 40 + columns * NODE_W + (columns - 1) * COL_GAP,
    height: 40 + tallest * NODE_H + (tallest - 1) * ROW_GAP,
  };
}

export function PathwayExplorer() {
  const session = useResearchSession();
  const genes = (session.analysis?.target_ranking || []).map((row) => row.target).filter((gene): gene is string => Boolean(gene));
  const [gene, setGene] = useState("");
  const [data, setData] = useState<PathwayResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState("");

  useEffect(() => {
    if (!gene && genes[0]) setGene(genes[0]);
  }, [gene, genes]);

  async function load(event?: FormEvent, symbol?: string) {
    event?.preventDefault();
    const chosen = (symbol || gene).trim();
    if (!chosen) return;
    setLoading(true);
    setError(null);
    setData(null);
    try {
      const result = await apiGet<PathwayResponse>(`/pathways/resolve?gene=${encodeURIComponent(chosen)}`);
      setData(result);
      setSelected("");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Pathway lookup failed.");
    } finally {
      setLoading(false);
    }
  }

  const layout = layoutPathway(data?.edges || []);
  const nodes = layout.positions;

  return (
    <section>
      <h1 className="font-display text-3xl">Pathway explorer</h1>
      <p className="mt-2 max-w-3xl text-sm text-slate-400">Genes come from the saved target ranking. Edges are returned by Reactome and are not inferred.</p>
      <div className="mt-3"><SessionBanner state={session} /></div>
      {session.status === "ready" && genes.length === 0 && (
        <p className="mt-3 text-sm">This result has no gene symbol to look up.</p>
      )}
      {genes.length > 0 && (
        <form onSubmit={(event) => load(event)} className="mt-4 flex flex-wrap gap-2">
          <select value={gene} onChange={(event) => setGene(event.target.value)} className="rounded-lg border border-line bg-panel px-3 py-2">
            {genes.map((item) => <option key={item}>{item}</option>)}
          </select>
          <button disabled={loading} className="rounded-full bg-tide px-4 py-2 text-sm font-semibold text-on-accent disabled:opacity-60">
            {loading ? "Loading Reactome…" : "Load pathway"}
          </button>
        </form>
      )}
      {error && <ErrorNote text={error || ""} className="mt-3" />}
      {data && <p className="mt-3 text-sm">{data.message}</p>}
      {data && (data.edges || []).length > 0 && (
        <div className="mt-4 overflow-x-auto rounded-2xl border border-line bg-field p-3">
          <svg width={layout.width} height={layout.height} role="img" aria-label="Pathway graph from Reactome, inputs on the left and outputs on the right">
            <defs>
              <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0 0 L8 4 L0 8 z" style={{ fill: "rgb(var(--tide))" }} />
              </marker>
            </defs>
            {(data.edges || []).map((edge, index) => {
              const from = nodes.get(edge.source);
              const to = nodes.get(edge.target);
              if (!from || !to || edge.source === edge.target) return null;
              const forward = to.x > from.x;
              const x1 = forward ? from.x + NODE_W : from.x;
              const x2 = forward ? to.x : to.x;
              const y1 = from.y + NODE_H / 2;
              const y2 = to.y + NODE_H / 2;
              const bend = forward ? (x2 - x1) / 2 : -40;
              return (
                <path
                  key={index}
                  d={`M${x1} ${y1} C${x1 + bend} ${y1}, ${x2 - bend} ${y2}, ${x2} ${y2}`}
                  fill="none"
                  strokeWidth="1.2"
                  markerEnd="url(#arrow)"
                  style={{ stroke: "rgb(var(--tide))", opacity: 0.7 }}
                />
              );
            })}
            {Array.from(nodes.entries()).map(([name, point]) => (
              <g key={name} onClick={() => setSelected(name)} className="cursor-pointer">
                <title>{name}</title>
                <rect x={point.x} y={point.y} width={NODE_W} height={NODE_H} rx="8" style={{ fill: "rgb(var(--panel))", stroke: name === selected ? "rgb(var(--tide))" : "rgb(var(--iris))" }} />
                <text x={point.x + 10} y={point.y + NODE_H / 2 + 4} style={{ fill: "rgb(var(--fg))" }} fontSize="11">{name.length > 30 ? `${name.slice(0, 29)}…` : name}</text>
              </g>
            ))}
          </svg>
        </div>
      )}
      {data && (data.edges || []).length > 0 && <p className="mt-2 text-xs text-slate-400">Read left to right, from inputs to outputs. Hover a box to see its full name.</p>}
      {data && (data.edges || []).length === 0 && <p className="mt-3 text-sm text-slate-400">Reactome returned no input or output edges for this gene.</p>}
      {selected && <p className="mt-3 text-sm">Selected node: {selected}. Relationship class: curated Reactome record.</p>}
      <div className="mt-4 space-y-2 text-sm">
        {(data?.pathways || []).map((pathway) => (
          <p key={pathway.st_id}>{pathway.name} · {pathway.evidence_class} · {pathway.source_url && <a className="underline" href={pathway.source_url}>{pathway.st_id}</a>}</p>
        ))}
        {(data?.limitations || []).map((item) => <p key={item} className="text-xs text-slate-500">{item}</p>)}
      </div>
    </section>
  );
}

export function LiteratureLibrary() {
  const session = useResearchSession();
  const findings = session.analysis?.scored_findings || [];
  const linked = findings.filter((finding) => pubmedLink(finding.pmid, finding.pubmed_url));
  const unlinked = findings.filter((finding) => !pubmedLink(finding.pmid, finding.pubmed_url));
  return (
    <section className="space-y-3">
      <h1 className="font-display text-3xl">Literature library</h1>
      <SessionBanner state={session} />
      {session.status === "ready" && findings.length === 0 && <p className="text-sm">The pipeline returned no findings.</p>}
      {linked.map((finding) => <PaperCard key={`${finding.pmid}-${finding.title}`} finding={finding} />)}
      {unlinked.length > 0 && (
        <p className="text-sm text-slate-400">{unlinked.length} record(s) had no numeric PMID, so no PubMed link is shown.</p>
      )}
    </section>
  );
}

function PaperCard({ finding }: { finding: Finding }) {
  const href = pubmedLink(finding.pmid, finding.pubmed_url);
  return (
    <article className="rounded-2xl border border-line bg-panel p-4">
      <h2 className="font-display">{finding.title || "Untitled record"}</h2>
      <p className="text-sm">{scoreText(finding.score_presentation)} · {finding.study_design || "Unclassified"}</p>
      <p className="text-xs text-slate-400">{finding.abstract_only !== false ? "Abstract only. Full text was not retrieved." : "The source record included a full-text flag."}</p>
      {href && finding.pmid && <a className="text-sm text-tide underline" href={href} target="_blank" rel="noreferrer">PMID {finding.pmid}</a>}
    </article>
  );
}

export function ReportsPage() {
  const signedIn = useSignedIn();
  const session = useResearchSession();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function download(format: string) {
    if (!session.analysis) return;
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(`${apiBase()}/research/report`, {
        method: "POST",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({ report_format: format, result: session.analysis }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        setMessage(typeof body.detail === "string" ? body.detail : "Report request failed.");
        return;
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `oncotarget-report.${format === "pdf" ? "pdf" : format === "text" ? "txt" : "html"}`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (exc) {
      setMessage(exc instanceof Error ? exc.message : "Report request failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h1 className="font-display text-3xl">Research reports</h1>
      <p className="mt-2 max-w-3xl text-sm text-slate-400">The file is rendered from the saved pipeline result. It does not run a second PubMed search.</p>
      {signedIn === false && <SignInNeeded className="mt-4" what="Downloading a report needs an account." />}
      <div className="mt-3"><SessionBanner state={session} /></div>
      {session.status === "ready" && (
        <div className="mt-4 flex flex-wrap gap-3 text-sm">
          <button disabled={busy} className="rounded-full bg-tide px-4 py-2 font-semibold text-on-accent disabled:opacity-60" onClick={() => download("html")}>HTML report</button>
          <button disabled={busy} className="rounded-full border border-line px-4 py-2 disabled:opacity-60" onClick={() => download("pdf")}>PDF report</button>
          <button disabled={busy} className="rounded-full border border-line px-4 py-2 disabled:opacity-60" onClick={() => download("text")}>Text report</button>
        </div>
      )}
      {busy && <p className="mt-3 text-sm text-slate-400">Preparing the report…</p>}
      <ErrorNote text={message} className="mt-3" />
    </section>
  );
}

export function TeamPage() {
  const signedIn = useSignedIn();
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  async function invite(event: FormEvent) {
    event.preventDefault();
    try {
      const result = await apiPost<{ note?: string; email?: string }>("/team/invites", { email });
      setMessage(`${result.email || email}: ${result.note || "Stored."}`);
    } catch (exc) {
      setMessage(exc instanceof Error ? exc.message : "Invite failed.");
    }
  }
  return (
    <section>
      <h1 className="font-display text-3xl">Team workspace</h1>
      <p className="mt-2 text-sm text-slate-400">Shared invites require a Laboratory / Team plan. Enterprise SSO is not configured.</p>
      {signedIn === false && <SignInNeeded className="mt-4" what="Invites are tied to your account." />}
      <form onSubmit={invite} className="mt-4 flex gap-2">
        <input value={email} onChange={(event) => setEmail(event.target.value)} disabled={signedIn === false} className="rounded-lg border border-line bg-panel px-3 py-2 disabled:opacity-60" placeholder="colleague@lab.org" />
        <button disabled={signedIn === false} className="rounded-full bg-tide px-4 py-2 text-sm font-semibold text-on-accent disabled:cursor-not-allowed disabled:opacity-60">Store invite</button>
      </form>
      {message && <p className="mt-3 text-sm">{message}</p>}
    </section>
  );
}

type PlanInfo = {
  id?: string;
  name: string;
  monthly_searches: number;
  monthly_structures: number;
  monthly_reports: number;
  max_results: number;
  molecular: boolean;
  pathways: boolean;
  team: boolean;
  price_inr: number | null;
  price_usd: number | null;
  status?: string;
  expires_at?: string | null;
};
type Entitlements = {
  authenticated: boolean;
  email: string | null;
  plan: PlanInfo;
  usage: { period: string; searches: number; structures: number; reports: number };
};
type PlanList = {
  plans: Record<string, PlanInfo>;
  providers: { stripe_configured: boolean; razorpay_configured: boolean };
};

const UNLIMITED_FROM = 1_000_000;
const money = (minor: number, currency: "USD" | "INR") =>
  new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-US", { style: "currency", currency, maximumFractionDigits: 0 }).format(minor / 100);

function Meter({ label, used, limit }: { label: string; used: number; limit: number }) {
  const unlimited = limit >= UNLIMITED_FROM;
  const share = unlimited ? 0 : Math.min(100, Math.round((used / Math.max(1, limit)) * 100));
  const tone = share >= 100 ? "bg-danger" : share >= 80 ? "bg-warn" : "bg-tide";
  return (
    <div>
      <div className="flex items-baseline justify-between text-sm">
        <span>{label}</span>
        <span className="text-slate-400">{unlimited ? `${used} used · unlimited` : `${used} of ${limit} used`}</span>
      </div>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-fg/10" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={unlimited ? undefined : limit} aria-valuenow={used}>
        <div className={`h-full rounded-full transition-all duration-500 ${tone}`} style={{ width: unlimited ? "0%" : `${Math.max(share, used > 0 ? 3 : 0)}%` }} />
      </div>
    </div>
  );
}

export function BillingPage() {
  const [catalog, setCatalog] = useState<PlanList | null>(null);
  const [mine, setMine] = useState<Entitlements | null>(null);
  const [loadError, setLoadError] = useState("");
  const [message, setMessage] = useState("");
  const [ok, setOk] = useState(true);
  const [busy, setBusy] = useState("");
  const [plan, setPlan] = useState<"pro" | "team">("pro");
  useEffect(() => {
    apiGet<PlanList>("/billing/plans").then(setCatalog).catch((exc: Error) => setLoadError(exc.message));
    apiGet<Entitlements>("/billing/entitlements").then(setMine).catch((exc: Error) => setLoadError(exc.message));
  }, []);
  function notify(text: string, success: boolean) {
    setOk(success);
    setMessage(text);
  }
  async function cancel() {
    if (!window.confirm("Cancel renewal of your subscription?")) return;
    try {
      const result = await apiPost<{ message: string }>("/billing/cancel", {});
      notify(result.message, true);
    } catch (exc) {
      notify(exc instanceof Error ? exc.message : "Cancellation failed.", false);
    }
  }
  async function checkout(provider: "stripe" | "razorpay") {
    setMessage("");
    setBusy(provider);
    try {
      const result = await apiPost<{
        url?: string;
        order_id?: string;
        amount?: number;
        currency?: string;
        key_id?: string;
        plan_name?: string;
      }>("/billing/checkout", { plan, provider });
      if (result.url) {
        window.location.href = result.url;
        return;
      }
      if (provider === "razorpay" && result.order_id && result.key_id) {
        await openRazorpayCheckout(result);
        notify("Complete the Razorpay window. The plan stays unchanged until Razorpay confirms the payment to the server.", true);
        return;
      }
      notify("Checkout did not return a payment session.", false);
    } catch (exc) {
      notify(exc instanceof Error ? exc.message : "Checkout unavailable.", false);
    } finally {
      setBusy("");
    }
  }

  const current = mine?.plan;
  const isOwner = current?.id === "owner";
  const providers = catalog?.providers;
  const ordered = ["free", "pro", "team", "enterprise"].filter((id) => catalog?.plans[id]);
  // Until a payment provider is configured the product is in early access and paid plans are only previewed.
  const paymentsLive = !!(providers?.stripe_configured || providers?.razorpay_configured);

  return (
    <section>
      <h1 className="font-display text-3xl">Subscription and usage</h1>
      <p className="mt-2 max-w-3xl text-sm text-slate-400">Your plan is read from the server and enforced there. Card numbers are never stored.</p>
      {loadError && <ErrorNote text={loadError} className="mt-4" />}

      {mine && current && (
        <div className="mt-6">
        <Card title="Your plan" hint={mine.authenticated ? `Signed in as ${mine.email}` : "You are not signed in."}>
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-display text-2xl">{current.name}</span>
            <span className="rounded-full bg-tide/15 px-2.5 py-0.5 text-xs font-medium text-tide">{isOwner ? "Lifetime" : current.status || "active"}</span>
            {!isOwner && current.expires_at && <span className="text-xs text-slate-400">Renews or ends {current.expires_at.slice(0, 10)}</span>}
          </div>
          {!mine.authenticated ? (
            <p className="text-sm">
              <a className="underline" href="/account">Sign in</a> to see your usage and choose a plan.
            </p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-3">
              <Meter label="Searches" used={mine.usage.searches} limit={current.monthly_searches} />
              <Meter label="Structures" used={mine.usage.structures} limit={current.monthly_structures} />
              <Meter label="Reports" used={mine.usage.reports} limit={current.monthly_reports} />
            </div>
          )}
          <p className="text-xs text-slate-500">Usage period {mine.usage.period}. Counters reset each month.</p>
        </Card>
        </div>
      )}

      {catalog && !isOwner && (
        <>
          <h2 className="mt-8 font-display text-xl">{paymentsLive ? "Choose a plan" : "Plans"}</h2>
          {!paymentsLive && (
            <p className="mt-2 max-w-2xl rounded-lg border border-tide/40 bg-tide/10 p-3 text-sm">
              <strong className="font-semibold">Early access.</strong> OncoTarget AI is a free research tool while we collect feedback. The paid plans below show what is planned and cannot be bought yet.
            </p>
          )}
          <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {ordered.map((id) => {
              const item = catalog.plans[id];
              const here = current?.id === id;
              const buyable = id === "pro" || id === "team";
              const picked = buyable && paymentsLive && plan === id;
              return (
                <article key={id} className={`flex flex-col rounded-2xl border bg-panel p-5 ${picked ? "border-tide ring-1 ring-tide/40" : "border-line"}`}>
                  <div className="flex items-center justify-between">
                    <h3 className="font-display text-lg">{item.name}</h3>
                    {here && <span className="rounded-full bg-tide/15 px-2 py-0.5 text-xs text-tide">Current</span>}
                  </div>
                  <p className="mt-3 font-display text-3xl">
                    {item.price_usd === null ? "Custom" : item.price_usd === 0 ? "Free" : money(item.price_usd, "USD")}
                    {item.price_usd ? <span className="ml-1 text-sm font-normal text-slate-400">/ month</span> : null}
                  </p>
                  {item.price_inr ? <p className="text-xs text-slate-400">or {money(item.price_inr, "INR")} with Razorpay</p> : <p className="text-xs">&nbsp;</p>}
                  <ul className="mt-4 grid gap-1.5 text-sm text-slate-300">
                    <li>{item.monthly_searches} searches a month</li>
                    <li>{item.monthly_structures} structure lookups</li>
                    <li>{item.monthly_reports} reports</li>
                    <li>Up to {item.max_results} papers per search</li>
                    <li>Molecular and pathway tools</li>
                    <li className={item.team ? "" : "text-slate-500"}>{item.team ? "Team workspace" : "No team workspace"}</li>
                  </ul>
                  <div className="mt-5 flex-1" />
                  {buyable && !paymentsLive ? (
                    <p className="text-center text-xs text-slate-400">Coming soon</p>
                  ) : buyable ? (
                    <button type="button" disabled={here} className={picked ? strong : plain} onClick={() => setPlan(id as "pro" | "team")}>
                      {here ? "Current plan" : picked ? "Selected" : "Select"}
                    </button>
                  ) : id === "free" ? (
                    <p className="text-center text-xs text-slate-400">{here ? "You are on this plan" : "Included with every account"}</p>
                  ) : (
                    <p className="text-center text-xs text-slate-400">Priced to your needs. Contact support.</p>
                  )}
                </article>
              );
            })}
          </div>

          {paymentsLive && (
          <div className="mt-6">
          <Card title={`Pay for ${catalog.plans[plan]?.name || "your plan"}`} hint="Stripe renews monthly. Razorpay is a one-time payment for one billing period.">
            <div className="grid gap-2 sm:grid-cols-2">
              <button className={strong} disabled={!!busy || !providers?.stripe_configured} onClick={() => checkout("stripe")}>
                {busy === "stripe" ? <Spinner /> : "Pay with Stripe"}
              </button>
              <button className={plain} disabled={!!busy || !providers?.razorpay_configured} onClick={() => checkout("razorpay")}>
                {busy === "razorpay" ? <Spinner /> : "Pay with Razorpay"}
              </button>
            </div>
            <Notice text={message} ok={ok} />
            <p className="text-sm">
              <button className="underline hover:text-tide" onClick={cancel}>Cancel renewal</button> · <a className="underline hover:text-tide" href="/legal/refunds">Cancellation and refunds</a>
            </p>
          </Card>
          </div>
          )}
        </>
      )}

      {isOwner && <p className="mt-6 max-w-2xl text-sm text-slate-400">This account has owner access: every feature, no monthly limits and nothing to buy.</p>}
    </section>
  );
}

function openRazorpayCheckout(result: { order_id?: string; amount?: number; currency?: string; key_id?: string; plan_name?: string }) {
  return new Promise<void>((resolve, reject) => {
    const existing = document.querySelector("script[data-razorpay]");
    const start = () => {
      const Razorpay = (window as Window & { Razorpay?: new (options: Record<string, unknown>) => { open: () => void } }).Razorpay;
      if (!Razorpay) {
        reject(new Error("Razorpay checkout did not load."));
        return;
      }
      const checkout = new Razorpay({
        key: result.key_id,
        amount: result.amount,
        currency: result.currency || "INR",
        order_id: result.order_id,
        name: "OncoTarget AI",
        description: result.plan_name || "Subscription",
      });
      checkout.open();
      resolve();
    };
    if (existing) {
      start();
      return;
    }
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.dataset.razorpay = "true";
    script.onload = start;
    script.onerror = () => reject(new Error("Razorpay checkout could not be loaded."));
    document.body.appendChild(script);
  });
}

// What gets stored when someone saves research: the question, the counts and the top targets with their
// evidence tier and PubMed IDs. Not the abstracts, so a saved item stays small.
function savedSummary(analysis: Analysis) {
  return {
    version: 1,
    retrieved_at: analysis.retrieved_at ?? null,
    papers_found: analysis.papers_found ?? null,
    targets_found: analysis.targets_found ?? null,
    targets: (analysis.target_ranking || []).slice(0, 10).map((row) => ({
      rank: row.rank ?? null,
      target: row.target ?? "",
      score: row.score_presentation?.display ?? null,
      tier: row.evidence_tier?.tier ?? null,
      tier_label: row.evidence_tier?.label ?? null,
      pmids: (row.paper_ids || []).slice(0, 10),
    })),
  };
}

async function saveResearch(analysis: Analysis) {
  const name = (analysis.query || "Research").slice(0, 80);
  return apiPost<{ id: string }>("/projects", { name, query: (analysis.query || name).slice(0, 500), payload: savedSummary(analysis) });
}

type SavedItem = { id: string; name: string; query: string; created_at: string };
type SavedDetail = SavedItem & { payload?: ReturnType<typeof savedSummary> };

const when = (iso: string) => {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
};

export function SavedResearch() {
  const session = useResearchSession();
  const [items, setItems] = useState<SavedItem[] | null>(null);
  const [open, setOpen] = useState("");
  const [detail, setDetail] = useState<SavedDetail | null>(null);
  const [message, setMessage] = useState("");
  const [ok, setOk] = useState(true);
  const [needsSignIn, setNeedsSignIn] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!hasToken()) {
      setNeedsSignIn(true);
      setItems([]);
      return;
    }
    try {
      const result = await apiGet<{ projects: SavedItem[] }>("/projects");
      setItems(result.projects);
      setNeedsSignIn(false);
    } catch (exc) {
      const text = exc instanceof Error ? exc.message : "";
      if (/sign in is required/i.test(text)) {
        clearToken();
        setNeedsSignIn(true);
        setItems([]);
      } else {
        setOk(false);
        setMessage(text || "Could not load saved research.");
        setItems([]);
      }
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  async function saveCurrent() {
    if (!session.analysis) return;
    setBusy(true);
    setMessage("");
    try {
      await saveResearch(session.analysis);
      setOk(true);
      setMessage("Saved. It is listed below.");
      await load();
    } catch (exc) {
      setOk(false);
      setMessage(exc instanceof Error ? exc.message : "Save failed.");
    } finally {
      setBusy(false);
    }
  }
  async function show(id: string) {
    if (open === id) {
      setOpen("");
      setDetail(null);
      return;
    }
    setOpen(id);
    setDetail(null);
    try {
      setDetail(await apiGet<SavedDetail>(`/projects/${encodeURIComponent(id)}`));
    } catch (exc) {
      setOk(false);
      setMessage(exc instanceof Error ? exc.message : "Could not open this item.");
    }
  }
  async function remove(item: SavedItem) {
    if (!window.confirm(`Delete "${item.name}" from your saved research? This cannot be undone.`)) return;
    setBusy(true);
    try {
      await apiDelete(`/projects/${encodeURIComponent(item.id)}`);
      if (open === item.id) {
        setOpen("");
        setDetail(null);
      }
      setOk(true);
      setMessage("Deleted.");
      await load();
    } catch (exc) {
      setOk(false);
      setMessage(exc instanceof Error ? exc.message : "Delete failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-4">
      <h1 className="font-display text-3xl">Saved research</h1>
      <p className="max-w-3xl text-sm text-slate-400">
        Research you chose to keep on your account: the question, the counts, and the top targets with their evidence tier and PubMed links. It does not store the full abstracts.
      </p>
      {needsSignIn ? (
        <div className="rounded-2xl border border-line bg-panel p-5 text-sm">
          <p>Sign in to see and keep saved research.</p>
          <a className="mt-3 inline-block rounded-full bg-tide px-4 py-2 font-semibold text-on-accent" href="/account">Go to sign in</a>
        </div>
      ) : (
        <>
          {session.status === "ready" && session.analysis && (
            <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-line bg-panel p-4 text-sm">
              <span className="min-w-0 flex-1">Current research: <strong>{session.analysis.query}</strong></span>
              <button className={strong} disabled={busy} onClick={saveCurrent}>Save this research</button>
            </div>
          )}
          {session.status === "empty" && <p className="text-sm text-slate-400">Run a search in the Research workspace, then come back here to save it.</p>}
          <Notice text={message} ok={ok} />
          {items === null && <p className="text-sm text-slate-400">Loading saved research…</p>}
          {items && items.length === 0 && <p className="text-sm text-slate-400">Nothing saved yet.</p>}
          {(items || []).map((item) => (
            <article key={item.id} className="rounded-2xl border border-line bg-panel p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="font-display text-lg">{item.name}</h2>
                  <p className="text-xs text-slate-400">Saved {when(item.created_at)}</p>
                </div>
                <div className="flex gap-2 text-sm">
                  <button className={plain} aria-expanded={open === item.id} onClick={() => show(item.id)}>{open === item.id ? "Hide" : "View"}</button>
                  <button className="rounded-full border border-danger/60 px-4 py-2 text-danger hover:bg-danger/10 disabled:opacity-60" disabled={busy} onClick={() => remove(item)}>Delete</button>
                </div>
              </div>
              {open === item.id && (
                <div className="mt-4 space-y-3 border-t border-line pt-4 text-sm">
                  {!detail && <p className="text-slate-400">Opening…</p>}
                  {detail && (
                    <>
                      <p className="text-slate-300">Question: {detail.query}</p>
                      <p className="text-xs text-slate-400">
                        {detail.payload?.papers_found ?? "?"} papers retrieved · {detail.payload?.targets_found ?? "?"} targets found
                        {detail.payload?.retrieved_at ? ` · retrieved ${detail.payload.retrieved_at}` : ""}
                      </p>
                      {(detail.payload?.targets || []).length === 0 && <p className="text-slate-400">No targets were stored with this item.</p>}
                      {(detail.payload?.targets || []).map((row) => (
                        <div key={row.target} className="rounded-xl border border-line bg-field p-3">
                          <p className="font-medium">{row.rank ? `#${row.rank} ` : ""}{row.target}{row.score ? ` · literature score ${row.score}` : ""}</p>
                          <p className="text-xs text-slate-300">{row.tier_label || "Evidence tier not stored for this item."}</p>
                          {row.pmids.length > 0 && (
                            <p className="mt-1 text-xs">
                              {row.pmids.map((pmid) => {
                                const href = pubmedLink(pmid);
                                return href ? <a key={pmid} className="mr-3 underline" href={href} target="_blank" rel="noreferrer">PMID {pmid}</a> : <span key={pmid} className="mr-3">PMID {pmid}</span>;
                              })}
                            </p>
                          )}
                        </div>
                      ))}
                      <p className="text-xs text-slate-400">A literature signal, not clinical validity or treatment guidance. Run the question again for fresh results.</p>
                    </>
                  )}
                </div>
              )}
            </article>
          ))}
        </>
      )}
    </section>
  );
}

export function AccountPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [ok, setOk] = useState(true);
  const [busy, setBusy] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const [name, setName] = useState("");
  const [mode, setMode] = useState<"signin" | "register">("signin");
  const [me, setMe] = useState<{ email: string; verified: boolean; name?: string | null } | null>(null);
  const [checking, setChecking] = useState(true);
  const [showManage, setShowManage] = useState(false);
  const analysis = useStoredAnalysis();
  function notify(text: string, success: boolean) {
    setOk(success);
    setMessage(text);
  }
  // Ask the server who this browser is signed in as, so the page shows "signed in" instead of the form.
  const refresh = useCallback(async () => {
    if (!hasToken()) {
      setMe(null);
      setChecking(false);
      return;
    }
    try {
      setMe(await apiGet<{ email: string; verified: boolean; name?: string | null }>("/auth/me"));
    } catch (exc) {
      const text = exc instanceof Error ? exc.message : "";
      setMe(null);
      if (/sign in is required/i.test(text)) {
        clearToken();
        setOk(false);
        setMessage("Your sign-in has ended. Please sign in again.");
      } else {
        setOk(false);
        setMessage("Could not check your sign-in just now. Check your connection and refresh.");
      }
    } finally {
      setChecking(false);
    }
  }, []);
  useEffect(() => {
    if (!me) setShowManage(false);
  }, [me]);
  useEffect(() => {
    void refresh();
    window.addEventListener(AUTH_EVENT, refresh);
    return () => window.removeEventListener(AUTH_EVENT, refresh);
  }, [refresh]);
  async function submit() {
    const path = mode === "register" ? "/auth/register" : "/auth/login";
    if (mode === "register" && !accepted) {
      notify("Tick the box to accept the terms and privacy notice, then create the account.", false);
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const body = path === "/auth/register" ? { email, password, accept_terms: accepted, name: name.trim() || null } : { email, password };
      const result = await apiPost<{ token: string; email: string; name?: string | null; verification_sent?: boolean }>(path, body);
      saveToken(result.token);
      setPassword("");
      notify(result.verification_sent ? `Welcome, ${result.name || result.email}. Check your email to confirm the address.` : `Signed in as ${result.email}.`, true);
    } catch (exc) {
      notify(exc instanceof Error ? exc.message : "Authentication failed.", false);
    } finally {
      setBusy(false);
    }
  }
  async function saveProject() {
    if (!analysis?.query) {
      notify("There is no research to save yet. Run a search first.", false);
      return;
    }
    setBusy(true);
    try {
      await saveResearch(analysis);
      notify("Saved. Find it under Saved research in the left menu.", true);
    } catch (exc) {
      notify(exc instanceof Error ? exc.message : "Save failed.", false);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section>
      <h1 className="font-display text-3xl">Account</h1>
      <p className="mt-2 max-w-2xl text-sm text-slate-400">{me ? "Your account, plan and saved research." : "Sign in to save research, keep your plan and manage your data."}</p>
      <div className={`mt-6 grid items-start gap-6 ${me ? (showManage ? "w-full lg:grid-cols-2" : "w-full") : "max-w-xl"}`}>
        {checking ? (
          <Card title="Checking your sign-in" hint="One moment.">
            <Spinner />
          </Card>
        ) : me ? (
          <Card title="You are signed in" hint="You do not need to sign in again on this browser.">
            <div className={`grid gap-6 ${showManage ? "" : "lg:grid-cols-2"}`}>
              <div className="grid content-start gap-3">
                {me.name && <p className="font-display text-xl">Welcome, {me.name}</p>}
                <p className="text-sm">Signed in as <strong>{me.email}</strong></p>
                <p className={`inline-block w-fit rounded-full border px-3 py-1 text-xs ${me.verified ? "border-tide/50 bg-tide/10 text-fg" : "border-line text-slate-300"}`}>
                  {me.verified ? "Email confirmed" : "Email not confirmed yet"}
                </p>
                {!me.verified && <p className="text-xs text-slate-400">Open Manage account, choose Send email confirmation, then open the link in the email.</p>}
                <Notice text={message} ok={ok} />
              </div>
              <div className="grid content-start gap-3">
                <button className={plain} disabled={busy} onClick={saveProject}>Save this research</button>
                <button className={plain} aria-expanded={showManage} onClick={() => setShowManage((open) => !open)}>
                  {showManage ? "Hide account settings" : "Manage account"}
                </button>
                <button
                  className={strong}
                  disabled={busy}
                  onClick={() => {
                    clearToken();
                    setPassword("");
                    notify("You have been signed out of this browser.", true);
                  }}
                >
                  Sign out
                </button>
              </div>
            </div>
          </Card>
        ) : (
          <Card title="Sign in or create an account" hint="New here? Fill in the form and choose Create account.">
            <form
              className="grid gap-4"
              method="post"
              onSubmit={(event) => {
                event.preventDefault();
                void submit();
              }}
            >
              <div className="grid grid-cols-2 gap-1 rounded-full border border-line p-1 text-sm" role="tablist" aria-label="Sign in or create an account">
                {(["signin", "register"] as const).map((choice) => (
                  <button
                    key={choice}
                    type="button"
                    role="tab"
                    aria-selected={mode === choice}
                    onClick={() => {
                      setMode(choice);
                      setPassword("");
                      setName("");
                      setMessage("");
                    }}
                    className={`rounded-full px-3 py-1.5 ${mode === choice ? "bg-tide font-semibold text-on-accent" : "text-slate-400 hover:text-fg"}`}
                  >
                    {choice === "signin" ? "Sign in" : "Create account"}
                  </button>
                ))}
              </div>
              {mode === "register" && (
                <input type="text" autoComplete="name" maxLength={60} aria-label="Your name (optional)" value={name} onChange={(event) => setName(event.target.value)} className={field} placeholder="Your name (optional), shown after you sign in" />
              )}
              <input type="email" autoComplete="email" autoCapitalize="none" spellCheck={false} aria-label="Email" value={email} onChange={(event) => setEmail(event.target.value)} className={field} placeholder="Email" />
              <PasswordField
                value={password}
                onChange={setPassword}
                placeholder={mode === "register" ? "Choose a password, 10+ characters" : "Password"}
                autoComplete={mode === "register" ? "new-password" : "current-password"}
              />
              {mode === "register" && (
                <label className="flex items-start gap-2 text-xs text-slate-300">
                  <input type="checkbox" checked={accepted} onChange={(event) => setAccepted(event.target.checked)} className="mt-0.5" />
                  <span>I accept the <a className="underline" href="/legal/terms">terms</a> and have read the <a className="underline" href="/legal/privacy">privacy notice</a>.</span>
                </label>
            )}
            <button type="submit" disabled={busy} className={strong}>{busy ? <Spinner /> : mode === "register" ? "Create account" : "Sign in"}</button>
          </form>
          <Notice text={message} ok={ok} />
          <a className="text-xs underline hover:text-tide" href="/account/forgot">Forgot password?</a>
          </Card>
        )}
        {me && showManage && <ManageAccount />}
      </div>
      <p className="mt-6 text-sm"><a className="underline" href="/legal/privacy">Privacy</a> · <a className="underline" href="/legal/terms">Terms</a> · <a className="underline" href="/legal/refunds">Cancellation and refunds</a></p>
    </section>
  );
}

type Metrics = Record<string, unknown>;
const words = (key: string) => { const t = key.replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };

function MetricCard({ name, m }: { name: string; m: Record<string, unknown> }) {
  const measured = m.measured === true;
  const rate = typeof m.rate === "number" ? m.rate : null;
  const num = m.numerator ?? m.valid;
  const den = m.denominator ?? m.records;
  return (
    <div className="rounded-xl border border-line bg-panel p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{words(name)}</h3>
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${measured ? "bg-tide/15 text-tide" : "bg-fg/10 text-slate-400"}`}>
          {measured ? "Measured" : "Not measured"}
        </span>
      </div>
      {measured && rate !== null && (
        <>
          <p className="mt-3 font-display text-3xl">{Math.round(rate * 1000) / 10}%</p>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-fg/10"><div className="h-full rounded-full bg-tide" style={{ width: `${Math.min(100, Math.max(0, rate * 100))}%` }} /></div>
        </>
      )}
      {measured && num !== undefined && den !== undefined && <p className="mt-2 text-xs text-slate-400">{String(num)} of {String(den)}</p>}
      {!measured && typeof m.reason === "string" && <p className="mt-3 text-xs leading-5 text-slate-400">{m.reason}</p>}
    </div>
  );
}

export function QualityPage() {
  const [data, setData] = useState<Metrics | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    apiGet<Metrics>("/quality/metrics").then(setData).catch((exc: Error) => setError(exc.message));
  }, []);
  const entries = data ? Object.entries(data) : [];
  const metrics = entries.filter(([, v]) => v && typeof v === "object" && !Array.isArray(v));
  const counts = entries.filter(([, v]) => typeof v === "number" || typeof v === "boolean");
  const notes = entries.filter(([, v]) => Array.isArray(v));
  return (
    <section>
      <h1 className="font-display text-3xl">Validation metrics</h1>
      <p className="mt-2 max-w-3xl text-sm text-slate-400">Figures come from the labeled fixture when the API runs the measurement. Unlabeled precision and recall stay unmeasured.</p>
      {error && <p className="mt-4 text-sm text-danger">{error}</p>}
      {!data && !error && <p className="mt-4 text-sm text-slate-400">Measuring…</p>}
      {data && (
        <div className="mt-6 space-y-6">
          {counts.length > 0 && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {counts.map(([k, v]) => (
                <div key={k} className="rounded-xl border border-line bg-panel p-4">
                  <p className="text-xs text-slate-400">{words(k)}</p>
                  <p className="mt-1 font-display text-2xl">{typeof v === "boolean" ? (v ? "Yes" : "No") : String(v)}</p>
                </div>
              ))}
            </div>
          )}
          {metrics.length > 0 && (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {metrics.map(([k, v]) => <MetricCard key={k} name={k} m={v as Record<string, unknown>} />)}
            </div>
          )}
          {notes.map(([k, v]) => (
            <div key={k} className="rounded-xl border border-line bg-panel p-4">
              <h3 className="text-sm font-semibold">{words(k)}</h3>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-5 text-slate-300">{(v as unknown[]).map((n, i) => <li key={i}>{String(n)}</li>)}</ul>
            </div>
          ))}
          <details className="text-xs text-slate-400">
            <summary className="cursor-pointer">Show raw data</summary>
            <pre className="mt-2 overflow-auto rounded-xl border border-line bg-panel p-4">{JSON.stringify(data, null, 2)}</pre>
          </details>
        </div>
      )}
    </section>
  );
}
