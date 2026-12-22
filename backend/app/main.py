from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.vectorstore import reset_index
from app.core.retriever import rag_answer
from app.api.upload import router as upload_router


app = FastAPI(title="Enterprise AI Copilot")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/rag")
def rag(question: str, provider: str = "gemini"):
    return rag_answer(question, provider)

app.include_router(upload_router)

@app.post("/clear")
def clear_index():
    reset_index()
    return {"message": "Vector index cleared successfully"}
