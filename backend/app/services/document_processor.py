import csv
import io
from pypdf import PdfReader


def extract_text(filename: str, data: bytes) -> str:
    """Extract text from an uploaded file held in memory."""
    name = filename.lower()

    if name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        return "".join(page.extract_text() or "" for page in reader.pages)

    elif name.endswith(".txt"):
        return data.decode("utf-8", errors="replace")

    elif name.endswith(".csv"):
        rows = csv.reader(io.StringIO(data.decode("utf-8", errors="replace")))
        return "".join(" ".join(row) + "\n" for row in rows)

    else:
        raise ValueError("Unsupported file type")
