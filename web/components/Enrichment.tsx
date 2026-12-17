"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import { SessionBanner, useResearchSession } from "@/lib/session";
import { ErrorNote, SignInNeeded, useSignedIn } from "@/components/ui";

type SourceInfo = { id: string; name: string; licence: string; url: string; enabled: boolean; disabled_reason: string };
type Result = {
  source: string; name: string; status: string; message?: string; attribution: string; url: string;
  total?: number; records: Array<Record<string, unknown>>;
};
type Enrichment = { genes: Record<string, Result[]>; limitations: string[] };
type Check = { status: string; checked: string[]; support: Array<{ source: string }>; note: string };

const field = "rounded-lg border border-line bg-panel px-3 py-2";
const strong = "rounded-full bg-tide px-4 py-2 text-sm font-semibold text-on-accent disabled:opacity-60";
const reason = (exc: unknown) => (exc instanceof Error ? exc.message : "The lookup failed.");

const VERDICTS: Record<string, string> = {
  corroborated: "A checked database also connects this drug with this gene.",
  not_found_in_checked_sources: "The checked databases hold no matching record. That is not evidence against the pairing.",
  not_checked: "No database could be checked.",
};

function show(value: unknown): React.ReactNode {
  if (typeof value === "string" && value.startsWith("https://")) {
    return <a className="underline" href={value} target="_blank" rel="noreferrer">open record</a>;
  }
  if (Array.isArray(value)) return value.map(String).join(", ");
  if (value && typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function EnrichmentExplorer() {
  const signedIn = useSignedIn();
  const session = useResearchSession();
  const [sources, setSources] = useState<SourceInfo[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [gene, setGene] = useState("");
  const [drug, setDrug] = useState("");
  const [data, setData] = useState<Enrichment | null>(null);
  const [check, setCheck] = useState<Check | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiGet<{ sources: SourceInfo[] }>("/sources")
      .then((body) => {
        setSources(body.sources);
        setChosen(body.sources.filter((item) => item.enabled).map((item) => item.id));
      })
      .catch((exc) => setError(reason(exc)));
  }, []);

  useEffect(() => {
    const first = session.analysis?.target_ranking?.[0]?.target;
    if (first) setGene((held) => held || first);
  }, [session.analysis]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (exc) {
      setError(reason(exc));
    } finally {
      setBusy(false);
    }
  }

  function lookup(event: FormEvent) {
    event.preventDefault();
    if (!chosen.length) {
      setError("Select at least one database.");
      return;
    }
    setData(null);
    run(async () => setData(await apiGet<Enrichment>(`/research/enrichment?genes=${encodeURIComponent(gene)}&sources=${chosen.join(",")}`)));
  }

  function corroborate(event: FormEvent) {
    event.preventDefault();
    setCheck(null);
    run(async () => setCheck(await apiGet<Check>(`/research/corroborate?gene=${encodeURIComponent(gene)}&drug=${encodeURIComponent(drug)}`)));
  }

  return (
    <section className="space-y-4">
      <h1 className="font-display text-3xl">Database enrichment</h1>
      <p className="max-w-3xl text-sm text-slate-400">
        Records are copied from each database for the gene you choose. Only openly licensed databases are used. DepMap stays off until the operator adds its data file.
      </p>
      {signedIn === false && <SignInNeeded what="Database enrichment needs an account." />}
      <fieldset className="grid gap-1 text-sm sm:grid-cols-2">
        {sources.map((item) => (
          <label key={item.id} className={item.enabled ? "" : "text-slate-500"}>
            <input
              type="checkbox"
              className="mr-2"
              disabled={!item.enabled}
              checked={chosen.includes(item.id)}
              onChange={(event) => setChosen(event.target.checked ? [...chosen, item.id] : chosen.filter((id) => id !== item.id))}
            />
            {item.name}
            <span className="block pl-6 text-xs text-slate-500">{item.enabled ? item.licence : item.disabled_reason}</span>
          </label>
        ))}
      </fieldset>
      <form onSubmit={lookup} className="flex flex-wrap gap-2">
        <input value={gene} onChange={(event) => setGene(event.target.value)} className={field} placeholder="Gene symbol, e.g. EGFR" />
        <button disabled={busy || !gene.trim()} className={strong}>{busy ? "Working…" : "Look up gene"}</button>
      </form>
      <form onSubmit={corroborate} className="flex flex-wrap gap-2">
        <input value={drug} onChange={(event) => setDrug(event.target.value)} className={field} placeholder="Drug, e.g. osimertinib" />
        <button disabled={busy || !gene.trim() || !drug.trim()} className={strong}>Check this drug against the gene</button>
      </form>
      {error && <ErrorNote text={error || ""} />}
      {check && (
        <p className="rounded-lg border border-line bg-panel p-3 text-sm">
          {VERDICTS[check.status] || check.status}
          {check.support.length > 0 && ` Supporting: ${check.support.map((item) => item.source).join(", ")}.`}
          {check.checked.length > 0 && ` Checked: ${check.checked.join(", ")}.`} {check.note}
        </p>
      )}
      {!data && <SessionBanner state={session} />}
      {data && Object.entries(data.genes).map(([symbol, results]) => (
        <div key={symbol} className="space-y-3">
          <h2 className="font-display text-xl">{symbol}</h2>
          {results.map((result) => (
            <details key={result.source} className="rounded-2xl border border-line bg-panel p-4" open={result.status === "ok"}>
              <summary className="cursor-pointer text-sm font-semibold">
                {result.name}: {result.status === "ok" ? `${result.records.length} of ${result.total ?? result.records.length} records` : result.status}
              </summary>
              {result.message && <p className="mt-2 text-sm text-slate-300">{result.message}</p>}
              <div className="mt-3 divide-y divide-line">
                {result.records.map((record, index) => (
                  <dl key={index} className="grid gap-x-4 gap-y-1 py-2 text-xs leading-5 sm:grid-cols-[repeat(auto-fill,minmax(14rem,1fr))]">
                    {Object.entries(record)
                      .filter(([, value]) => value !== null && value !== "" && !(Array.isArray(value) && value.length === 0))
                      .map(([key, value]) => (
                        <div key={key} className="min-w-0">
                          <dt className="text-[11px] uppercase tracking-wide text-slate-500">{key.replace(/_/g, " ")}</dt>
                          <dd className="break-words">{show(value)}</dd>
                        </div>
                      ))}
                  </dl>
                ))}
              </div>
              <p className="mt-2 text-xs text-slate-500">{result.attribution} <a className="underline" href={result.url} target="_blank" rel="noreferrer">Source</a></p>
            </details>
          ))}
        </div>
      ))}
      {data?.limitations.map((item) => <p key={item} className="text-xs text-slate-500">{item}</p>)}
    </section>
  );
}
