from pathlib import Path

import lancedb
from sentence_transformers import SentenceTransformer

from rag.chunking import chunk_all_runbooks

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "storage" / "lancedb"
RUNBOOKS = ROOT / "data" / "runbooks"
MODEL_NAME = "all-MiniLM-L6-v2"  # small model, runs on your computer

_model = None


def get_model() -> SentenceTransformer:
    """Load the embedding model once and reuse it."""
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def build_index() -> int:
    """Read runbooks, embed every chunk, save to LanceDB. Returns chunk count."""
    chunks = chunk_all_runbooks(RUNBOOKS)
    model = get_model()
    # we embed the document + section + text so the meaning includes the headings
    texts = [f"{c.document} - {c.section}: {c.text}" for c in chunks]
    vectors = model.encode(texts)

    rows = [
        {
            "vector": vectors[i].tolist(),
            "document": c.document,
            "section": c.section,
            "text": c.text,
            "source_file": c.source_file,
        }
        for i, c in enumerate(chunks)
    ]

    db = lancedb.connect(str(DB_PATH))
    db.create_table("runbooks", data=rows, mode="overwrite")
    return len(rows)


def search(query: str, top_k: int = 3) -> list[dict]:
    """Return the top_k chunks closest in meaning to the query."""
    model = get_model()
    query_vector = model.encode(query).tolist()
    db = lancedb.connect(str(DB_PATH))
    table = db.open_table("runbooks")
    return table.search(query_vector).limit(top_k).to_list()