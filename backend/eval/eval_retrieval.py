"""Retrieval eval on the sample document: how often a top-3 chunk comes from the page that answers the question.

Uses embedding calls only (no answer model): the document chunks and all questions are embedded in batches.
Run from backend/:  GEMINI_API_KEY=... python -m eval.eval_retrieval
"""

import json
import math
from pathlib import Path

from dotenv import load_dotenv

from app import rag

HERE = Path(__file__).parent


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def main() -> None:
    load_dotenv()
    spec = json.loads((HERE / "questions.json").read_text())
    data = (HERE / spec["document"]).read_bytes()
    chunks = [(page, chunk) for page, text in rag.extract(spec["file_name"], data) for chunk in rag.chunk_text(text)]
    chunk_vectors = rag.embed([text for _, text in chunks], title=spec["file_name"])

    questions = [q["question"] for q in spec["questions"]]
    query_vectors = rag.embed(questions + spec["off_topic"])

    def ranked(vector):
        scores = [(cosine(vector, cv), page) for (page, _), cv in zip(chunks, chunk_vectors)]
        return sorted(scores, reverse=True)

    hits1 = hits3 = 0
    answer_scores = []
    for q, vector in zip(spec["questions"], query_vectors):
        top = ranked(vector)[:3]
        hit3 = any(page in q["pages"] for _, page in top)
        hits1 += top[0][1] in q["pages"]
        hits3 += hit3
        answer_scores.append(top[0][0])
        print(f"{'HIT ' if hit3 else 'MISS'} top pages {[p for _, p in top]} score {top[0][0]:.3f}  {q['question']}")

    off_scores = [ranked(v)[0][0] for v in query_vectors[len(questions):]]
    n = len(questions)
    print(f"\n{len(chunks)} chunks, {n} questions")
    print(f"hit@1: {hits1}/{n} = {hits1 / n:.0%}")
    print(f"hit@3: {hits3}/{n} = {hits3 / n:.0%}")
    print(f"top-1 score, answerable questions: min {min(answer_scores):.3f}, max {max(answer_scores):.3f}")
    print(f"top-1 score, off-topic questions:  min {min(off_scores):.3f}, max {max(off_scores):.3f}")
    print(f"current MIN_SCORE: {rag.MIN_SCORE}")


if __name__ == "__main__":
    main()
