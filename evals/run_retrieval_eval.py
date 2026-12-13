import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from rag.store import build_index, search, search_hybrid

print("Rebuilding index...")
build_index()

questions_file = Path(__file__).resolve().parent / "datasets" / "retrieval_questions.json"
tests = json.loads(questions_file.read_text(encoding="utf-8"))

for name, fn in [("MEANING ONLY", search), ("HYBRID", search_hybrid)]:
    top1 = top3 = 0
    print(f"\n===== {name} =====")
    for t in tests:
        docs = [r["document"] for r in fn(t["question"], top_k=3)]
        hit1 = docs[0] == t["expected"]
        hit3 = t["expected"] in docs
        top1 += hit1
        top3 += hit3
        print(f"top1={'yes' if hit1 else 'no '}  {t['question'][:65]}")
        if not hit1:
            print(f"      expected {t['expected']}, got {docs}")
    print(f"Top-1: {top1} of {len(tests)}   Top-3: {top3} of {len(tests)}")