export type ScorePresentation = {
  state?: "available" | "zero" | "unavailable" | string;
  value?: number | null;
  field?: string | null;
  display?: string;
  note?: string;
};

export type Finding = {
  pmid?: string;
  title?: string;
  abstract?: string;
  authors?: string[];
  doi?: string | null;
  journal?: string;
  publication_year?: string;
  pubmed_url?: string;
  targets?: string[];
  biomarkers?: string[];
  study_design?: string;
  abstract_only?: boolean;
  evidence_level?: string;
  evidence_reasons?: string[];
  evidence_gaps?: string[];
  score_presentation?: ScorePresentation;
};

export type EvidenceTier = {
  tier?: "strong" | "moderate" | "limited" | "preliminary" | "none" | string;
  label?: string;
  meaning?: string;
  reasons?: string[];
  caveats?: string[];
  sources?: Array<{ pmid?: string | null; year?: string | null; journal?: string | null; design?: string; title?: string; url?: string | null }>;
  sources_total?: number;
  review?: { status?: "reviewed" | "not_reviewed" | string; text?: string; note?: string };
};

export type TargetRow = {
  rank?: number;
  target?: string;
  supporting_papers?: number;
  ranking_score?: number;
  evidence_level?: string;
  evidence_confidence?: string;
  evidence_tier?: EvidenceTier;
  evidence_reasons?: string[];
  evidence_gaps?: Array<{ gap?: string } | string>;
  biomarkers?: string[];
  paper_ids?: string[];
  score_presentation?: ScorePresentation;
  total_score_presentation?: ScorePresentation;
};

export type Recommendation = {
  target?: string;
  therapy?: string;
  reason?: string;
  evidence_type?: string;
  evidence_status?: string;
  supporting_papers?: number;
  pmids?: string[];
  clinical_efficacy_established?: boolean;
  score_presentation?: ScorePresentation;
};

export type Analysis = {
  query?: string;
  retrieved_at?: string;
  methodology?: string;
  papers_found?: number;
  findings_extracted?: number;
  targets_found?: number;
  target_ranking?: TargetRow[];
  biomarkers?: Array<{ biomarker?: string; supporting_papers?: number; targets?: string[]; pmids?: string[] }>;
  recommendations?: Recommendation[];
  scored_findings?: Finding[];
  contradictory_evidence?: Array<{ pmid?: string; passage?: string; classification?: string; title?: string }>;
  query_interpretation?: {
    cancer_terms_in_question?: string[];
    gene_like_tokens_in_question?: string[];
    note?: string;
  };
  evidence_scope?: string;
  analysis?: { overall_evidence_score?: number; overall_evidence_level?: string };
};

export function scoreText(score?: ScorePresentation): string {
  if (!score || score.state === "unavailable" || !score.display) return "Evidence score unavailable";
  return score.display;
}

export function pubmedLink(pmid?: string, url?: string): string | null {
  const id = String(pmid || "").trim();
  if (!/^\d{1,9}$/.test(id)) return null;
  if (url && url.startsWith("https://pubmed.ncbi.nlm.nih.gov/") && url.includes(`/${id}`)) return url;
  return `https://pubmed.ncbi.nlm.nih.gov/${id}/`;
}
