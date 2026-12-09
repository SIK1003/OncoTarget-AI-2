"""
OncoTarget AI — Evidence Extraction Engine

Extracts structured cancer research evidence from PubMed papers.

Pipeline:
    PubMed paper
        ↓
    Target extraction
        ↓
    Mutation extraction
        ↓
    Biomarker extraction
        ↓
    Therapeutic candidate extraction
        ↓
    Drug-target relationship extraction
        ↓
    Clinical evidence
        ↓
    Mechanistic evidence
        ↓
    Resistance evidence

Research support only.
Not a clinical diagnosis or treatment recommendation.
"""

import re

from backend.vocabulary import DRUGS, TARGET_ALIASES
from backend.textmatch import (
    CASE_SENSITIVE, affirmed_matches, alias_pattern, find_drugs, is_absent, link_targets, normalize_receptor_names,
)


# ============================================================
# SAFE TEXT
# ============================================================

def _text(value):
    """Convert any supported value safely into text."""

    if value is None:
        return ""

    if isinstance(value, list):
        return " ".join(str(item) for item in value)

    if isinstance(value, dict):
        return " ".join(str(item) for item in value.values())

    return str(value)


def _unique(values):
    """Return unique non-empty strings."""

    result = []
    seen = set()

    for value in values or []:

        value = _text(value).strip()

        if not value:
            continue

        key = value.casefold()

        if key not in seen:
            seen.add(key)
            result.append(value)

    return result


def contains_term(text, term):
    """Match a complete word or phrase."""

    if not text or not term:
        return False

    pattern = (
        r"(?<![A-Za-z0-9])"
        + re.escape(str(term))
        + r"(?![A-Za-z0-9])"
    )

    return bool(
        re.search(pattern, text, re.IGNORECASE)
    )


def extract_targets(
    title,
    abstract,
    existing_targets=None,
):
    """Extract normalized molecular targets from title, abstract and annotations."""
    text = normalize_receptor_names(
        " ".join([_text(title), _text(abstract), _text(existing_targets)])
    )
    found = []
    for target, aliases in TARGET_ALIASES.items():
        for alias in aliases:
            flags = 0 if alias in CASE_SENSITIVE else re.IGNORECASE
            compact = re.search(
                r"(?<![A-Za-z0-9])" + re.escape(alias)
                + r"(?i:[-_ ]?(?:del\s*\d{1,2}|[A-Z]\d{1,4}[A-Z]))(?![A-Za-z0-9])",
                text, flags,
            )
            if compact or alias_pattern(alias).search(text):
                found.append(target)
                break
    return sorted(found)


# ============================================================
# MUTATION EXTRACTION
# ============================================================

MUTATION_PATTERNS = [
    r"\b[A-Z]\d{1,4}[A-Z]\b",
    r"\bp\.[A-Z][a-z]{2}\d{1,4}[A-Z][a-z]{2}\b",
    r"\bdel\s*\d{1,2}\b",
]


def extract_mutations(text):
    """
    Extract common protein-level mutation notation.

    Examples:
        L858R
        T790M
        C797S
        G12C
        V600E
        E709K
    """

    if not text:
        return []

    found = []

    for pattern in MUTATION_PATTERNS:
        found.extend(m.group() for m in affirmed_matches(pattern, text))

    # Compact clinical notation: EGFRdel19 / BRAFdel19.
    found.extend(m.group() for m in affirmed_matches(r"(?<=[A-Za-z])del\s*\d{1,2}\b", text))

    normalized = []
    for item in found:
        value = re.sub(r"\s+", "", str(item))
        if value.lower().startswith("del"):
            value = "Del" + re.sub(r"\D", "", value)
        normalized.append(value)

    return sorted(set(normalized), key=str.casefold)


# ============================================================
# GENOMIC EVENT EXTRACTION
# ============================================================

GENOMIC_EVENT_PATTERNS = [

    r"\bexon\s+\d+\s+deletions?\b",

    r"\bexon\s+\d+\s+insertions?\b",

    r"\bexon\s+\d+\s+mutations?\b",

    r"\bdeletions?\b",

    r"\bamplifications?\b",

    r"\bfusions?\b",

    r"\brearrangements?\b",

    r"\bcopy[- ]number\b",

    r"\bexon\s+\d+\s+skipping\b",

]


