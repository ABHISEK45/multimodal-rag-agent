import base64
import os
import re
from contextlib import asynccontextmanager
from typing import Annotated

import anthropic
import openai
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from google.genai import errors as genai_errors

from app import providers, rag, store
from app.schemas import SESSION_PATTERN, AppError, AskRequest, AskResponse, ClearRequest, Source, UploadResponse

load_dotenv()

SessionForm = Annotated[str, Form(pattern=SESSION_PATTERN)]
SessionQuery = Annotated[str, Query(pattern=SESSION_PATTERN)]


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        store.connect().close()  # create the table and index on startup
    except AppError as e:
        print(f"Database not ready at startup: {e.message}")
    yield


app = FastAPI(title="Multimodal RAG Assistant", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_URL", "http://localhost:5173")],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(AppError)
async def app_error(request, e: AppError):
    return JSONResponse({"detail": e.message}, status_code=e.status)


@app.exception_handler(genai_errors.APIError)
@app.exception_handler(openai.APIError)
@app.exception_handler(anthropic.APIError)
async def model_error(request, e: Exception):
    if 429 in (getattr(e, "code", None), getattr(e, "status_code", None)):
        return JSONResponse({"detail": "The model's quota or rate limit was reached. Please try again later."}, 429)
    return JSONResponse({"detail": "The model service returned an error. Please try again."}, 502)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/providers")
def list_providers():
    return providers.available()


@app.post("/upload", response_model=UploadResponse)
async def upload(session_id: SessionForm, file: UploadFile = File(...)):
    data = await file.read(rag.MAX_FILE_BYTES + 1)
    if len(data) > rag.MAX_FILE_BYTES:
        raise AppError(413, "Files can be at most 10 MB.")
    name = os.path.basename(file.filename or "").strip()
    if not name:
        raise AppError(400, "The file has no name.")
    others = {f: n for f, n in store.file_pages(session_id).items() if f != name}
    if len(others) >= rag.MAX_FILES:
        raise AppError(400, f"You can upload at most {rag.MAX_FILES} files. Remove one first.")
    if name.lower().endswith(rag.IMAGE_TYPES):
        image = rag.load_image(data)
        rows = [(None, "image", f"Image: {name}", image)]
        vectors = [rag.embed_image(name, image)]
    else:
        pages = rag.extract(name, data)
        if name.lower().endswith(".pdf") and sum(others.values()) + len(pages) > rag.MAX_PDF_PAGES:
            raise AppError(400, f"Your PDFs can have at most {rag.MAX_PDF_PAGES} pages in total.")
        rows = [(page, "text", chunk, None) for page, text in pages for chunk in rag.chunk_text(text)]
        if not rows:
            raise AppError(400, "No text found in this file. Scanned PDFs without a text layer are not supported.")
        vectors = rag.embed([row[2] for row in rows], title=name)
    store.replace_file(session_id, name, rows, vectors)
    return UploadResponse(file_name=name, chunks=len(rows))


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest):
    if body.provider not in [p["id"] for p in providers.available()]:
        raise AppError(400, f"The model '{body.provider}' is not configured on this server.")
    [vector] = rag.embed([body.question])
    hits = [h for h in store.search(body.session_id, vector, rag.TOP_K) if h["score"] >= rag.MIN_SCORE]
    if not hits:
        return AskResponse(answer=rag.NOT_FOUND, sources=[])
    images = [("image/jpeg", h["thumbnail"]) for h in hits if h["kind"] == "image"]
    answer = providers.generate(body.provider, rag.build_prompt(body.question, hits), images)
    if answer == rag.NOT_FOUND:
        return AskResponse(answer=answer, sources=[])
    sources = [
        Source(
            number=n,
            file_name=h["file_name"],
            page=h["page"],
            kind=h["kind"],
            snippet="" if h["kind"] == "image" else h["content"][:300],
            thumbnail=f"data:image/jpeg;base64,{base64.b64encode(h['thumbnail']).decode()}" if h["thumbnail"] else None,
        )
        for n, h in enumerate(hits, 1)
    ]
    cited = {int(n) for group in re.findall(r"\[([\d,\s]+)\]", answer) for n in re.findall(r"\d+", group)}
    return AskResponse(answer=answer, sources=[s for s in sources if s.number in cited] or sources)


@app.get("/files")
def list_files(session_id: SessionQuery):
    return sorted(store.file_pages(session_id))


@app.delete("/files/{file_name}")
def delete_file(file_name: str, session_id: SessionQuery):
    return {"deleted": store.delete_file(session_id, file_name)}


@app.post("/clear")
def clear(body: ClearRequest):
    return {"deleted": store.clear_session(body.session_id)}
