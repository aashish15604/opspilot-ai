from pathlib import Path

from rag.chunking import chunk_all_runbooks, chunk_markdown_file

RUNBOOKS = Path(__file__).resolve().parents[2] / "data" / "runbooks"

SAMPLE = """# Sample Runbook

## Symptoms
- It is slow

## Resolution
1. Restart it
2. Watch it
"""


def test_chunks_follow_sections(tmp_path):
    f = tmp_path / "sample.md"
    f.write_text(SAMPLE, encoding="utf-8")
    chunks = chunk_markdown_file(f)
    assert [c.section for c in chunks] == ["Symptoms", "Resolution"]
    assert all(c.document == "Sample Runbook" for c in chunks)
    assert "Restart it" in chunks[1].text
    assert "It is slow" not in chunks[1].text


def test_empty_sections_are_skipped(tmp_path):
    f = tmp_path / "sample.md"
    f.write_text("# Doc\n\n## Empty\n\n## Full\nSome text\n", encoding="utf-8")
    assert [c.section for c in chunk_markdown_file(f)] == ["Full"]


def test_real_runbooks_have_the_standard_sections():
    sections_by_doc: dict[str, set[str]] = {}
    for c in chunk_all_runbooks(RUNBOOKS):
        sections_by_doc.setdefault(c.document, set()).add(c.section)
    assert len(sections_by_doc) >= 3
    for doc, sections in sections_by_doc.items():
        assert {"Symptoms", "Diagnosis", "Resolution"} <= sections, doc