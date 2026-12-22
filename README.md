# Multimodal RAG Assistant

[![CI](https://github.com/ABHISEK45/multimodal-rag-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/ABHISEK45/multimodal-rag-agent/actions/workflows/ci.yml)

Upload PDFs, text files, CSVs and images, pick a model, and ask questions. Answers are grounded in your files, with numbered source citations (file and page) and thumbnails for images.

**Live demo:** https://multimodal-rag-4uv6.onrender.com (Render free plan: the first request after a quiet spell can take about a minute while the backend wakes up)

![Screenshot: a question about the NASA sample document answered with a cited page](docs/screenshot.png)

## How it works

```
React (Vite, TypeScript) ──HTTP──▶ FastAPI ──▶ Gemini embeddings (gemini-embedding-2, 768 dims)
                                      │
                                      ├──▶ Postgres + pgvector (Neon): chunks, thumbnails, HNSW cosine index
                                      └──▶ one answer call: Gemini, OpenAI or Claude (enabled by API key)
```

1. **Upload:** files are read in memory (never written to disk). PDFs are split per page, then into ~800-character chunks on sentence boundaries with overlap; every chunk keeps its file name and page. Images are checked with Pillow, stored as a 768 px JPEG copy, and embedded with the same multimodal model, so a text question can retrieve an image. Embedding calls are batched.
2. **Ask:** the question is embedded, the 5 closest chunks of *your session* are fetched from pgvector, and chunks below a cosine similarity of 0.65 are dropped. If nothing is left, the app replies "I couldn't find that in your documents." without calling a model. Otherwise one model call gets the numbered sources (and any retrieved images) and must cite them as [1], [2].
3. **Sessions:** the browser keeps a random session id in `localStorage`; every query is filtered by it. Rows older than 24 hours are deleted on each upload.

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Health check |
| `GET /providers` | Models whose API key is set |
| `POST /upload` | Form fields `session_id`, `file` |
| `POST /ask` | JSON `session_id`, `question`, `provider` → answer and cited sources |
| `GET /files?session_id=` | Your uploaded file names |
| `DELETE /files/{name}?session_id=` | Remove one file |
| `POST /clear` | JSON `session_id`: remove all your files |

Code: `backend/app/` (`main.py`, `schemas.py`, `rag.py`, `providers.py`, `store.py`; all model names and limits are in the settings block at the top of `rag.py`) and `frontend/src/` (`App.tsx`, `api.ts`, `styles.css`).

## Models

| Use | Model | Enabled when |
| --- | --- | --- |
| Embeddings (text and images) | `gemini-embedding-2` | always (needs `GEMINI_API_KEY`) |
| Answers | `gemini-3.5-flash-lite` | `GEMINI_API_KEY` is set |
| Answers | `gpt-6-luna` | `OPENAI_API_KEY` is set |
| Answers | `claude-haiku-5-5` | `ANTHROPIC_API_KEY` is set |

The model dropdown only lists providers whose key is set. The OpenAI and Claude adapters are covered by tests with mocked SDK clients only; they have not been run against the real APIs.

## Limits

- 10 MB per file; PDF, TXT, CSV, PNG and JPG only
- 5 files and 30 PDF pages per session
- 500-character questions
- One model call per question; uploaded data is deleted after 24 hours

## Evaluation

`backend/eval/` has 15 questions about the sample document, each with the page that answers it. `eval_retrieval.py` embeds the document's chunks and the questions (embedding calls only) and checks whether a top-3 chunk comes from the right page.

Result (run once, 22 Dec 2026, 20 chunks):

| Metric | Result |
| --- | --- |
| hit@3 | **15/15 (100%)** |
| hit@1 | 15/15 (100%) |
| Top-1 similarity, answerable questions | 0.765 – 0.817 |
| Top-1 similarity, 5 off-topic questions | 0.481 – 0.555 |

The 0.65 relevance cutoff sits between those two ranges (and between the 0.70-or-higher relevant and 0.62-or-lower unrelated scores seen in the manual checks during development). This is a small sanity check, not a benchmark: one 4-page document and questions written by the author after reading it.

## Run locally

You need Python 3.11, Node 22 and a Postgres database with the `vector` extension (a free [Neon](https://neon.tech) project works).

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then fill in GEMINI_API_KEY and DATABASE_URL
uvicorn app.main:app --reload # http://localhost:8000/docs

# frontend (second terminal)
cd frontend
npm ci
cp .env.example .env.local    # VITE_API_URL=http://localhost:8000
npm run dev                   # http://localhost:5173
```

### Environment variables

| Variable | Where | Required | Meaning |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | backend | yes | Gemini key for embeddings and Gemini answers |
| `DATABASE_URL` | backend | yes | Postgres connection string (pgvector is enabled on startup) |
| `FRONTEND_URL` | backend | yes in production | Origin allowed by CORS, default `http://localhost:5173` |
| `OPENAI_API_KEY` | backend | no | Adds OpenAI to the model list |
| `ANTHROPIC_API_KEY` | backend | no | Adds Claude to the model list |
| `VITE_API_URL` | frontend (build time) | yes | Backend URL |

### Tests and eval

```bash
cd backend
pip install pytest httpx
DATABASE_URL=postgresql://... python -m pytest   # 13 tests, all model APIs mocked
python -m eval.eval_retrieval                     # real Gemini embedding calls
```

GitHub Actions runs the tests on every push and pull request against a `pgvector/pgvector:pg17` service.

## Deploy

See [docs/DEPLOY.md](docs/DEPLOY.md) for Neon, Render (backend) and a Render Static Site (frontend), all on free plans.

## Limitations

- **Privacy:** on the Gemini free tier, Google may use inputs to improve its products. Don't upload private or sensitive documents to a deployment that uses a free-tier key.
- No OCR: scanned PDFs without a text layer are rejected, and images inside PDFs are not indexed (only standalone PNG/JPG uploads are).
- No accounts: isolation is a random session id in the browser; clearing site data loses access to your files (they still expire after 24 hours).
- The relevance cutoff was tuned on a small sample and may need adjusting for other documents.
- The free backend sleeps when idle, so the first request after a while is slow.

## Sample document

The "Try a sample document" button uploads NASA's *Space Launch System* fact sheet (FS-2023-05-119-MSFC, June 2023, NASA Marshall Space Flight Center), a NASA publication. Source: <https://www.nasa.gov/wp-content/uploads/2023/07/0080-sls-fact-sheet-jun2023-508-1.pdf>. The 44 MB original was re-compressed to 400 KB (images downsampled; text unchanged).
