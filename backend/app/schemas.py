from typing import Annotated

from pydantic import BaseModel, Field

SESSION_PATTERN = r"^[A-Za-z0-9_-]{8,64}$"
SessionId = Annotated[str, Field(pattern=SESSION_PATTERN)]


class AppError(Exception):
    """An error with an HTTP status and a message safe to show to users."""

    def __init__(self, status: int, message: str):
        self.status, self.message = status, message


class AskRequest(BaseModel):
    session_id: SessionId
    question: str = Field(min_length=1, max_length=500)
    provider: str = "gemini"


class ClearRequest(BaseModel):
    session_id: SessionId


class Source(BaseModel):
    number: int
    file_name: str
    page: int | None
    kind: str
    snippet: str
    thumbnail: str | None = None  # data URL of the image, for image sources


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]


class UploadResponse(BaseModel):
    file_name: str
    chunks: int
