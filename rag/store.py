from pathlib import Path
import lancedb
from lancedb.index import FTS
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
            "search_text": texts[i],
        }
        for i, c in enumerate(chunks)
    ]

    db = lancedb.connect(str(DB_PATH))
    table = db.create_table("runbooks", data=rows, mode="overwrite")
    table.create_index("search_text", config=FTS())
    return len(rows)


def search(query: str, top_k: int = 3) -> list[dict]:
    """Return the top_k chunks closest in meaning to the query."""
    model = get_model()
    query_vector = model.encode(query).tolist()
    db = lancedb.connect(str(DB_PATH))
    table = db.open_table("runbooks")
    return table.search(query_vector).limit(top_k).to_list()

def search_hybrid(query: str, top_k: int = 3, pool: int = 10) -> list[dict]:
    """Meaning search + keyword search, merged with Reciprocal Rank Fusion."""
    model = get_model()
    query_vector = model.encode(query).tolist()
    db = lancedb.connect(str(DB_PATH))
    table = db.open_table("runbooks")

    vector_hits = table.search(query_vector).limit(pool).to_list()
    keyword_hits = (
        table.search(query, query_type="fts", fts_columns="search_text")
        .limit(pool)
        .to_list()
    )

    scores: dict[tuple, float] = {}
    rows: dict[tuple, dict] = {}
    for hits in (vector_hits, keyword_hits):
        for rank, row in enumerate(hits):
            key = (row["document"], row["section"])
            scores[key] = scores.get(key, 0.0) + 1.0 / (60 + rank + 1)
            rows[key] = row

    best = sorted(scores, key=scores.get, reverse=True)[:top_k]
    return [rows[k] for k in best]