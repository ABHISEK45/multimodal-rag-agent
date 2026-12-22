from types import SimpleNamespace

from app import providers

IMAGE = ("image/png", b"\x89PNG fake")


def test_providers_listed_only_when_key_is_set(client, monkeypatch):
    assert [p["id"] for p in client.get("/providers").json()] == ["gemini"]
    response = client.post("/ask", json={"session_id": "session-aaaa", "question": "hi", "provider": "openai"})
    assert response.status_code == 400
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    assert [p["id"] for p in client.get("/providers").json()] == ["gemini", "openai", "claude"]


def test_openai_adapter_sends_text_and_images(monkeypatch):
    sent = {}

    class FakeOpenAI:
        def __init__(self, api_key):
            self.responses = SimpleNamespace(create=lambda **kw: sent.update(kw) or SimpleNamespace(output_text=" Hi [1] "))

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(providers, "OpenAI", FakeOpenAI)
    assert providers.generate("openai", "prompt", [IMAGE]) == "Hi [1]"
    content = sent["input"][0]["content"]
    assert sent["model"] == "gpt-6-luna"
    assert content[0] == {"type": "input_text", "text": "prompt"}
    assert content[1]["image_url"].startswith("data:image/png;base64,")


def test_claude_adapter_sends_text_and_images(monkeypatch):
    sent = {}
    reply = SimpleNamespace(content=[SimpleNamespace(type="text", text="Hi [1]")])

    class FakeAnthropic:
        def __init__(self, api_key):
            self.messages = SimpleNamespace(create=lambda **kw: sent.update(kw) or reply)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setattr(providers, "Anthropic", FakeAnthropic)
    assert providers.generate("claude", "prompt", [IMAGE]) == "Hi [1]"
    content = sent["messages"][0]["content"]
    assert sent["model"] == "claude-haiku-5-5"
    assert content[0]["source"]["media_type"] == "image/png"
    assert content[-1] == {"type": "text", "text": "prompt"}