def extract_genomic_events(text):
    """Extract genomic alteration terminology."""

    if not text:
        return []

    found = []

    for pattern in GENOMIC_EVENT_PATTERNS:

        found.extend(
            match.group().lower()
            for match in affirmed_matches(pattern, text)
        )

    return sorted(set(found))


# ============================================================
# VAF EXTRACTION
# ============================================================

def extract_vaf(text):
    """Detect variant allele fraction terminology."""

    if not text:
        return []

    patterns = [

        r"\bvariant\s+allele\s+fraction\b",

        r"\bvariant\s+allele\s+frequency\b",

        r"\bVAF\b",

    ]

    return (
        ["VAF"]
        if any(
            re.search(
                pattern,
                text,
                re.IGNORECASE,
            )
            for pattern in patterns
        )
        else []
    )


# ============================================================
# BIOMARKER NORMALIZATION
# ============================================================

BIOMARKER_NORMALIZATION = {

    "MSI high": "MSI-high",

    "MSI-high": "MSI-high",

    "MSS": "MSS",

    "VAF": "VAF",

    "Tumor Mutational Burden": "Tumor Mutational Burden",

}


def _normalize_biomarker_name(value):

    value = _text(value).strip()

    return BIOMARKER_NORMALIZATION.get(
        value,
        value,
    )


def _add_biomarker(collection, value):
    """Add a meaningful biomarker without duplicates or numeric noise."""

    if value is None:
        return

    normalized = _normalize_biomarker_name(value)

    if not normalized:
        return

    if re.fullmatch(
        r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)"
        r"(?:\s*%|\s*/\s*\d+(?:\.\d+)?)?",
        normalized,
    ):
        return

    if normalized.casefold() in {

        "biomarker",
        "biomarkers",
        "unknown",
        "unknown biomarker",
        "none",
        "n/a",
        "null",
        "undefined",
        "mutation",
        "mutations",
        "alteration",
        "alterations",
        "expression",
        "amplification",
        "deletion",
        "fusion",
        "rearrangement",

    }:
        return

    existing = {
        item.casefold()
        for item in collection
    }

    if normalized.casefold() not in existing:
        collection.append(normalized)


# ============================================================
# TARGET-SPECIFIC MUTATION EXTRACTION
# ============================================================

def _extract_target_specific_mutations(text, targets, fallback_target=None):
    """Attach mutations only to a gene explicitly preceding the alteration.

    This deliberately avoids assigning a mutation to a gene that merely
    appears later in the same sentence (for example, an unrelated ROS1-positive
    patient mentioned after EGFR mutations).
    """
    if not text:
        return []

    found = []
    target_aliases = {}
    for target in targets or []:
        aliases = TARGET_ALIASES.get(str(target).upper(), [str(target)])
        target_aliases[str(target).upper()] = aliases

    mutation_pattern = re.compile(
        r"\b(?:p\.)?[A-Z]\d{1,4}[A-Z]\b|\bdel\s*\d{1,2}\b",
        re.IGNORECASE,
    )
    for sentence in re.split(r"(?<=[.!?])\s+|[;]", text):
        if not sentence.strip():
            continue
        gene_positions = []
        for target, aliases in target_aliases.items():
            for alias in aliases:
                for match in re.finditer(r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])", sentence, re.IGNORECASE):
                    gene_positions.append((match.start(), match.end(), target))
        for mut in mutation_pattern.finditer(sentence):
            # Only consider a gene immediately before the mutation, within 55 chars.
            preceding = [g for g in gene_positions if g[1] <= mut.start() and mut.start() - g[1] <= 55]
            if not preceding:
                continue
            nearest = max(preceding, key=lambda g: g[1])
            if is_absent(sentence, nearest[0], mut.end()) or is_absent(sentence, mut.start(), mut.end()):
                continue
            # If another gene occurs between the selected gene and mutation, don't guess.
            if any(nearest[1] < g[0] < mut.start() for g in gene_positions):
                continue
            mutation = re.sub(r"\s+", "", mut.group())
            if mutation.lower().startswith("del"):
                mutation = "Del" + re.sub(r"\D", "", mutation)
            _add_biomarker(found, f"{nearest[2]} {mutation}")

        # If the paper title names exactly one molecular target, use it as
        # context for mutations in the abstract that are not locally gene-labelled.
        # Never use this fallback when the mutation clause names another gene.
        if fallback_target:
            for mut in mutation_pattern.finditer(sentence):
                if any(g[0] <= mut.start() for g in gene_positions):
                    continue
                if is_absent(sentence, mut.start(), mut.end()):
                    continue
                mutation = re.sub(r"\s+", "", mut.group())
                if mutation.lower().startswith("del"):
                    mutation = "Del" + re.sub(r"\D", "", mutation)
                _add_biomarker(found, f"{fallback_target} {mutation}")

    # Explicit compact forms such as EGFRdel19 and BRAFV600E.
    for target in target_aliases:
        for alias in target_aliases[target]:
            compact = re.compile(
                r"(?<![A-Za-z0-9])" + re.escape(alias) +
                r"[-_ ]?(del\s*\d{1,2}|[A-Z]\d{1,4}[A-Z])(?![A-Za-z0-9])",
                re.IGNORECASE,
            )
            for match in compact.finditer(text):
                if is_absent(text, match.start(), match.end()):
                    continue
                alteration = re.sub(r"\s+", "", match.group(1))
                if alteration.lower().startswith("del"):
                    alteration = "Del" + re.sub(r"\D", "", alteration)
                else:
                    alteration = alteration.upper()
                _add_biomarker(found, f"{target} {alteration}")
    return found


