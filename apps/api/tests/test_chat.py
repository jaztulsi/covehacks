from fastapi.testclient import TestClient

from mira.main import create_app


def test_chat_safety_path_end_to_end() -> None:
    # Runs with no Gemini key: the safety pre-filter escalates without any LLM.
    with TestClient(create_app()) as client:
        response = client.post("/v1/chat", json={"message": "Help, I have fallen"})
    assert response.status_code == 200
    body = response.json()
    assert body["follow_up_required"] is True
    assert body["tools_called"][0]["tool"] == "escalate"
    assert body["confidence"] == 1.0


def test_chat_rejects_empty_message() -> None:
    with TestClient(create_app()) as client:
        assert client.post("/v1/chat", json={"message": ""}).status_code == 422
