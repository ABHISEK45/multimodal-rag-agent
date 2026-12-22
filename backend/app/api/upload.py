from fastapi import APIRouter, UploadFile, File, HTTPException
from app.services.document_processor import extract_text
from app.services.chunking import chunk_text
from app.core.embeddings import create_embedding
from app.core.vectorstore import add_texts_with_embeddings

router = APIRouter()


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):

    # Read the file in memory (never written to disk)
    data = await file.read()

    # Extract text
    try:
        text = extract_text(file.filename or "", data)
    except ValueError:
        raise HTTPException(400, "Unsupported file type. Use PDF, TXT or CSV.")

    # Chunk
    chunks = chunk_text(text)
    if not chunks:
        raise HTTPException(400, "No text found in this file (scanned PDFs are not supported).")

    # Embed
    embeddings = [create_embedding(chunk) for chunk in chunks]

    # Store in FAISS
    add_texts_with_embeddings(chunks, embeddings)

    return {"message": "Document uploaded and indexed successfully"}