# ============================================================
# TARGET-SPECIFIC GENOMIC EVENTS
# ============================================================

def _extract_target_events(text, targets):
    """Extract gene-event pairs only inside the same sentence/clause.

    Handles both "MET amplification" and "amplification of MET", and skips
    alterations the sentence reports as absent.
    """
    if not text:
        return []
    found = []
    # Specific events come first and mask their text, so "exon 19 deletion"
    # is not reported a second time as a generic "deletion".
    event_patterns = [
        ("exon 14 skipping", r"exon\s*14\s+skipping"),
        ("exon 20 insertion", r"exon\s*20\s+insertions?"),
        ("exon 19 deletion", r"exon\s*19\s+deletions?"),
        ("amplification", r"amplification|amplified"),
        ("fusion", r"fusions?"),
        ("rearrangement", r"rearrangements?"),
        ("deletion", r"deletions?"),
    ]
    gene_patterns = {
        str(target).upper(): r"(?<![A-Za-z0-9])(?:" + "|".join(
            re.escape(alias) for alias in sorted(
                TARGET_ALIASES.get(str(target).upper(), [str(target)]), key=len, reverse=True)
        ) + r")(?![A-Za-z0-9])"
        for target in targets or []
    }
    for chunk in re.split(r"(?<=[.!?])\s+|[;]", text):
        mentions = sorted(
            (match.start(), match.end(), target)
            for target, pattern in gene_patterns.items()
            for match in re.finditer(pattern, chunk, re.IGNORECASE))
        used = []  # spans of events already attributed to a gene

        # Event before gene: "amplification of MET", "fusions involving ALK and ROS1".
        for label, event_pattern in event_patterns:
            for event in re.finditer(r"\b(?:" + event_pattern + r")\b", chunk, re.IGNORECASE):
                if any(event.start() < end and start < event.end() for start, end in used):
                    continue
                link = re.compile(r"\s+(?:of|involving|affecting)\s+(?:the\s+)?", re.IGNORECASE)
                step = link.match(chunk, event.end())
                while step:
                    gene = next((m for m in mentions if m[0] == step.end()), None)
                    if not gene:
                        break
                    used.append(event.span())
                    if not is_absent(chunk, event.start(), gene[1]):
                        _add_biomarker(found, f"{gene[2]} {label}")
                    step = re.compile(r"\s*(?:,|and|or)\s+(?:the\s+)?", re.IGNORECASE).match(chunk, gene[1])

        # Gene before event: only the text up to the next gene belongs to this one.
        for start, end, target in mentions:
            limit = min([m[0] for m in mentions if m[0] >= end and m[2] != target] + [end + 45, len(chunk)])
            taken = list(used)
            for label, event_pattern in event_patterns:
                for event in re.compile(r"\b(?:" + event_pattern + r")\b", re.IGNORECASE).finditer(chunk, end, limit):
                    if any(event.start() < e and s < event.end() for s, e in taken):
                        continue
                    taken.append(event.span())
                    if is_absent(chunk, start, event.end()) or is_absent(chunk, event.start(), event.end()):
                        continue
                    _add_biomarker(found, f"{target} {label}")
    return found


