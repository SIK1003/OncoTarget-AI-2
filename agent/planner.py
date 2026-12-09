"""
OncoTarget AI - Research Planner

Turns extracted literature intelligence into a structured,
research-only next-step plan. This module is deterministic and
transparent; it does not make clinical treatment decisions.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List



def _as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, (tuple, set)):
        return list(value)
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [value]


def _strings(value: Any) -> List[str]:
    out: List[str] = []
    for item in _as_list(value):
        text = str(item).strip()
        if text and text not in out:
            out.append(text)
    return out


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _target_name(item: Dict[str, Any]) -> str:
    return str(item.get("target") or item.get("name") or "").strip()


def _rank_targets(targets: Iterable[Any]) -> List[Dict[str, Any]]:
    result = []
    for item in targets:
        if not isinstance(item, dict):
            continue
        target = _target_name(item)
        if not target:
            continue
        result.append(item)
    result.sort(
        key=lambda x: (
            _num(x.get("total_evidence_score"), 0),
            _num(x.get("max_evidence_score"), 0),
            _num(x.get("supporting_papers"), 0),
        ),
        reverse=True,
    )
    return result


def _find_target_evidence(
    target: str,
    evidence_items: Iterable[Any],
) -> List[Dict[str, Any]]:
    found = []
    target_lower = target.casefold()
    for item in evidence_items:
        if not isinstance(item, dict):
            continue
        item_target = str(item.get("target") or "").strip()
        if item_target.casefold() == target_lower:
            found.append(item)
    return found


def _target_biomarkers(
    target: str,
    biomarkers: Iterable[Any],
    evidence_items: Iterable[Any],
) -> List[str]:
    names: List[str] = []
    target_lower = target.casefold()

    for item in biomarkers:
        if not isinstance(item, dict):
            continue
        targets = _strings(item.get("targets", []))
        if any(t.casefold() == target_lower for t in targets):
            name = str(item.get("biomarker") or item.get("name") or "").strip()
            if name and name not in names:
                names.append(name)

    for item in evidence_items:
        if not isinstance(item, dict):
            continue
        if str(item.get("target") or "").strip().casefold() != target_lower:
            continue
        marker = str(item.get("biomarker") or "").strip()
        if marker and marker not in names:
            names.append(marker)

    return names


def _evidence_dimensions(items: Iterable[Dict[str, Any]]) -> List[str]:
    dimensions: List[str] = []
    mapping = {
        "Genomic / Biomarker": "genomic/biomarker",
        "Therapeutic": "therapeutic",
        "Clinical": "clinical",
        "Mechanistic": "mechanistic",
        "Resistance": "resistance",
    }
    for item in items:
        for value in _strings(item.get("evidence_types", [])):
            normalized = mapping.get(value, value.lower())
            if normalized not in dimensions:
                dimensions.append(normalized)
    return dimensions


def _make_task(
    *,
    task_id: str,
    priority: str,
    category: str,
    title: str,
    target: str = "",
    rationale: str,
    evidence_needed: List[str],
    suggested_sources: List[str],
    expected_output: str,
) -> Dict[str, Any]:
    return {
        "task_id": task_id,
        "priority": priority,
        "category": category,
        "title": title,
        "target": target,
        "rationale": rationale,
        "evidence_needed": evidence_needed,
        "suggested_sources": suggested_sources,
        "expected_output": expected_output,
        "status": "not started",
        "research_only": True,
    }


def generate_research_plan(
    *,
    query: str,
    target_ranking: Any = None,
    biomarkers: Any = None,
    evidence_items: Any = None,
    findings: Any = None,
) -> Dict[str, Any]:
    """Generate a transparent research plan from current intelligence."""

    targets = _rank_targets(_as_list(target_ranking))
    biomarker_records = [x for x in _as_list(biomarkers) if isinstance(x, dict)]
    evidence = [x for x in _as_list(evidence_items) if isinstance(x, dict)]
    finding_records = [x for x in _as_list(findings) if isinstance(x, dict)]

    tasks: List[Dict[str, Any]] = []

    if not targets:
        tasks.append(
            _make_task(
                task_id="RP-01",
                priority="P1",
                category="literature expansion",
                title="Expand the literature evidence base",
                rationale=(
                    "No ranked molecular target was returned, so the immediate research need "
                    "is broader evidence retrieval and target extraction."
                ),
                evidence_needed=[
                    "additional peer-reviewed studies",
                    "target-specific molecular evidence",
                    "independent corroboration",
                ],
                suggested_sources=["PubMed", "Open Targets", "cBioPortal"],
                expected_output="A validated shortlist of candidate targets with supporting papers.",
            )
        )
    else:
        # Task 1: corroborate the leading target.
        top = targets[0]
        target = _target_name(top)
        papers = int(_num(top.get("supporting_papers"), 0))
        total_score = _num(top.get("total_evidence_score"), 0)
        target_evidence = _find_target_evidence(target, evidence)
        dimensions = _evidence_dimensions(target_evidence)
        markers = _target_biomarkers(target, biomarker_records, evidence)

        tasks.append(
            _make_task(
                task_id="RP-01",
                priority="P1",
                category="evidence validation",
                title=f"Corroborate {target} across independent evidence",
                target=target,
                rationale=(
                    f"{target} currently leads the analyzed target landscape with "
                    f"{papers} supporting paper(s) and an aggregate evidence score of "
                    f"{total_score:g}. Independent corroboration should test whether the "
                    "signal persists beyond the current literature sample."
                ),
                evidence_needed=[
                    "independent publications",
                    "orthogonal molecular evidence",
                    "replication across cohorts or study designs",
                ],
                suggested_sources=["PubMed", "Open Targets", "cBioPortal"],
                expected_output=(
                    "A corroboration matrix linking the target to independent evidence and study sources."
                ),
            )
        )

        # Task 2: biomarker validation.
        if markers:
            marker_preview = ", ".join(markers[:4])
            tasks.append(
                _make_task(
                    task_id="RP-02",
                    priority="P1",
                    category="biomarker validation",
                    title=f"Validate biomarker associations for {target}",
                    target=target,
                    rationale=(
                        f"The current evidence layer identifies {len(markers)} biomarker signal(s) "
                        f"associated with {target}: {marker_preview}. These associations should be "
                        "checked against independent molecular datasets."
                    ),
                    evidence_needed=[
                        "mutation/amplification/fusion prevalence",
                        "sample-level or cohort-level genomic evidence",
                        "independent biomarker annotations",
                    ],
                    suggested_sources=["cBioPortal", "GDC", "Open Targets"],
                    expected_output="A biomarker validation table with alteration type, prevalence and source.",
                )
            )

        # Task 3: fill missing evidence dimensions.
        expected = {"genomic/biomarker", "therapeutic", "clinical", "mechanistic", "resistance"}
        missing = sorted(expected - set(dimensions))
        if missing:
            tasks.append(
                _make_task(
                    task_id="RP-03",
                    priority="P2",
                    category="evidence gap",
                    title=f"Investigate missing evidence dimensions for {target}",
                    target=target,
                    rationale=(
                        "The current literature sample does not expose all major evidence dimensions. "
                        f"Missing dimensions: {', '.join(missing)}."
                    ),
                    evidence_needed=[f"{x} evidence" for x in missing],
                    suggested_sources=["PubMed", "clinical trial registries", "Open Targets"],
                    expected_output="A gap analysis showing which evidence dimensions are supported or unresolved.",
                )
            )

        # Task 4: resistance/mechanism follow-up when evidence exists.
        resistance_present = any(
            "Resistance" in _strings(item.get("evidence_types", []))
            for item in target_evidence
        )
        mechanism_present = any(
            "Mechanistic" in _strings(item.get("evidence_types", []))
            for item in target_evidence
        )
        if resistance_present or mechanism_present:
            focus = []
            if mechanism_present:
                focus.append("mechanism")
            if resistance_present:
                focus.append("resistance")
            tasks.append(
                _make_task(
                    task_id="RP-04",
                    priority="P2",
                    category="mechanism and resistance",
                    title=f"Characterize {target} {' / '.join(focus)} signals",
                    target=target,
                    rationale=(
                        f"The analyzed literature contains {' and '.join(focus)}-related signals for {target}. "
                        "A focused follow-up can determine which molecular mechanisms are consistently reported."
                    ),
                    evidence_needed=[
                        "pathway/mechanism studies",
                        "resistance-associated alterations when reported",
                        "independent functional evidence",
                    ],
                    suggested_sources=["PubMed", "GEO", "cBioPortal"],
                    expected_output="A mechanism/resistance evidence map with supporting publications.",
                )
            )

        # Task 5: compare the top two targets when available.
        if len(targets) >= 2:
            second = _target_name(targets[1])
            tasks.append(
                _make_task(
                    task_id="RP-05",
                    priority="P3",
                    category="comparative analysis",
                    title=f"Compare {target} with {second}",
                    target=f"{target} vs {second}",
                    rationale=(
                        "The current ranking contains multiple supported targets. A structured comparison "
                        "can separate evidence depth, biomarker support and unresolved gaps without treating "
                        "the ranking as clinical guidance."
                    ),
                    evidence_needed=[
                        "supporting paper counts",
                        "biomarker coverage",
                        "evidence-type coverage",
                        "independent validation signals",
                    ],
                    suggested_sources=["PubMed", "Open Targets", "cBioPortal"],
                    expected_output="A side-by-side research evidence matrix.",
                )
            )

    # Add a global literature-quality task when the sample is small.
    if len(finding_records) < 5:
        tasks.append(
            _make_task(
                task_id="RP-06",
                priority="P2",
                category="literature expansion",
                title="Increase the literature sample",
                rationale=(
                    f"Only {len(finding_records)} extracted finding(s) are currently available. "
                    "Increasing the sample can improve coverage and reduce dependence on a small literature set."
                ),
                evidence_needed=[
                    "additional relevant publications",
                    "independent study designs",
                    "recent evidence",
                ],
                suggested_sources=["PubMed"],
                expected_output="An expanded evidence set ready for re-scoring.",
            )
        )

    priority_order = {"P1": 0, "P2": 1, "P3": 2}
    tasks.sort(key=lambda x: (priority_order.get(x["priority"], 9), x["task_id"]))

    # Keep the plan compact and actionable.
    tasks = tasks[:6]

    return {
        "query": query.strip(),
        "plan_version": "1.0",
        "mode": "deterministic research planning",
        "research_only": True,
        "tasks": tasks,
        "task_count": len(tasks),
        "planning_summary": (
            f"Generated {len(tasks)} research task(s) from "
            f"{len(finding_records)} finding(s), {len(targets)} target(s), "
            f"and {len(biomarker_records)} biomarker record(s)."
        ),
        "notice": (
            "This planner prioritizes research follow-up from extracted evidence. "
            "It does not provide treatment recommendations or clinical decisions."
        ),
    }
