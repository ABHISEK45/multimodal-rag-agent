import csv
import io
import os
import re

from google import genai
from google.genai import types
from PIL import Image
from pypdf import PdfReader

from app.schemas import AppError

# ---- Settings: every model name and limit lives here ----
EMBED_MODEL = "gemini-embedding-2"
EMBED_DIM = 768
ANSWER_MODELS = {  # one model per provider; each is enabled only when its API key is set
    "gemini": "gemini-3.5-flash-lite",  # alternative: "gemini-3.8-flash"
    "openai": "gpt-6-luna",
    "claude": "claude-haiku-5-5",
}
EMBED_BATCH = 20  # texts per embedding request (the model allows 8,192 tokens per request)
CHUNK_SIZE = 800  # characters
CHUNK_OVERLAP = 150  # characters
TOP_K = 5
MIN_SCORE = 0.5  # cosine similarity below this counts as "not relevant" (from one check; the eval will tune it)
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_FILES = 5  # per session
MAX_PDF_PAGES = 30  # per session
FILE_TYPES = (".pdf", ".txt", ".csv")
IMAGE_TYPES = (".png", ".jpg", ".jpeg")
IMAGE_PX = 768  # stored copy of each image: used as the thumbnail and sent to the answer model
NOT_FOUND = "I couldn't find that in your documents."

PROMPT = """Answer the question using only the numbered sources below.
Cite every fact with its source number in square brackets, like [1] or [2].
If the sources do not contain the answer, reply exactly: "{not_found}"

Sources:
{sources}

Question: {question}"""


def extract(file_name: str, data: bytes) -> list[tuple[int | None, str]]:
    """Return (page, text) pairs for an uploaded file. Page is None for TXT and CSV."""
    name = file_name.lower()
    if not name.endswith(FILE_TYPES):
        raise AppError(400, "Unsupported file type. Upload a PDF, TXT, CSV, PNG or JPG file.")
    if name.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(data))
            if len(reader.pages) > MAX_PDF_PAGES:
                raise AppError(400, f"PDFs can have at most {MAX_PDF_PAGES} pages.")
            return [(i, page.extract_text() or "") for i, page in enumerate(reader.pages, 1)]
        except AppError:
            raise
        except Exception:
            raise AppError(400, "This PDF could not be read. It may be damaged or encrypted.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise AppError(400, "Text and CSV files must be UTF-8 encoded.")
    if name.endswith(".csv"):
        text = "\n".join(" ".join(row) for row in csv.reader(io.StringIO(text)))
    return [(None, text)]


def load_image(data: bytes) -> bytes:
    """Check that the upload is a real PNG or JPEG and return a downscaled JPEG copy."""
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in ("PNG", "JPEG"):
            raise ValueError(image.format)
        image = image.convert("RGB")
        image.thumbnail((IMAGE_PX, IMAGE_PX))
    except Exception:
        raise AppError(400, "This image could not be read. Upload a PNG or JPG file.")
    out = io.BytesIO()
    image.save(out, "JPEG", quality=80)
    return out.getvalue()


def chunk_text(text: str) -> list[str]:
    """Split text on paragraphs and sentences into ~CHUNK_SIZE pieces with sentence overlap."""
    parts = [" ".join(p.split()) for p in re.split(r"(?<=[.!?])\s+|\n\s*\n", text)]
    pieces = [p[i : i + CHUNK_SIZE] for p in parts if p for i in range(0, len(p), CHUNK_SIZE)]
    chunks, current = [], []
    for piece in pieces:
        if current and len(" ".join(current + [piece])) > CHUNK_SIZE:
            chunks.append(" ".join(current))
            overlap = []
            for sentence in reversed(current):
                if len(" ".join([sentence] + overlap)) > CHUNK_OVERLAP:
                    break
                overlap.insert(0, sentence)
            current = overlap
        current.append(piece)
    if current:
        chunks.append(" ".join(current))
    return chunks


def gemini() -> genai.Client:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise AppError(503, "The Gemini API key is not configured on the server.")
    return genai.Client(api_key=key)


def embed(texts: list[str], title: str | None = None) -> list[list[float]]:
    """Embed documents (with a title) or a query (title None), in batches."""
    if title is None:
        texts = [f"task: question answering | query: {t}" for t in texts]
    else:
        texts = [f"title: {title} | text: {t}" for t in texts]
    client, vectors = gemini(), []
    for i in range(0, len(texts), EMBED_BATCH):
        result = client.models.embed_content(
            model=EMBED_MODEL,
            contents=[types.Content(parts=[types.Part.from_text(text=t)]) for t in texts[i : i + EMBED_BATCH]],
            config=types.EmbedContentConfig(output_dimensionality=EMBED_DIM),
        )
        vectors += [e.values for e in result.embeddings]
    return vectors


def embed_image(title: str, jpeg: bytes) -> list[float]:
    """Embed an image (with its file name) into the same vector space as the text."""
    content = types.Content(
        parts=[types.Part.from_text(text=f"title: {title}"), types.Part.from_bytes(data=jpeg, mime_type="image/jpeg")]
    )
    client = gemini()
    result = client.models.embed_content(
        model=EMBED_MODEL, contents=[content], config=types.EmbedContentConfig(output_dimensionality=EMBED_DIM)
    )
    return result.embeddings[0].values


def build_prompt(question: str, hits: list[dict]) -> str:
    """Number the sources; images are attached to the model call in the same order."""
    sources, images = [], 0
    for n, h in enumerate(hits, 1):
        if h["kind"] == "image":
            images += 1
            sources.append(f"[{n}] {h['file_name']}\n(attached image {images})")
        else:
            page = f", page {h['page']}" if h["page"] else ""
            sources.append(f"[{n}] {h['file_name']}{page}\n{h['content']}")
    sources = "\n\n".join(sources)
    return PROMPT.format(not_found=NOT_FOUND, sources=sources, question=question)