# ============================================================
# IMMUNE AND MOLECULAR BIOMARKERS
# ============================================================

IMMUNE_BIOMARKER_PATTERNS = [

    (
        r"\bPD-L1\b[^.!?;]{0,100}"
        r"\b(?:TPS|tumou?r proportion score)\b",

        "PD-L1 TPS",
    ),

    (
        r"\bPD-L1\b[^.!?;]{0,100}"
        r"\b(?:CPS|combined positive score)\b",

        "PD-L1 CPS",
    ),

    (
        r"\bPD-L1\b[^.!?;]{0,100}\bexpression\b",

        "PD-L1 expression",
    ),

    (
        r"\bMSI[-\s]?high\b",

        "MSI-high",
    ),

    (
        r"\bmicrosatellite\s+instability\b",

        "MSI",
    ),

    (
        r"\bmicrosatellite\s+stable\b",

        "MSS",
    ),

    (
        r"\btumou?r\s+mutation\s+burden\b",

        "Tumor Mutational Burden",
    ),

    (
        r"\bTMB\b",

        "Tumor Mutational Burden",
    ),

]


def _extract_immune_biomarkers(text):

    if not text:
        return []

    found = []

    for pattern, label in IMMUNE_BIOMARKER_PATTERNS:

        if affirmed_matches(pattern, text):

            _add_biomarker(
                found,
                label,
            )

    return found


# ============================================================
# BIOMARKER EXTRACTION
# ============================================================

def extract_biomarkers(
    title,
    abstract,
    targets=None,
):
    """
    Extract structured molecular biomarker signals.
    """

    text = ". ".join([
        _text(title),
        _text(abstract),
    ]).strip()

    if not text:
        return []

    biomarkers = []

    # Protein mutations

    title_targets = extract_targets(title, "", None)
    fallback_target = title_targets[0] if len(title_targets) == 1 else None
    for biomarker in _extract_target_specific_mutations(
        text,
        targets,
        fallback_target=fallback_target,
    ):

        _add_biomarker(
            biomarkers,
            biomarker,
        )

    # Genomic events

    for biomarker in _extract_target_events(
        text,
        targets,
    ):

        _add_biomarker(
            biomarkers,
            biomarker,
        )

    # VAF

    for biomarker in extract_vaf(text):

        _add_biomarker(
            biomarkers,
            biomarker,
        )

    # Immune biomarkers

    for biomarker in _extract_immune_biomarkers(text):

        _add_biomarker(
            biomarkers,
            biomarker,
        )

    return sorted(
        biomarkers,
        key=str.casefold,
    )


# ============================================================
# NAMED THERAPEUTIC CANDIDATES
# ============================================================

THERAPEUTIC_CANDIDATES = DRUGS


def extract_therapeutic_candidates(
    title,
    abstract,
):
    """Recognized drug names. Detection does not establish efficacy."""
    text = " ".join([_text(title), _text(abstract)])
    return sorted(find_drugs(text, THERAPEUTIC_CANDIDATES), key=str.casefold)


# ============================================================
# DRUG-TARGET RELATIONSHIP EXTRACTION
# ============================================================

MECHANISM_PATTERN = re.compile(

    r"\b(?:"

    r"targets?|targeting|"

    r"inhibits?|inhibition of|"

    r"antagonizes?|"

    r"blocks?|"

    r"(?:tyrosine[\s-]*)?kinase[\s-]*inhibitor|"

    r"inhibitor|inhibited by|degrader of|degrader|antagonist|"

    r"TKI"

    r")\b",

    re.IGNORECASE,

)


def _aliases(target):
    return TARGET_ALIASES.get(target.upper(), [target])


