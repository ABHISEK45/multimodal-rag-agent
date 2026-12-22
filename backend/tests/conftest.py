import hashlib
import math
import os
import re

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres")
os.environ["GEMINI_API_KEY"] = "test-key"  # never used: all model calls are mocked
os.environ.pop("OPENAI_API_KEY", None)
os.environ.pop("ANTHROPIC_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402

from app import providers, rag, store  # noqa: E402
from app.main import app  # noqa: E402


def fake_vector(text: str) -> list[float]:
    """Bag-of-words hash vector: texts sharing words get a high cosine similarity."""
    vec = [0.0] * rag.EMBED_DIM
    for word in re.findall(r"[a-z0-9]+", text.lower().split("text:")[-1].split("query:")[-1]):
        if len(word) > 3:
            vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % rag.EMBED_DIM] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm if any(vec) else 1e-6 for v in vec]


class Calls(list):
    """Prompts sent to the answer model; .images holds the images sent with them."""


@pytest.fixture
def calls(monkeypatch):
    """Mock every model call and record the prompts sent to the answer model."""
    prompts, images = Calls(), []
    monkeypatch.setattr(rag, "MIN_SCORE", 0.2)  # the real threshold is tuned for Gemini vectors
    monkeypatch.setattr(rag, "embed", lambda texts, title=None: [fake_vector(t) for t in texts])
    monkeypatch.setattr(rag, "embed_image", lambda title, jpeg: fake_vector(title.replace("_", " ")))

    def fake_generate(provider, prompt, images_sent=()):
        prompts.append(prompt)
        images.extend(images_sent)
        return "Paris is the capital of France [1]."

    monkeypatch.setattr(providers, "generate", fake_generate)
    prompts.images = images
    return prompts


@pytest.fixture
def client(calls):
    with TestClient(app) as c:
        with store.connect() as conn:
            conn.execute("TRUNCATE chunks")
        yield c
