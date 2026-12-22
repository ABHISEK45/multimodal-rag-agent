import io

from PIL import Image

A = "session-aaaa"


def png(width=2000, height=1000):
    out = io.BytesIO()
    Image.new("RGB", (width, height), "orange").save(out, "PNG")
    return out.getvalue()


def test_image_is_stored_retrieved_and_sent_to_the_model(client, calls):
    response = client.post("/upload", data={"session_id": A}, files={"file": ("rainfall_chart.png", png())})
    assert response.json() == {"file_name": "rainfall_chart.png", "chunks": 1}
    body = client.post("/ask", json={"session_id": A, "question": "What does the rainfall chart show?"}).json()
    [source] = body["sources"]
    assert source["kind"] == "image"
    assert source["thumbnail"].startswith("data:image/jpeg;base64,")
    assert "(attached image 1)" in calls[0]
    [(mime, data)] = calls.images
    assert mime == "image/jpeg"
    assert max(Image.open(io.BytesIO(data)).size) == 768  # downscaled copy, not the original


def test_fake_image_is_rejected(client):
    response = client.post("/upload", data={"session_id": A}, files={"file": ("photo.jpg", b"not an image")})
    assert response.status_code == 400
    assert "image" in response.json()["detail"]
