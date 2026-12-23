from fastapi.testclient import TestClient

from backend.app.main import create_app


def test_api_end_to_end(agent):
    with TestClient(create_app(agent)) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok" and health["chunks"] == len(agent.chunks)

        docs = client.get("/api/documents").json()
        assert any(d["doc_id"] == "vendor_faq_upload" and d["trusted"] is False for d in docs)

        res = client.post("/api/ask", json={"question": "What is the 401k match?"})
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "answered" and "4% of salary" in body["answer"]

        fb = client.post("/api/feedback", json={"query_id": body["query_id"], "helpful": True})
        assert fb.status_code == 200
        assert client.post("/api/feedback", json={"query_id": 99999, "helpful": True}).status_code == 404
        assert client.get("/api/metrics").json()["feedback"] >= 1


def test_api_rejects_oversized_question(agent):
    with TestClient(create_app(agent)) as client:
        assert client.post("/api/ask", json={"question": "x" * 2001}).status_code == 422
