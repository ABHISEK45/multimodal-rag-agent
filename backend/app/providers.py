import base64
import os

from anthropic import Anthropic
from google.genai import types
from openai import OpenAI

from app import rag
from app.schemas import AppError

LABELS = {"gemini": "Gemini", "openai": "OpenAI", "claude": "Claude"}
KEYS = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY", "claude": "ANTHROPIC_API_KEY"}
MAX_OUTPUT_TOKENS = 1024

Image = tuple[str, bytes]  # (mime type, bytes)


def available() -> list[dict]:
    """Providers whose API key is set, in a fixed order with Gemini first."""
    return [
        {"id": p, "label": LABELS[p], "model": rag.ANSWER_MODELS[p]}
        for p in rag.ANSWER_MODELS
        if os.getenv(KEYS[p])
    ]


def generate(provider: str, prompt: str, images: list[Image] = ()) -> str:
    """One model call: the prompt plus any images, answered by the chosen provider."""
    if provider not in [p["id"] for p in available()]:
        raise AppError(400, f"The model '{provider}' is not configured on this server.")
    adapter = {"gemini": _gemini, "openai": _openai, "claude": _claude}[provider]
    return adapter(rag.ANSWER_MODELS[provider], prompt, images).strip() or rag.NOT_FOUND


def _gemini(model: str, prompt: str, images: list[Image]) -> str:
    client = rag.gemini()  # keep a reference: the SDK closes its HTTP client when the Client is freed
    parts = [prompt] + [types.Part.from_bytes(data=data, mime_type=mime) for mime, data in images]
    response = client.models.generate_content(
        model=model, contents=parts, config=types.GenerateContentConfig(max_output_tokens=MAX_OUTPUT_TOKENS)
    )
    return response.text or ""


def _openai(model: str, prompt: str, images: list[Image]) -> str:
    content = [{"type": "input_text", "text": prompt}] + [
        {"type": "input_image", "image_url": f"data:{mime};base64,{base64.b64encode(data).decode()}"}
        for mime, data in images
    ]
    response = OpenAI(api_key=os.environ[KEYS["openai"]]).responses.create(
        model=model,
        input=[{"role": "user", "content": content}],
        reasoning={"effort": "low"},
        max_output_tokens=MAX_OUTPUT_TOKENS,
    )
    return response.output_text


def _claude(model: str, prompt: str, images: list[Image]) -> str:
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(data).decode()}}
        for mime, data in images
    ] + [{"type": "text", "text": prompt}]
    response = Anthropic(api_key=os.environ[KEYS["claude"]]).messages.create(
        model=model, max_tokens=MAX_OUTPUT_TOKENS, messages=[{"role": "user", "content": content}]
    )
    return "".join(block.text for block in response.content if block.type == "text")
