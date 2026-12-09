"""Parse terms that are literally present in the user's question."""

from __future__ import annotations

import re
from typing import Dict, List


_CANCERS = (
    "non-small-cell lung cancer",
    "non-small cell lung cancer",
    "small-cell lung cancer",
    "lung adenocarcinoma",
    "lung cancer",
    "triple-negative breast cancer",
    "breast cancer",
    "pancreatic cancer",
    "pancreatic ductal adenocarcinoma",
    "colorectal cancer",
    "prostate cancer",
    "ovarian cancer",
    "glioblastoma",
    "melanoma",
    "hepatocellular carcinoma",
    "gastric cancer",
    "renal cell carcinoma",
    "acute myeloid leukemia",
    "chronic myeloid leukemia",
)

# Disease abbreviations look like gene symbols but are not genes.
_CANCER_ABBREVIATIONS = ("NSCLC", "SCLC", "TNBC", "CRC", "AML", "CML", "HCC", "GBM", "PDAC", "RCC")
_NOT_GENES = set(_CANCER_ABBREVIATIONS) | {"DNA", "RNA", "TKI", "ICI", "PCR", "FDA", "NGS", "FISH", "IHC"}

_GENE = re.compile(r"\b([A-Z][A-Z0-9]{1,9}|[A-Z][a-z0-9]{1,9})\b")
_STOP = {
    "Identify", "Investigate", "Analyze", "Analyse", "Potential", "Therapeutic",
    "Targets", "Target", "Biomarkers", "Biomarker", "Associated", "Treatment",
    "Response", "Resistance", "Pathway", "Pathways", "Tumor", "Progression",
    "Role", "With", "From", "This", "That", "Cancer", "Mutant", "Mutation",
    "Mutations", "Amplification", "Inhibitors", "Inhibitor", "Relationship",
    "Between", "And",
}


def parse_research_question(question: str) -> Dict[str, object]:
    text = str(question or "").strip()
    remaining = text.casefold()
    cancers: List[str] = []
    # Longest first, so "non-small-cell" does not also report "small-cell".
    for phrase in sorted(_CANCERS, key=len, reverse=True):
        if phrase in remaining:
            cancers.append(phrase)
            remaining = remaining.replace(phrase, " ")

    tokens = _GENE.findall(text)
    cancers += [token for token in dict.fromkeys(tokens) if token in _CANCER_ABBREVIATIONS]
    genes = list(dict.fromkeys(
        match for match in tokens if match.isupper() and match not in _STOP and match not in _NOT_GENES
    ))
    return {
        "original_question": text,
        "cancer_terms_in_question": cancers,
        "gene_like_tokens_in_question": genes,
        "status": "parsed_from_question_text",
        "note": (
            "These terms were read from the question. "
            "They are not confirmed genes, biomarkers, or clinical findings "
            "until a retrieved record supports them."
        ),
    }
