"""Shared gene and drug matching rules."""
import re

from backend.cancer_genes import AR_CONTEXT, SYMBOLS

# Symbols that are also ordinary words or lab abbreviations: match upper case only.
CASE_SENSITIVE = {"MET", "KIT", "RET", "ATM", "APC", "TERT", "TRK"} | set(SYMBOLS)

_HER2_LONG = re.compile(
    r"(?:human\s+)?epidermal\s+growth\s+factor\s+receptor[\s-]*2(?!\d)|\bHER-2\b", re.IGNORECASE)
_OTHER_HER = re.compile(
    r"(?:human\s+)?epidermal\s+growth\s+factor\s+receptor[\s-]*([34])(?!\d)", re.IGNORECASE)
# "CDK4/6" names two genes.
_PAIRED = re.compile(r"(?<![A-Za-z0-9])(?P<stem>CDK|FGFR|JAK|MEK|IDH|HDAC)(?P<first>\d)/(?P<second>\d)(?!\d)")
_NEGATED = re.compile(
    r"\b(?:not(?!\s+only)|never|neither|nor|without|fails?\s+to|failed\s+to|unable\s+to)\b"
    r"[^,;.]{0,40}?\b(?:target|inhibit|block|antagoni)", re.IGNORECASE)


def normalize_receptor_names(text):
    """Stop 'human epidermal growth factor receptor 2' from also matching EGFR."""
    text = _OTHER_HER.sub(r"HER\1", _HER2_LONG.sub("HER2", text or ""))
    text = _PAIRED.sub(r"\g<stem>\g<first>/\g<stem>\g<second>", text)
    if "AR" in text and not re.search(AR_CONTEXT, text):
        text = re.sub(r"(?<![A-Za-z0-9])AR(?![A-Za-z0-9])", "ar", text)
    return text


def alias_pattern(alias):
    body = r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])"
    return re.compile(body, 0 if alias in CASE_SENSITIVE else re.IGNORECASE)


def find_drugs(text, drugs):
    """Return {drug: start}. Longest names win, so an ADC is not also its antibody."""
    remaining, found = text or "", {}
    for drug in sorted(set(drugs), key=lambda d: (-len(d), d.lower())):
        pattern = re.compile(r"(?<!\w)" + re.escape(drug) + r"(?!\w)", re.IGNORECASE)
        for match in list(pattern.finditer(remaining)):
            found.setdefault(drug, match.start())
            remaining = remaining[:match.start()] + " " * len(match.group()) + remaining[match.end():]
    return found


_ABSENT_BEFORE = re.compile(
    r"(?:\bno\b|(?<!with or )\bwithout\b|\babsence\s+of\b|\babsent\b|\bnegative\s+for\b"
    r"|\black(?:s|ed|ing)?(?:\s+of)?\b|\bfree\s+of\b"
    r"|\b(?:did|does|do)\s+not\s+(?:have|harbou?r|carry|show|exhibit)\b"
    r"|\bnot\s+(?:detect|find|observe|identify)(?:ed)?\b)\s+"
    r"(?:(?:any|a|an|the|evidence|of|detectable|known|concurrent|acquired|either)\s+){0,3}"
    r"(?:(?:[\w./-]+\s+){1,3}(?:or|nor)\s+)?$", re.IGNORECASE)
_ABSENT_AFTER = re.compile(
    r"^(?:\s+(?:gene\s+)?(?:mutations?|alterations?))?"
    r"(?:[\s-]*negative\b"
    r"|\s+(?:was|were|is|are)\s+(?:not\s+(?:detected|found|observed|identified|seen|present)\b|absent\b))",
    re.IGNORECASE)


def is_absent(text, start, end):
    """True when the mention at text[start:end] is reported as not present.

    Rule based and deliberately narrow: the cue must sit directly beside the
    mention, so "no response in patients with MET amplification" still counts.
    """
    return bool(_ABSENT_BEFORE.search(text[max(0, start - 90):start])
                or _ABSENT_AFTER.search(text[end:end + 60]))


def affirmed_matches(pattern, text, flags=re.IGNORECASE):
    """Matches of pattern that are not reported as absent."""
    return [m for m in re.finditer(pattern, text or "", flags)
            if not is_absent(text, m.start(), m.end())]


def is_negated(clause):
    return bool(_NEGATED.search(clause or ""))


