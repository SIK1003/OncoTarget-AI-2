"""Build a report from an existing pipeline result. No new scientific claims."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from typing import Any, Dict, List


METHODOLOGY = (
    "PubMed records are retrieved with NCBI E-utilities using the submitted query. "
    "The repository extractor pulls targets, biomarkers, and explicit drug-target "
    "wording from titles and abstracts. Scores are produced by backend.scoring "
    "without a separate display-time formula. Study-design caps in that module "
    "remain in force. Targets are ordered by an average score shrunk toward a low "
    "prior, so many weak papers do not outrank fewer strong ones. Only abstract text is available unless a source record says otherwise. "
    "Missing scores stay missing. Structures and pathways are not embedded unless "
    "their own validated payloads are supplied."
)


def _as_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


UNVERIFIED_TITLE = "UNVERIFIED CONTENT - NOT AN ONCOTARGET AI REPORT"
UNVERIFIED_NOTE = (
    "The content below was submitted by a client. The server could not confirm that it "
    "produced it, so none of it should be attributed to OncoTarget AI."
)


def _lines_from_result(result: Dict[str, Any], verified: bool = True) -> List[str]:
    if not verified:
        result = {**result, "methodology": "Unknown. This content was not verified."}
    lines = [
        "OncoTarget AI research report" if verified else UNVERIFIED_TITLE,
        *([] if verified else [UNVERIFIED_NOTE]),
        f"Retrieval timestamp: {result.get('retrieved_at') or datetime.now(timezone.utc).isoformat()}",
        f"Research question: {result.get('query') or ''}",
        "",
        "Methodology",
        result.get("methodology") or METHODOLOGY,
        "",
        "Scope",
        "Research support only. This report is not a clinical decision, diagnosis, or treatment recommendation.",
        "Findings drawn from abstracts are marked abstract-level and are not full-text evidence.",
        "",
        "Corpus",
        f"Papers retrieved: {result.get('papers_found')}",
        f"Findings extracted: {result.get('findings_extracted')}",
        f"Overall evidence score field: {_as_dict(result.get('analysis')).get('overall_evidence_score')}",
        f"Overall evidence level: {_as_dict(result.get('analysis')).get('overall_evidence_level')}",
        "",
        "Target ranking",
    ]
    ranking = result.get("target_ranking") or []
    if not ranking:
        lines.append("No ranked targets were returned.")
    for target in ranking:
        if not isinstance(target, dict):
            continue
        presentation = target.get("score_presentation") or {}
        lines.append(
            f"{target.get('rank')}. {target.get('target')} | "
            f"ranking={target.get('ranking_score', 'unavailable')} | "
            f"papers={target.get('supporting_papers')} | "
            f"average={presentation.get('display')} | "
            f"level={target.get('evidence_level')} | "
            f"confidence={target.get('evidence_confidence')}"
        )
        note = presentation.get("note")
        if note:
            lines.append(f"   Score note: {note}")
        tier = target.get("evidence_tier") or {}
        if tier.get("label"):
            lines.append(f"   Evidence tier: {tier['label']}. {(tier.get('review') or {}).get('text', '')}".rstrip())
            for caveat in (tier.get("caveats") or [])[:3]:
                lines.append(f"   - {caveat}")
        gaps = target.get("evidence_gaps") or []
        if gaps:
            rendered = []
            for gap in gaps[:5]:
                rendered.append(gap.get("gap") if isinstance(gap, dict) else str(gap))
            lines.append("   Gaps: " + "; ".join(rendered))

    lines.extend(["", "Therapeutic hypotheses"])
    recommendations = result.get("recommendations") or []
    if not recommendations:
        lines.append("No explicit therapeutic hypothesis was returned by the recommender.")
    for item in recommendations:
        if not isinstance(item, dict):
            continue
        presentation = item.get("score_presentation") or {}
        lines.append(
            f"- {item.get('target')} / {item.get('therapy')} | "
            f"papers={item.get('supporting_papers')} | score={presentation.get('display')}"
        )
        lines.append(f"  Status: {item.get('evidence_status') or item.get('evidence_type')}")
        lines.append("  Clinical efficacy established: false")
        pmids = item.get("pmids") or []
        if pmids:
            lines.append("  PMIDs: " + ", ".join(str(pmid) for pmid in pmids))

    lines.extend(["", "Contradictory or negative wording"])
    contradictions = result.get("contradictory_evidence") or []
    if not contradictions:
        lines.append("No negative cue was detected in the retrieved abstracts. This is not proof of consistency.")
    for row in contradictions[:12]:
        if isinstance(row, dict):
            lines.append(f"- PMID {row.get('pmid')}: {row.get('passage')}")
            lines.append(f"  {row.get('classification')}")

    lines.extend(["", "References"])
    seen = set()
    for finding in result.get("scored_findings") or []:
        if not isinstance(finding, dict):
            continue
        pmid = str(finding.get("pmid") or "").strip()
        if not pmid or pmid in seen:
            continue
        seen.add(pmid)
        authors = finding.get("authors") if isinstance(finding.get("authors"), list) else []
        author_text = ", ".join(str(author) for author in authors[:8])
        lines.append(
            f"PMID {pmid}. {finding.get('title') or 'Untitled'}. "
            f"{author_text}. {finding.get('publication_year') or 'Year not recorded'}. "
            f"{finding.get('pubmed_url') or ''}"
        )
        if finding.get("abstract_only", True):
            lines.append("  Abstract-level record. Full text was not retrieved.")
    if not seen:
        lines.append("No PMID-backed references were present in the pipeline result.")

    lines.extend(["", "Limitations", "Scores are reproducible from the stored inputs only to the extent those inputs are retained.", "Identifier normalization outside the extractor alias list is not claimed.", "Payment, team, and structure modules are separate from this report body."])
    return lines


def render_report_text(result: Dict[str, Any], verified: bool = True) -> str:
    return "\n".join(_lines_from_result(result, verified))


def render_report_html(result: Dict[str, Any], verified: bool = True) -> str:
    body = "".join(
        f"<p>{escape(line) if line else '&nbsp;'}</p>" for line in _lines_from_result(result, verified))
    title = "OncoTarget AI report" if verified else "Unverified content"
    return (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{title}</title>"
        "<style>body{font-family:Georgia,serif;background:#0e1726;color:#e8eef7;padding:32px;line-height:1.45}"
        "p{margin:0 0 8px}</style></head><body>"
        f"{body}</body></html>"
    )


def render_report_pdf(result: Dict[str, Any], verified: bool = True) -> bytes:
    """Small text PDF. No external renderer and no content beyond the report lines."""
    wrapped: List[str] = []
    for line in _lines_from_result(result, verified):
        text = line.replace("\t", " ")
        while len(text) > 95:
            wrapped.append(text[:95])
            text = text[95:]
        wrapped.append(text)
    if not wrapped:
        wrapped = ["OncoTarget AI report"]

    pages: List[List[str]] = [[]]
    page_lines = 0
    for line in wrapped:
        if page_lines >= 48:
            pages.append([])
            page_lines = 0
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if page_lines == 0:
            pages[-1].append("BT /F1 10 Tf 50 780 Td 14 TL")
        pages[-1].append(f"({safe}) Tj T*")
        page_lines += 1
    for page in pages:
        page.append("ET")
    return _simple_pdf(pages)


def _simple_pdf(pages: List[List[str]]) -> bytes:
    # pages contain content operators already, but the previous function built them
    # as strings. Rebuild from those operator lists.
    contents = []
    for commands in pages:
        text = "\n".join(commands) + "\n"
        contents.append(text.encode("cp1252", errors="replace"))

    objects: List[bytes] = [b""]
    def add(blob: bytes) -> int:
        objects.append(blob)
        return len(objects) - 1

    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    content_ids = []
    for blob in contents:
        content_ids.append(add(f"<< /Length {len(blob)} >>\nstream\n".encode("latin-1") + blob + b"\nendstream"))
    page_ids = []
    for content_id in content_ids:
        page_ids.append(
            add(
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font} 0 R >> >> >>"
                ).encode("latin-1")
            )
        )
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    # Parent is object 2 only if we insert it at index 2. Assign explicitly.
    pages_id = add(f"<< /Type /Pages /Count {len(page_ids)} /Kids [{kids}] >>".encode("latin-1"))
    # Fix parent references now that pages object id is known.
    for index, pid in enumerate(page_ids):
        objects[pid] = (
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_ids[index]} 0 R /Resources << /Font << /F1 {font} 0 R >> >> >>"
        ).encode("latin-1")
    catalog = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("latin-1"))

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, blob in enumerate(objects[1:], start=1):
        offsets.append(len(out))
        out.extend(f"{number} 0 obj\n".encode("latin-1"))
        out.extend(blob)
        out.extend(b"\nendobj\n")
    xref = len(out)
    out.extend(f"xref\n0 {len(objects)}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer<< /Size {len(objects)} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF".encode("latin-1")
    )
    return bytes(out)
