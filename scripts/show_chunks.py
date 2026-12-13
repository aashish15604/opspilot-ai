import sys
from pathlib import Path

# let Python find our "rag" folder
sys.path.append(str(Path(__file__).resolve().parent.parent))

from rag.chunking import chunk_all_runbooks

folder = Path(__file__).resolve().parent.parent / "data" / "runbooks"
chunks = chunk_all_runbooks(folder)

print(f"Total chunks: {len(chunks)}\n")
for c in chunks:
    print(f"[{c.document}] > [{c.section}]  ({len(c.text)} characters)")