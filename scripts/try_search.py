import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from rag.store import build_index, search

print("Building index (first run downloads the model, please wait)...")
count = build_index()
print(f"Stored {count} chunks.\n")

question = "payment service HTTP 500 errors, database connection timeout, connection pool exhausted"
print(f"Question: {question}\n")

for r in search(question, top_k=3):
    print(f"[{r['document']}] > [{r['section']}]  (distance: {r['_distance']:.3f})")
    print(f"   {r['text'][:100]}...\n")