def extract_drug_target_relationships(
    title,
    abstract,
    candidates,
    targets,
):
    """Conservative drug-target links from single abstract clauses."""
    text = _text(abstract).strip()
    drugs = [str(item).strip() for item in (candidates or []) if str(item).strip()]
    target_list = list(dict.fromkeys(
        str(item).strip() for item in (targets or []) if str(item).strip()
    ))
    if not text or not drugs or not target_list:
        return []

    relationships, seen = [], set()
    for clause in re.split(r"(?<=[.!?])\s+|;", text):
        clause = clause.strip()
        if not clause or not MECHANISM_PATTERN.search(clause):
            continue
        for drug, target in link_targets(clause, drugs, target_list, _aliases):
            key = (drug.casefold(), target.upper(), clause.casefold())
            if key in seen:
                continue
            seen.add(key)
            relationships.append({
                "therapy": drug,
                "target": target.upper(),
                "relationship_type": "explicit_mechanism_text",
                "supporting_sentence": clause,
                "source": "abstract",
                "verification_status": "Explicit relationship extracted from source abstract clause",
                "verification_level": "Literature-supported",
                "automated_verification": True,
                "independent_verification": False,
                "requires_manual_review": True,
            })
    return relationships


# ============================================================
# THERAPEUTIC EVIDENCE
# ============================================================

THERAPEUTIC_EVIDENCE_TERMS = [

    "treatment",
    "therapy",
    "therapeutic",
    "drug",
    "inhibitor",
    "kinase inhibitor",
    "tyrosine kinase inhibitor",
    "TKI",
    "chemotherapy",
    "immunotherapy",
    "response",
    "clinical response",
    "treatment response",
    "sensitivity",

]


def extract_therapeutic_evidence(
    title,
    abstract,
):
    """Detect therapeutic research signals."""

    text = " ".join([

        _text(title),

        _text(abstract),

    ])

    return [

        term

        for term in THERAPEUTIC_EVIDENCE_TERMS

        if contains_term(text, term)

    ]


# ============================================================
# CLINICAL EVIDENCE
# ============================================================

CLINICAL_EVIDENCE_TERMS = [

    "patient",
    "patients",
    "clinical trial",
    "clinical study",
    "clinical",
    "cohort",
    "survival",
    "overall survival",
    "progression-free survival",
    "relapse-free survival",
    "recurrence-free survival",
    "phase I",
    "phase II",
    "phase III",
    "phase IV",
    "case report",
    "case series",

]


def extract_clinical_evidence(
    title,
    abstract,
):
    """Detect clinical research signals."""

    text = " ".join([

        _text(title),

        _text(abstract),

    ])

    return [

        term

        for term in CLINICAL_EVIDENCE_TERMS

        if contains_term(text, term)

    ]


# ============================================================
# MECHANISTIC EVIDENCE
# ============================================================

MECHANISTIC_EVIDENCE_TERMS = [

    "mechanism",
    "pathway",
    "signaling",
    "signalling",
    "activation",
    "inhibition",
    "proliferation",
    "tumor growth",
    "tumour growth",
    "oncogenic",
    "downstream",
    "dependency",
    "immune microenvironment",
    "immune landscape",

]


def extract_mechanistic_evidence(
    title,
    abstract,
):
    """Detect biological and mechanistic signals."""

    text = " ".join([

        _text(title),

        _text(abstract),

    ])

    return [

        term

        for term in MECHANISTIC_EVIDENCE_TERMS

        if contains_term(text, term)

    ]


# ============================================================
# RESISTANCE EVIDENCE
# ============================================================

RESISTANCE_EVIDENCE_TERMS = [

    "resistance",
    "resistant",
    "acquired resistance",
    "treatment resistance",
    "drug resistance",
    "progression",
    "progressed",
    "relapse",
    "transformation",
    "lineage transformation",
    "resistance mechanism",

]


def extract_resistance_evidence(
    title,
    abstract,
):
    """Detect treatment-resistance research signals."""

    text = " ".join([

        _text(title),

        _text(abstract),

    ])

    return [

        term

        for term in RESISTANCE_EVIDENCE_TERMS

        if contains_term(text, term)

    ]


# ============================================================
# EXTRACT ONE PAPER
# ============================================================

