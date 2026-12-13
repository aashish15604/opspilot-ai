from dataclasses import dataclass
from pathlib import Path


@dataclass
class Chunk:
    document: str   # the runbook title, e.g. "Database Connection Pool Exhaustion"
    section: str    # the section name, e.g. "Resolution"
    text: str       # the words inside that section
    source_file: str


def chunk_markdown_file(path: Path) -> list[Chunk]:
    """Cut one runbook file into one chunk per '## ' section."""
    lines = path.read_text(encoding="utf-8").splitlines()

    document_title = path.stem
    chunks: list[Chunk] = []
    current_section = None
    current_lines: list[str] = []

    def save_current_section() -> None:
        if current_section and current_lines:
            text = "\n".join(current_lines).strip()
            if text:
                chunks.append(
                    Chunk(document_title, current_section, text, path.name)
                )

    for line in lines:
        if line.startswith("# "):
            document_title = line[2:].strip()
        elif line.startswith("## "):
            save_current_section()
            current_section = line[3:].strip()
            current_lines = []
        else:
            current_lines.append(line)

    save_current_section()
    return chunks


def chunk_all_runbooks(folder: Path) -> list[Chunk]:
    """Chunk every .md file in a folder."""
    all_chunks: list[Chunk] = []
    for path in sorted(folder.glob("*.md")):
        all_chunks.extend(chunk_markdown_file(path))
    return all_chunks