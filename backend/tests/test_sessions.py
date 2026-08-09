from fastapi.testclient import TestClient

from app.main import app
from app.services import db_service

client = TestClient(app)


# ---------- db_service unit tests ----------

def test_create_and_get_session():
    session = db_service.create_session()
    fetched = db_service.get_session(session["id"])
    assert fetched is not None
    assert fetched["id"] == session["id"]
    assert fetched["created_at"] == session["created_at"]


def test_get_session_returns_none_for_unknown_id():
    assert db_service.get_session("no-such-session") is None


def test_add_and_list_document_metadata():
    session = db_service.create_session()
    document_id = db_service.new_document_id()
    db_service.add_document(
        document_id, session["id"], "report.pdf", f"uploads/{document_id}_report.pdf",
        status="indexed", pages=5, total_chunks=8, size_bytes=1234,
    )
    docs = db_service.list_documents(session["id"])
    assert len(docs) == 1
    assert docs[0]["filename"] == "report.pdf"
    assert docs[0]["status"] == "indexed"
    assert docs[0]["pages"] == 5


def test_count_documents_and_indexed_documents():
    session = db_service.create_session()
    doc_1, doc_2 = db_service.new_document_id(), db_service.new_document_id()
    db_service.add_document(doc_1, session["id"], "a.pdf", "a", status="indexed", size_bytes=1)
    db_service.add_document(doc_2, session["id"], "b.pdf", "b", status="no_extractable_text", size_bytes=1)
    assert db_service.count_documents(session["id"]) == 2
    assert db_service.count_indexed_documents(session["id"]) == 1


def test_remove_document():
    session = db_service.create_session()
    document_id = db_service.new_document_id()
    db_service.add_document(document_id, session["id"], "a.pdf", "a", status="indexed", size_bytes=1)
    db_service.remove_document(document_id)
    assert db_service.list_documents(session["id"]) == []
    assert db_service.get_document(document_id) is None


def test_save_and_list_messages():
    session = db_service.create_session()
    db_service.add_message(session["id"], "user", "What is X?")
    db_service.add_message(session["id"], "assistant", "X is Y.", sources=[{"filename": "a.pdf", "page_start": 1, "page_end": 1}])

    messages = db_service.list_messages(session["id"])
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "What is X?"
    assert messages[0]["sources"] == []
    assert messages[1]["sources"] == [{"filename": "a.pdf", "page_start": 1, "page_end": 1}]


def test_session_data_is_isolated_between_sessions():
    session_a = db_service.create_session()
    session_b = db_service.create_session()

    db_service.add_document("doc-a", session_a["id"], "a.pdf", "a", status="indexed", size_bytes=1)
    db_service.add_message(session_a["id"], "user", "hello from A")

    db_service.add_document("doc-b", session_b["id"], "b.pdf", "b", status="indexed", size_bytes=1)
    db_service.add_message(session_b["id"], "user", "hello from B")

    docs_a = db_service.list_documents(session_a["id"])
    docs_b = db_service.list_documents(session_b["id"])
    assert [d["filename"] for d in docs_a] == ["a.pdf"]
    assert [d["filename"] for d in docs_b] == ["b.pdf"]

    messages_a = db_service.list_messages(session_a["id"])
    messages_b = db_service.list_messages(session_b["id"])
    assert [m["content"] for m in messages_a] == ["hello from A"]
    assert [m["content"] for m in messages_b] == ["hello from B"]


# ---------- HTTP-level session lifecycle (simulates a browser refresh) ----------

def test_get_unknown_session_returns_404():
    response = client.get("/session/does-not-exist")
    assert response.status_code == 404


def test_session_survives_a_simulated_browser_refresh():
    create_response = client.post("/session")
    session_id = create_response.json()["session_id"]

    db_service.add_message(session_id, "user", "hi")
    db_service.add_message(session_id, "assistant", "hello")

    # "Refresh" == the frontend re-fetching the same session_id from scratch.
    refreshed = client.get(f"/session/{session_id}")
    assert refreshed.status_code == 200
    body = refreshed.json()
    assert body["session_id"] == session_id
    assert [m["content"] for m in body["messages"]] == ["hi", "hello"]
    assert body["documents"] == []