# ---- which target does a drug act on -----------------------------------------
_ROLE = r"(?:inhibitors?|antagonists?|degraders?|TKIs?|blockers?|(?:monoclonal\s+)?antibod(?:y|ies))"
_ALTERED = r"(?:[\s-]?(?:[A-Z]\d{1,4}[A-Z]))?"
# Words that may sit between a gene and its role: "EGFR tyrosine kinase inhibitor".
_KIND = (r"(?:[\s-]+(?:selective|specific|tyrosine|kinase|small[\s-]molecule|covalent|reversible|"
         r"irreversible|oral|mutant))*[\s-]+")
_ACTS = (r"(?:(?:selectively|potently|irreversibly|also|directly|specifically)\s+)?"
         r"(?:inhibits?|targets?|blocks?|antagoni[sz]es?|degrades?|targeting|inhibiting|blocking)")


def _gene_group(aliases):
    """Any alias, alone or inside a slash list such as ALK/ROS1."""
    one = "|".join(
        re.escape(a) if a in CASE_SENSITIVE else "(?i:" + re.escape(a) + ")"
        for a in sorted(aliases, key=len, reverse=True))
    return (r"(?<![A-Za-z0-9])(?:[A-Z0-9]+/|(?:BCR|EML4|CD74)-)*(?:" + one + r")" + _ALTERED
            + r"(?:/[A-Z0-9]+)*(?![A-Za-z0-9])(?!-(?:ABL1|ALK|ROS1|RET)(?![A-Za-z0-9]))")


def _bound(sentence, drug, aliases):
    """True when the wording ties this drug to this gene."""
    gene, name = _gene_group(aliases), r"(?i:" + re.escape(drug) + r")(?!\w)"
    role = _KIND + r"(?i:" + _ROLE + r")(?![A-Za-z])"
    mutant = (r"(?:(?:the|a|an|mutant|mutated|oncogenic)\s+){0,2}"
              r"(?:(?:BCR-)?[A-Z][A-Z0-9]+(?:\s*,\s*|\s+and\s+)){0,3}")  # "targets CDK4 and CDK6"
    patterns = (
        gene + role + r",?\s+(?:(?i:such as|including)\s+)?" + name,      # EGFR inhibitor gefitinib
        name + r",?\s+(?:(?i:is|was)\s+)?(?i:an?|the)\s+(?:[\w-]+\s+){0,4}?" + gene + role,  # X, a KRAS inhibitor
        name + r",?\s+(?:(?i:which|that)\s+)?(?i:" + _ACTS + r")\s+" + mutant + gene,   # X targets mutant IDH1
        name + r",?\s+(?:(?i:is|was)\s+)?(?i:an?\s+)(?:[\w-]+\s+){0,3}?(?i:degrader|inhibitor|antagonist)\s+of\s+" + mutant + gene,
        name + r",?\s+(?:(?i:an?)\s+)?(?:[\w-]+\s+){0,3}?(?i:that\s+(?:blocks|inhibits|targets))\s+" + mutant + gene,
        gene + r"\s+(?i:is|was)\s+(?i:inhibited|blocked|targeted)\s+(?i:by)\s+" + name,
    )
    return any(re.search(p, sentence) for p in patterns)


def link_targets(sentence, drugs, targets, aliases_for):
    """(drug, target) pairs asserted by one sentence. Precision is preferred to recall.

    First, wording that names the pair ("the EGFR inhibitor gefitinib"). Only if a
    sentence has none, and names one drug and does not discuss resistance, link
    that drug to the genes near it.
    """
    matchable = normalize_receptor_names(sentence)
    mentioned = find_drugs(matchable, drugs)
    if not mentioned or is_negated(sentence):
        return []
    pairs, explicit = [], set()
    for drug in mentioned:
        for target in targets:
            if _bound(matchable, drug, aliases_for(target)):
                pairs.append((drug, target))
                explicit.add(drug)
    if explicit or len(mentioned) != 1 or _LOOSE_BLOCKERS.search(matchable):
        return pairs
    drug, position = next(iter(mentioned.items()))
    for target in targets:
        hits = [m.start() for a in aliases_for(target) for m in alias_pattern(a).finditer(matchable)]
        if hits and min(abs(position - h) for h in hits) <= 100:
            pairs.append((drug, target))
    return pairs


# A nearby gene in these sentences is often a biomarker or bypass route, not the target.
_LOOSE_BLOCKERS = re.compile(
    r"(?i)\bresistan|\bpredict|\bbenefit|\bcarriers?\b|-(?:mutated|altered)\b|\bmutat(?:ions?|ed)\b.*\brespon")