def extract_finding(paper):
    """
    Convert one PubMed paper into structured evidence.
    """

    if not isinstance(paper, dict):
        paper = {}

    title = _text(
        paper.get("title")
    )

    abstract = _text(
        paper.get("abstract")
    )

    pmid = paper.get("pmid")

    pubmed_url = paper.get(
        "pubmed_url"
    )

    if not pubmed_url and pmid:

        pmid_text = _text(pmid)

        if pmid_text.isdigit():

            pubmed_url = (
                "https://pubmed.ncbi.nlm.nih.gov/"
                + pmid_text
                + "/"
            )

    existing_targets = paper.get(
        "targets",
        [],
    )

    # --------------------------------------------------------
    # TARGET EXTRACTION
    # --------------------------------------------------------

    targets = extract_targets(

        title,

        abstract,

        existing_targets,

    )

    # --------------------------------------------------------
    # MUTATION EXTRACTION
    # --------------------------------------------------------

    mutations = extract_mutations(
        title + " " + abstract
    )

    # --------------------------------------------------------
    # GENOMIC EVENTS
    # --------------------------------------------------------

    genomic_events = extract_genomic_events(
        title + " " + abstract
    )

    # --------------------------------------------------------
    # BIOMARKER EXTRACTION
    # --------------------------------------------------------

    biomarkers = extract_biomarkers(

        title,

        abstract,

        targets,

    )

    # --------------------------------------------------------
    # THERAPEUTIC EVIDENCE
    # --------------------------------------------------------

    therapeutic = extract_therapeutic_evidence(

        title,

        abstract,

    )

    # --------------------------------------------------------
    # NAMED DRUG CANDIDATES
    # --------------------------------------------------------

    therapeutic_candidates = extract_therapeutic_candidates(

        title,

        abstract,

    )

    # --------------------------------------------------------
    # DRUG-TARGET RELATIONSHIPS
    # --------------------------------------------------------

    drug_target_relationships = extract_drug_target_relationships(

        title,

        abstract,

        therapeutic_candidates,

        targets,

    )

    # --------------------------------------------------------
    # CLINICAL EVIDENCE
    # --------------------------------------------------------

    clinical = extract_clinical_evidence(

        title,

        abstract,

    )

    # --------------------------------------------------------
    # MECHANISTIC EVIDENCE
    # --------------------------------------------------------

    mechanistic = extract_mechanistic_evidence(

        title,

        abstract,

    )

    # --------------------------------------------------------
    # RESISTANCE EVIDENCE
    # --------------------------------------------------------

    resistance = extract_resistance_evidence(

        title,

        abstract,

    )

    # --------------------------------------------------------
    # STRUCTURED OUTPUT
    # --------------------------------------------------------

    return {

        "pmid": pmid,

        "title": title,

        "abstract": abstract,

        "targets": targets,

        "mutations": mutations,

        "genomic_events": genomic_events,

        "biomarkers": biomarkers,

        "therapeutic_evidence": therapeutic,

        "therapeutic_candidates": therapeutic_candidates,

        "drug_target_relationships": drug_target_relationships,

        "clinical_evidence": clinical,

        "mechanistic_evidence": mechanistic,

        "resistance_evidence": resistance,

        "pubmed_url": pubmed_url,
        "authors": paper.get("authors") if isinstance(paper.get("authors"), list) else [],
        "doi": paper.get("doi"),
        "journal": paper.get("journal"),
        "publication_year": paper.get("publication_year"),
        "abstract_only": not bool(paper.get("full_text")),

        # Preserve PubMed metadata for clinical-study classification.
        "publication_types": paper.get(
            "publication_types",
            paper.get("pub_types", []),
        ),
        "pub_types": paper.get("pub_types", []),

    }


# ============================================================
# EXTRACT ALL PAPERS
# ============================================================

def extract_findings(papers):
    """
    Extract structured findings from all PubMed papers.

    Invalid paper records are skipped.
    """

    findings = []

    if not isinstance(papers, list):
        return findings

    for paper in papers:

        if not isinstance(paper, dict):
            continue

        finding = extract_finding(
            paper
        )

        findings.append(
            finding
        )

    return findings