"""
OncoTarget AI
Biomedical Knowledge Layer

Purpose:
    Convert literature-derived findings into normalized biomedical
    entities and evidence relationships.

This module is intentionally deterministic and transparent.
It does NOT make clinical decisions.

Entity types:
    - Disease
    - Target
    - Biomarker
    - Mechanism
    - Therapy
    - Resistance
    - Evidence

Relationship examples:

    Disease -> ASSOCIATED_WITH -> Target
    Target -> HAS_BIOMARKER -> Biomarker
    Target -> HAS_MECHANISM -> Mechanism
    Target -> ASSOCIATED_WITH_THERAPY -> Therapy
    Target -> HAS_RESISTANCE_MECHANISM -> Resistance
    Entity -> SUPPORTED_BY -> Evidence
    Evidence -> SOURCED_FROM -> Paper
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Any, Dict, List, Optional
import re


# ============================================================
# NORMALIZATION DICTIONARIES
# ============================================================

TARGET_ALIASES: Dict[str, List[str]] = {
    "EGFR": [
        "EGFR",
        "epidermal growth factor receptor",
        "EGFR gene",
    ],
    "KRAS": [
        "KRAS",
        "KRAS gene",
        "K-RAS",
    ],
    "TP53": [
        "TP53",
        "p53",
        "tumor protein p53",
    ],
    "HER2": [
        "HER2",
        "HER-2",
        "ERBB2",
        "erb-b2 receptor tyrosine kinase 2",
    ],
    "ALK": [
        "ALK",
        "anaplastic lymphoma kinase",
    ],
    "MET": [
        "MET",
        "MET gene",
        "MET receptor",
        "c-MET",
    ],
    "ROS1": [
        "ROS1",
        "ROS-1",
    ],
    "RET": [
        "RET",
        "RET gene",
        "rearranged during transfection",
    ],
    "BRAF": [
        "BRAF",
        "BRAF gene",
    ],
}


BIOMARKER_PATTERNS = [
    # EGFR variants
    (
        "EGFR L858R",
        r"\bEGFR\s+(?:mutation\s+)?L858R\b"
        r"|\bL858R\s+(?:EGFR\s+)?mutation\b"
        r"|\bEGFR[-\s]?L858R\b",
    ),
    (
        "EGFR T790M",
        r"\bEGFR\s+(?:mutation\s+)?T790M\b"
        r"|\bT790M\s+(?:EGFR\s+)?mutation\b"
        r"|\bEGFR[-\s]?T790M\b",
    ),
    (
        "EGFR C797S",
        r"\bEGFR\s+(?:mutation\s+)?C797S\b"
        r"|\bC797S\s+(?:EGFR\s+)?mutation\b"
        r"|\bEGFR[-\s]?C797S\b",
    ),
    (
        "EGFR E709K",
        r"\bEGFR\s+(?:mutation\s+)?E709K\b"
        r"|\bE709K\s+(?:EGFR\s+)?mutation\b",
    ),

    # EGFR structural / molecular biomarkers
    (
        "EGFR exon 19 deletion",
        r"\bEGFR\b.{0,30}\bexon\s*19\b.{0,30}\bdelet",
    ),

    # KRAS
    (
        "KRAS G12C",
        r"\bKRAS\s+(?:mutation\s+)?G12C\b"
        r"|\bG12C\s+(?:KRAS\s+)?mutation\b",
    ),

    # BRAF
    (
        "BRAF V600E",
        r"\bBRAF\s+(?:mutation\s+)?V600E\b"
        r"|\bV600E\s+(?:BRAF\s+)?mutation\b",
    ),

    # MET
    (
        "MET exon 14 skipping",
        r"\bMET\b.{0,30}\bexon\s*14\b.{0,30}(?:skip|skipping)",
    ),

    # HER2
    (
        "HER2 amplification",
        r"\b(?:HER2|HER-2|ERBB2)\b.{0,30}\bamplif",
    ),

    # ALK
    (
        "ALK fusion",
        r"\bALK\b.{0,30}\bfusion\b"
        r"|\bfusion\b.{0,30}\bALK\b",
    ),

    # ROS1
    (
        "ROS1 rearrangement",
        r"\bROS1\b.{0,30}\brearrang",
    ),

    # RET
    (
        "RET fusion",
        r"\bRET\b.{0,30}\bfusion\b"
        r"|\bfusion\b.{0,30}\bRET\b",
    ),

    # Generic but biologically meaningful measurements
    (
        "Variant allele fraction",
        r"\bvariant\s+allele\s+fraction\b"
        r"|\bVAF\b",
    ),
]


MECHANISM_TERMS = {
    "EGFR signaling": [
        "EGFR signaling",
        "EGFR signalling",
    ],
    "MAPK signaling": [
        "MAPK",
        "RAS-MAPK",
        "MAPK signaling",
        "MAPK signalling",
    ],
    "PI3K-AKT signaling": [
        "PI3K",
        "PI3K-AKT",
        "AKT signaling",
        "AKT signalling",
    ],
    "DNA damage response": [
        "DNA damage response",
        "DNA repair",
    ],
    "cell proliferation": [
        "cell proliferation",
        "tumor proliferation",
        "tumour proliferation",
    ],
    "apoptosis": [
        "apoptosis",
        "programmed cell death",
    ],
}


THERAPY_TERMS = {
    "EGFR TKI": [
        "EGFR-TKI",
        "EGFR TKI",
        "EGFR tyrosine kinase inhibitor",
        "EGFR tyrosine kinase inhibitors",
    ],
    "TKI": [
        "tyrosine kinase inhibitor",
        "tyrosine kinase inhibitors",
        "TKI",
        "TKIs",
    ],
    "immunotherapy": [
        "immunotherapy",
        "immune checkpoint inhibitor",
        "immune checkpoint inhibitors",
    ],
    "chemotherapy": [
        "chemotherapy",
        "cytotoxic chemotherapy",
    ],
}


RESISTANCE_TERMS = {
    "acquired resistance": [
        "acquired resistance",
    ],
    "primary resistance": [
        "primary resistance",
    ],
    "EGFR-TKI resistance": [
        "EGFR-TKI resistance",
        "EGFR TKI resistance",
    ],
    "treatment resistance": [
        "treatment resistance",
        "therapy resistance",
    ],
}


# ============================================================
# DATA MODELS
# ============================================================

@dataclass
class BiomedicalEntity:
    """
    Normalized biomedical entity.
    """

    entity_id: str
    entity_type: str
    canonical_name: str
    aliases: List[str] = field(default_factory=list)
    source_text: List[str] = field(default_factory=list)


@dataclass
class EvidenceRecord:
    """
    Evidence attached to an entity or relationship.
    """

    evidence_id: str
    pmid: str
    title: str
    entity_id: str
    evidence_type: str
    score: float = 0.0
    snippets: List[str] = field(default_factory=list)


@dataclass
class KnowledgeRelationship:
    """
    Relationship between two biomedical entities.
    """

    relationship_id: str
    subject_id: str
    predicate: str
    object_id: str
    evidence_ids: List[str] = field(default_factory=list)


# ============================================================
# UTILITY FUNCTIONS
# ============================================================

def _normalize_text(value: Any) -> str:
    """
    Safely normalize text for extraction.
    """

    if value is None:
        return ""

    return str(value).strip()


def _contains_phrase(text: str, phrase: str) -> bool:
    """
    Case-insensitive phrase matching.
    """

    return re.search(
        rf"\b{re.escape(phrase)}\b",
        text,
        flags=re.IGNORECASE,
    ) is not None


def _entity_id(entity_type: str, canonical_name: str) -> str:
    """
    Stable deterministic entity identifier.
    """

    normalized = re.sub(
        r"[^a-z0-9]+",
        "_",
        canonical_name.lower(),
    ).strip("_")

    return f"{entity_type.lower()}:{normalized}"


def _relationship_id(
    subject_id: str,
    predicate: str,
    object_id: str,
) -> str:
    """
    Stable relationship identifier.
    """

    raw = f"{subject_id}|{predicate}|{object_id}"

    normalized = re.sub(
        r"[^a-zA-Z0-9|:_-]+",
        "_",
        raw,
    )

    return f"rel:{normalized}"


# ============================================================
# TARGET EXTRACTION
# ============================================================

def extract_targets(text: str) -> List[BiomedicalEntity]:
    """
    Extract normalized molecular targets from literature text.
    """

    text = _normalize_text(text)

    entities: List[BiomedicalEntity] = []

    for canonical_name, aliases in TARGET_ALIASES.items():

        matched_aliases = []

        for alias in aliases:

            if _contains_phrase(text, alias):
                matched_aliases.append(alias)

        if matched_aliases:

            entity = BiomedicalEntity(
                entity_id=_entity_id(
                    "Target",
                    canonical_name,
                ),
                entity_type="Target",
                canonical_name=canonical_name,
                aliases=aliases,
                source_text=matched_aliases,
            )

            entities.append(entity)

    return entities


# ============================================================
# BIOMARKER EXTRACTION
# ============================================================

def extract_biomarkers(text: str) -> List[BiomedicalEntity]:
    """
    Extract normalized molecular biomarkers.

    The patterns intentionally require molecular context to reduce
    false positives from generic words such as "mutation".
    """

    text = _normalize_text(text)

    entities: List[BiomedicalEntity] = []

    for canonical_name, pattern in BIOMARKER_PATTERNS:

        matches = list(
            re.finditer(
                pattern,
                text,
                flags=re.IGNORECASE,
            )
        )

        if not matches:
            continue

        snippets = []

        for match in matches[:5]:

            start = max(0, match.start() - 80)
            end = min(len(text), match.end() + 120)

            snippet = text[start:end].strip()

            if snippet:
                snippets.append(snippet)

        entity = BiomedicalEntity(
            entity_id=_entity_id(
                "Biomarker",
                canonical_name,
            ),
            entity_type="Biomarker",
            canonical_name=canonical_name,
            aliases=[canonical_name],
            source_text=snippets,
        )

        entities.append(entity)

    return entities


# ============================================================
# MECHANISM EXTRACTION
# ============================================================

def extract_mechanisms(text: str) -> List[BiomedicalEntity]:
    """
    Extract mechanistic concepts.
    """

    text = _normalize_text(text)

    entities: List[BiomedicalEntity] = []

    for canonical_name, aliases in MECHANISM_TERMS.items():

        matched = [
            alias
            for alias in aliases
            if _contains_phrase(text, alias)
        ]

        if not matched:
            continue

        entities.append(
            BiomedicalEntity(
                entity_id=_entity_id(
                    "Mechanism",
                    canonical_name,
                ),
                entity_type="Mechanism",
                canonical_name=canonical_name,
                aliases=aliases,
                source_text=matched,
            )
        )

    return entities


# ============================================================
# THERAPY EXTRACTION
# ============================================================

def extract_therapies(text: str) -> List[BiomedicalEntity]:
    """
    Extract therapeutic classes or intervention concepts.
    """

    text = _normalize_text(text)

    entities: List[BiomedicalEntity] = []

    for canonical_name, aliases in THERAPY_TERMS.items():

        matched = [
            alias
            for alias in aliases
            if _contains_phrase(text, alias)
        ]

        if not matched:
            continue

        entities.append(
            BiomedicalEntity(
                entity_id=_entity_id(
                    "Therapy",
                    canonical_name,
                ),
                entity_type="Therapy",
                canonical_name=canonical_name,
                aliases=aliases,
                source_text=matched,
            )
        )

    return entities


# ============================================================
# RESISTANCE EXTRACTION
# ============================================================

def extract_resistance(text: str) -> List[BiomedicalEntity]:
    """
    Extract treatment resistance concepts.
    """

    text = _normalize_text(text)

    entities: List[BiomedicalEntity] = []

    for canonical_name, aliases in RESISTANCE_TERMS.items():

        matched = [
            alias
            for alias in aliases
            if _contains_phrase(text, alias)
        ]

        if not matched:
            continue

        entities.append(
            BiomedicalEntity(
                entity_id=_entity_id(
                    "Resistance",
                    canonical_name,
                ),
                entity_type="Resistance",
                canonical_name=canonical_name,
                aliases=aliases,
                source_text=matched,
            )
        )

    return entities


# ============================================================
# DISEASE DETECTION
# ============================================================

def extract_disease(query: str, text: str = "") -> Optional[BiomedicalEntity]:
    """
    Create a disease entity from the research query.

    This deliberately keeps disease normalization conservative.
    """

    query = _normalize_text(query)
    text = _normalize_text(text)

    combined = f"{query} {text}".lower()

    known_diseases = {
        "lung adenocarcinoma": [
            "lung adenocarcinoma",
            "lung adenocarcinomas",
        ],
        "non-small cell lung cancer": [
            "non-small cell lung cancer",
            "non small cell lung cancer",
            "NSCLC",
        ],
        "breast cancer": [
            "breast cancer",
        ],
        "colorectal cancer": [
            "colorectal cancer",
        ],
        "pancreatic cancer": [
            "pancreatic cancer",
        ],
        "melanoma": [
            "melanoma",
        ],
        "glioblastoma": [
            "glioblastoma",
            "glioblastoma multiforme",
        ],
    }

    for canonical_name, aliases in known_diseases.items():

        if any(
            _contains_phrase(combined, alias)
            for alias in aliases
        ):

            return BiomedicalEntity(
                entity_id=_entity_id(
                    "Disease",
                    canonical_name,
                ),
                entity_type="Disease",
                canonical_name=canonical_name,
                aliases=aliases,
                source_text=[
                    alias
                    for alias in aliases
                    if _contains_phrase(combined, alias)
                ],
            )

    return None


# ============================================================
# PAPER → KNOWLEDGE EXTRACTION
# ============================================================

def build_paper_knowledge(
    paper: Dict[str, Any],
    query: str = "",
    evidence_score: float = 0.0,
) -> Dict[str, Any]:
    """
    Convert one literature record into structured knowledge.

    Returns entities, relationships and evidence records.
    """

    pmid = _normalize_text(paper.get("pmid"))
    title = _normalize_text(paper.get("title"))
    abstract = _normalize_text(paper.get("abstract"))

    combined_text = f"{title}. {abstract}"

    entities: List[BiomedicalEntity] = []
    evidence: List[EvidenceRecord] = []
    relationships: List[KnowledgeRelationship] = []

    # --------------------------------------------------------
    # Extract entities
    # --------------------------------------------------------

    targets = extract_targets(combined_text)
    biomarkers = extract_biomarkers(combined_text)
    mechanisms = extract_mechanisms(combined_text)
    therapies = extract_therapies(combined_text)
    resistance = extract_resistance(combined_text)

    disease = extract_disease(
        query=query,
        text=combined_text,
    )

    if disease:
        entities.append(disease)

    entities.extend(targets)
    entities.extend(biomarkers)
    entities.extend(mechanisms)
    entities.extend(therapies)
    entities.extend(resistance)

    # --------------------------------------------------------
    # Deduplicate entities
    # --------------------------------------------------------

    unique_entities: Dict[str, BiomedicalEntity] = {}

    for entity in entities:

        if entity.entity_id not in unique_entities:

            unique_entities[entity.entity_id] = entity

        else:

            existing = unique_entities[entity.entity_id]

            existing.source_text = list(
                dict.fromkeys(
                    existing.source_text
                    + entity.source_text
                )
            )

    entities = list(unique_entities.values())

    # --------------------------------------------------------
    # Evidence
    # --------------------------------------------------------

    evidence_counter = 0

    for entity in entities:

        evidence_counter += 1

        evidence_id = (
            f"evidence:{pmid}:{evidence_counter}"
        )

        snippets = entity.source_text[:5]

        evidence.append(
            EvidenceRecord(
                evidence_id=evidence_id,
                pmid=pmid,
                title=title,
                entity_id=entity.entity_id,
                evidence_type=entity.entity_type,
                score=float(evidence_score or 0.0),
                snippets=snippets,
            )
        )

    # --------------------------------------------------------
    # Relationships
    # --------------------------------------------------------

    target_entities = [
        e for e in entities
        if e.entity_type == "Target"
    ]

    biomarker_entities = [
        e for e in entities
        if e.entity_type == "Biomarker"
    ]

    mechanism_entities = [
        e for e in entities
        if e.entity_type == "Mechanism"
    ]

    therapy_entities = [
        e for e in entities
        if e.entity_type == "Therapy"
    ]

    resistance_entities = [
        e for e in entities
        if e.entity_type == "Resistance"
    ]

    # Disease -> Target
    if disease:

        for target in target_entities:

            relationships.append(
                KnowledgeRelationship(
                    relationship_id=_relationship_id(
                        disease.entity_id,
                        "ASSOCIATED_WITH",
                        target.entity_id,
                    ),
                    subject_id=disease.entity_id,
                    predicate="ASSOCIATED_WITH",
                    object_id=target.entity_id,
                    evidence_ids=[
                        ev.evidence_id
                        for ev in evidence
                        if ev.entity_id == target.entity_id
                    ],
                )
            )

    # Target -> Biomarker
    for target in target_entities:

        for biomarker in biomarker_entities:

            relationships.append(
                KnowledgeRelationship(
                    relationship_id=_relationship_id(
                        target.entity_id,
                        "HAS_BIOMARKER",
                        biomarker.entity_id,
                    ),
                    subject_id=target.entity_id,
                    predicate="HAS_BIOMARKER",
                    object_id=biomarker.entity_id,
                    evidence_ids=[
                        ev.evidence_id
                        for ev in evidence
                        if ev.entity_id == biomarker.entity_id
                    ],
                )
            )

    # Target -> Mechanism
    for target in target_entities:

        for mechanism in mechanism_entities:

            relationships.append(
                KnowledgeRelationship(
                    relationship_id=_relationship_id(
                        target.entity_id,
                        "HAS_MECHANISM",
                        mechanism.entity_id,
                    ),
                    subject_id=target.entity_id,
                    predicate="HAS_MECHANISM",
                    object_id=mechanism.entity_id,
                    evidence_ids=[
                        ev.evidence_id
                        for ev in evidence
                        if ev.entity_id == mechanism.entity_id
                    ],
                )
            )

    # Target -> Therapy
    for target in target_entities:

        for therapy in therapy_entities:

            relationships.append(
                KnowledgeRelationship(
                    relationship_id=_relationship_id(
                        target.entity_id,
                        "ASSOCIATED_WITH_THERAPY",
                        therapy.entity_id,
                    ),
                    subject_id=target.entity_id,
                    predicate="ASSOCIATED_WITH_THERAPY",
                    object_id=therapy.entity_id,
                    evidence_ids=[
                        ev.evidence_id
                        for ev in evidence
                        if ev.entity_id == therapy.entity_id
                    ],
                )
            )

    # Target -> Resistance
    for target in target_entities:

        for resistance_item in resistance_entities:

            relationships.append(
                KnowledgeRelationship(
                    relationship_id=_relationship_id(
                        target.entity_id,
                        "HAS_RESISTANCE_MECHANISM",
                        resistance_item.entity_id,
                    ),
                    subject_id=target.entity_id,
                    predicate="HAS_RESISTANCE_MECHANISM",
                    object_id=resistance_item.entity_id,
                    evidence_ids=[
                        ev.evidence_id
                        for ev in evidence
                        if ev.entity_id == resistance_item.entity_id
                    ],
                )
            )

    return {
        "paper": {
            "pmid": pmid,
            "title": title,
        },
        "entities": [
            asdict(entity)
            for entity in entities
        ],
        "evidence": [
            asdict(item)
            for item in evidence
        ],
        "relationships": [
            asdict(item)
            for item in relationships
        ],
    }


# ============================================================
# MULTI-PAPER KNOWLEDGE GRAPH
# ============================================================

def build_knowledge_graph(
    papers: List[Dict[str, Any]],
    query: str = "",
    scores: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """
    Build an aggregated knowledge graph from multiple papers.
    """

    scores = scores or []

    all_entities: Dict[str, Dict[str, Any]] = {}
    all_evidence: Dict[str, Dict[str, Any]] = {}
    all_relationships: Dict[str, Dict[str, Any]] = {}

    for index, paper in enumerate(papers):

        score = (
            scores[index]
            if index < len(scores)
            else 0.0
        )

        paper_graph = build_paper_knowledge(
            paper=paper,
            query=query,
            evidence_score=score,
        )

        for entity in paper_graph["entities"]:

            entity_id = entity["entity_id"]

            if entity_id not in all_entities:

                all_entities[entity_id] = entity

            else:

                existing = all_entities[entity_id]

                existing["source_text"] = list(
                    dict.fromkeys(
                        existing.get("source_text", [])
                        + entity.get("source_text", [])
                    )
                )

        for item in paper_graph["evidence"]:

            all_evidence[
                item["evidence_id"]
            ] = item

        for relationship in paper_graph["relationships"]:

            relationship_id = relationship[
                "relationship_id"
            ]

            if relationship_id not in all_relationships:

                all_relationships[
                    relationship_id
                ] = relationship

            else:

                existing = all_relationships[
                    relationship_id
                ]

                existing["evidence_ids"] = list(
                    dict.fromkeys(
                        existing.get("evidence_ids", [])
                        + relationship.get(
                            "evidence_ids",
                            [],
                        )
                    )
                )

    # --------------------------------------------------------
    # Aggregate entity support
    # --------------------------------------------------------

    entity_support = {}

    for evidence in all_evidence.values():

        entity_id = evidence["entity_id"]

        entity_support.setdefault(
            entity_id,
            {
                "supporting_papers": set(),
                "evidence_scores": [],
            },
        )

        entity_support[
            entity_id
        ]["supporting_papers"].add(
            evidence["pmid"]
        )

        entity_support[
            entity_id
        ]["evidence_scores"].append(
            float(evidence.get("score", 0.0))
        )

    entity_summary = []

    for entity in all_entities.values():

        stats = entity_support.get(
            entity["entity_id"],
            {
                "supporting_papers": set(),
                "evidence_scores": [],
            },
        )

        scores_for_entity = stats[
            "evidence_scores"
        ]

        total_score = sum(scores_for_entity)

        average_score = (
            total_score / len(scores_for_entity)
            if scores_for_entity
            else 0.0
        )

        entity_summary.append(
            {
                **entity,
                "supporting_papers": len(
                    stats["supporting_papers"]
                ),
                "total_evidence_score": round(
                    total_score,
                    2,
                ),
                "average_evidence_score": round(
                    average_score,
                    2,
                ),
            }
        )

    return {
        "query": query,
        "entities": entity_summary,
        "evidence": list(
            all_evidence.values()
        ),
        "relationships": list(
            all_relationships.values()
        ),
        "stats": {
            "entities": len(all_entities),
            "evidence": len(all_evidence),
            "relationships": len(all_relationships),
            "targets": sum(
                1
                for e in all_entities.values()
                if e["entity_type"] == "Target"
            ),
            "biomarkers": sum(
                1
                for e in all_entities.values()
                if e["entity_type"] == "Biomarker"
            ),
            "mechanisms": sum(
                1
                for e in all_entities.values()
                if e["entity_type"] == "Mechanism"
            ),
            "therapies": sum(
                1
                for e in all_entities.values()
                if e["entity_type"] == "Therapy"
            ),
            "resistance_mechanisms": sum(
                1
                for e in all_entities.values()
                if e["entity_type"] == "Resistance"
            ),
        },
    }


# ============================================================
# CONVENIENCE API
# ============================================================

def extract_biomedical_knowledge(
    papers: List[Dict[str, Any]],
    query: str = "",
    scores: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """
    Public API for the rest of OncoTarget AI.
    """

    return build_knowledge_graph(
        papers=papers,
        query=query,
        scores=scores,
    )


# ============================================================
# LOCAL TEST
# ============================================================

if __name__ == "__main__":

    sample_papers = [
        {
            "pmid": "TEST001",
            "title": (
                "EGFR L858R and T790M mutations "
                "in lung adenocarcinoma"
            ),
            "abstract": (
                "Patients with EGFR L858R and EGFR T790M "
                "were evaluated for EGFR-TKI treatment response. "
                "Acquired resistance was observed. "
                "Variant allele fraction was also evaluated."
            ),
        }
    ]

    graph = extract_biomedical_knowledge(
        papers=sample_papers,
        query="lung adenocarcinoma EGFR",
        scores=[8.0],
    )

    print("\n=== ONCOTARGET KNOWLEDGE LAYER TEST ===")

    print(
        "\nStats:"
    )

    print(
        graph["stats"]
    )

    print(
        "\nEntities:"
    )

    for entity in graph["entities"]:

        print(
            f"- {entity['entity_type']}: "
            f"{entity['canonical_name']} "
            f"(papers={entity['supporting_papers']})"
        )

    print(
        "\nRelationships:"
    )

    for relationship in graph["relationships"]:

        print(
            f"- {relationship['subject_id']} "
            f"--{relationship['predicate']}--> "
            f"{relationship['object_id']}"
        )