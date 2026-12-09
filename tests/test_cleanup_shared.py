"""Shared vocabulary, question parsing and the cleanup script."""
import importlib.util
from pathlib import Path

from backend import extractor, recommender, vocabulary
from backend.query_parse import parse_research_question

ROOT = Path(__file__).resolve().parents[1]


def test_extractor_and_recommender_share_one_vocabulary():
    assert extractor.TARGET_ALIASES is recommender.TARGET_ALIASES is vocabulary.TARGET_ALIASES
    assert extractor.THERAPEUTIC_CANDIDATES is recommender.KNOWN_DRUGS is vocabulary.DRUGS
    assert len(vocabulary.DRUGS) == len(set(vocabulary.DRUGS))


def test_longer_drug_name_is_reported_once():
    assert extractor.extract_therapeutic_candidates("", "5-fluorouracil was given.") == ["5-fluorouracil"]


def test_cancer_abbreviation_is_not_a_gene():
    parsed = parse_research_question("EGFR resistance in NSCLC by DNA sequencing")
    assert parsed["gene_like_tokens_in_question"] == ["EGFR"]
    assert "NSCLC" in parsed["cancer_terms_in_question"]


def load_cleanup():
    spec = importlib.util.spec_from_file_location("cleanup", ROOT / "scripts" / "cleanup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cleanup_moves_only_backups(tmp_path):
    names = ["backend/main.py", "backend/main_before_therapy_fix.py", "backend/extractor_backup.py",
             "frote/app.py", "frote/app_backup.py", "backups/x/a.py", "backend/knowledge.py", "data/oncotarget.db"]
    for name in names:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(name)
    cleanup = load_cleanup()
    assert len(cleanup.main(["--root", str(tmp_path)])) == 4
    assert (tmp_path / "backend/extractor_backup.py").exists()  # dry run
    cleanup.main(["--root", str(tmp_path), "--apply"])
    assert (tmp_path / "_to_delete/backend/extractor_backup.py").read_text() == "backend/extractor_backup.py"
    for kept in ("backend/main.py", "frote/app.py", "backend/knowledge.py", "data/oncotarget.db"):
        assert (tmp_path / kept).exists()
