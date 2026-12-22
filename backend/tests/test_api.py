import io

from pypdf import PdfWriter

from app import rag

A, B = "session-aaaa", "session-bbbb"
FRANCE = b"France is a country in Europe. The capital of France is Paris. Paris has the Eiffel Tower."


def upload(client, session, name, data):
    return client.post("/upload", data={"session_id": session}, files={"file": (name, data)})


def ask(client, session, question):
    return client.post("/ask", json={"session_id": session, "question": question})


def test_chunking_keeps_sentences_and_overlaps():
    text = " ".join(f"Sentence number {i} is here." for i in range(100))
    chunks = rag.chunk_text(text)
    assert len(chunks) > 1
    assert all(len(c) <= rag.CHUNK_SIZE for c in chunks)
    assert all(c.endswith(".") for c in chunks)
    assert chunks[1].split(".")[0] in chunks[0]  # the next chunk starts with overlap


def test_upload_and_ask_returns_cited_sources(client, calls):
    assert upload(client, A, "france.txt", FRANCE).json() == {"file_name": "france.txt", "chunks": 1}
    body = ask(client, A, "What is the capital of France?").json()
    assert body["answer"] == "Paris is the capital of France [1]."
    assert body["sources"][0]["number"] == 1
    assert body["sources"][0]["file_name"] == "france.txt"
    assert "[1] france.txt\n" in calls[0]


def test_sessions_are_isolated(client, calls):
    upload(client, A, "france.txt", FRANCE)
    assert ask(client, B, "What is the capital of France?").json() == {"answer": rag.NOT_FOUND, "sources": []}
    assert calls == []  # no model call when nothing relevant is found
    upload(client, B, "germany.txt", b"The capital of Germany is Berlin.")
    sources = ask(client, B, "What is the capital of France?").json()["sources"]
    assert [s["file_name"] for s in sources] == ["germany.txt"]


def test_unrelated_question_is_not_found(client, calls):
    upload(client, A, "france.txt", FRANCE)
    assert ask(client, A, "How do volcanoes erupt?").json()["answer"] == rag.NOT_FOUND
    assert calls == []


def test_bad_files_get_clear_errors(client):
    blank = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.write(blank)
    cases = {
        "notes.docx": b"hello",
        "broken.PDF": b"not a pdf",
        "latin1.txt": "café".encode("latin-1"),
        "empty.txt": b"",
        "scan.pdf": blank.getvalue(),
    }
    for name, data in cases.items():
        response = upload(client, A, name, data)
        assert response.status_code == 400, name
        assert response.json()["detail"]


def test_limits(client):
    assert ask(client, A, "x" * 501).status_code == 422
    assert upload(client, A, "big.txt", b"a" * (rag.MAX_FILE_BYTES + 1)).status_code == 413
    for i in range(rag.MAX_FILES):
        assert upload(client, A, f"f{i}.csv", b"city,country\nParis,France\n").status_code == 200
    assert upload(client, A, "one-more.txt", FRANCE).status_code == 400


def test_same_name_replaces_and_remove_file(client):
    upload(client, A, "france.txt", FRANCE)
    upload(client, A, "france.txt", FRANCE)
    upload(client, A, "other.txt", b"Volcanoes erupt when magma rises.")
    assert len(ask(client, A, "What is the capital of France?").json()["sources"]) == 1
    assert client.get("/files", params={"session_id": A}).json() == ["france.txt", "other.txt"]
    assert client.delete("/files/france.txt", params={"session_id": A}).json() == {"deleted": 1}
    assert ask(client, A, "What is the capital of France?").json()["sources"] == []
    assert client.post("/clear", json={"session_id": A}).json() == {"deleted": 1}


def test_only_cited_sources_are_returned(client, monkeypatch):
    from app import providers

    upload(client, A, "france.txt", FRANCE)
    upload(client, A, "paris.txt", b"Paris is the capital and largest city of France.")
    upload(client, A, "lyon.txt", b"Lyon is a large city in France, not its capital.")
    monkeypatch.setattr(providers, "generate", lambda provider, prompt, images=(): "Paris [1, 3].")
    sources = ask(client, A, "What is the capital of France?").json()["sources"]
    assert [s["number"] for s in sources] == [1, 3]
