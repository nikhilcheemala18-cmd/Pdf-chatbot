import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.chunk_service import chunk_text
from app.services.pdf_service import extract_pdf_text
from app.services.retrieval_service import retrieve_documents
from app.services.vector_store_service import get_vector_store
from tests.pdf_helpers import render_pdf, wrap_text

client = TestClient(app)

FILLER = wrap_text(
    "Lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod "
    "tempor incididunt ut labore et dolore magna aliqua. " * 6
)
QUESTION_LINE = "Question: What is X and why is it important?"
ANSWER_LINE = "X is important because it directly impacts system reliability and cost."


def page_boundary_pdf_bytes():
    page1 = FILLER + [QUESTION_LINE]
    page2 = [ANSWER_LINE] + FILLER
    return render_pdf([page1, page2])


def create_session():
    response = client.post("/session")
    assert response.status_code == 200
    return response.json()["session_id"]


def upload(session_id, filename, pdf_bytes):
    return client.post(
        "/upload",
        data={"session_id": session_id},
        files={"file": (filename, pdf_bytes, "application/pdf")},
    )


# ---------- extraction ----------

def test_multi_page_extraction_preserves_page_numbers():
    pdf_bytes = render_pdf([["PAGE_ONE_MARKER"], ["PAGE_TWO_MARKER"], ["PAGE_THREE_MARKER"]])
    tmp_path = "tests/_tmp_multi_page.pdf"
    with open(tmp_path, "wb") as f:
        f.write(pdf_bytes)
    try:
        data = extract_pdf_text(tmp_path)
        assert data["pages"] == 3
        assert "PAGE_ONE_MARKER" in data["page_data"][0]["text"]
        assert "PAGE_TWO_MARKER" in data["page_data"][1]["text"]
        assert "PAGE_THREE_MARKER" in data["page_data"][2]["text"]
    finally:
        os.remove(tmp_path)


# ---------- chunking: the page-boundary fix ----------

def test_chunk_crossing_page_boundary_keeps_question_and_answer_together():
    page_data = [
        {"page": 1, "text": " ".join(FILLER) + " " + QUESTION_LINE},
        {"page": 2, "text": ANSWER_LINE + " " + " ".join(FILLER)},
    ]
    docs = chunk_text(page_data, "qa.pdf")

    crossing_chunks = [d for d in docs if QUESTION_LINE in d.page_content and ANSWER_LINE in d.page_content]
    assert crossing_chunks, "expected at least one chunk spanning the question and its cross-page answer"
    assert crossing_chunks[0].metadata["page_start"] == 1
    assert crossing_chunks[0].metadata["page_end"] == 2


def test_chunk_metadata_preserved_and_pages_ordered():
    page_data = [
        {"page": 1, "text": " ".join(FILLER)},
        {"page": 2, "text": " ".join(FILLER)},
    ]
    docs = chunk_text(page_data, "doc.pdf")
    assert docs, "expected at least one chunk"
    for i, doc in enumerate(docs, start=1):
        assert doc.metadata["source"] == "doc.pdf"
        assert doc.metadata["chunk"] == i
        assert doc.metadata["page_start"] <= doc.metadata["page_end"]


def test_chunk_text_handles_blank_pages_without_crashing():
    page_data = [{"page": 1, "text": ""}, {"page": 2, "text": None}]
    docs = chunk_text(page_data, "blank.pdf")
    assert docs == []


def test_chunking_does_not_produce_excessive_duplicate_chunks():
    page_data = [{"page": i, "text": " ".join(FILLER)} for i in range(1, 16)]
    docs = chunk_text(page_data, "large.pdf")
    total_chars = sum(len(p["text"]) for p in page_data)
    # With 1000-char chunks and 200-char overlap, chunk count should track
    # document length, not blow up into dozens of duplicates per page.
    assert 0 < len(docs) < (total_chars // 400)


def test_table_like_content_is_extracted_as_text():
    table_lines = [
        "Name          Score      Rank",
        "Alice         95         1",
        "Bob           88         2",
    ]
    pdf_bytes = render_pdf([table_lines])
    tmp_path = "tests/_tmp_table.pdf"
    with open(tmp_path, "wb") as f:
        f.write(pdf_bytes)
    try:
        data = extract_pdf_text(tmp_path)
        page_text = data["page_data"][0]["text"]
        for value in ["Alice", "95", "Bob", "88"]:
            assert value in page_text
    finally:
        os.remove(tmp_path)


# ---------- retrieval across the page boundary (integration) ----------

def test_retrieval_finds_answer_that_starts_on_next_page():
    session_id = create_session()
    page_data = [
        {"page": 1, "text": " ".join(FILLER) + " " + QUESTION_LINE},
        {"page": 2, "text": ANSWER_LINE + " " + " ".join(FILLER)},
    ]
    docs = chunk_text(page_data, "qa_retrieval.pdf")
    for i, doc in enumerate(docs, start=1):
        doc.metadata["session_id"] = session_id
        doc.metadata["document_id"] = "doc-1"
        doc.metadata["filename"] = "qa_retrieval.pdf"
        doc.metadata["chunk_id"] = f"doc-1:{i}"

    # No reset_collection() here: the shared collection holds other tests'
    # documents too, and session_id filtering alone is what should isolate
    # this query -- exactly like production behavior.
    store = get_vector_store()
    store.add_documents(docs)

    results = retrieve_documents("Why is X important?", session_id, k=3)
    assert any("important because" in r.page_content for r in results)


# ---------- /upload endpoint ----------

def test_upload_rejects_non_pdf_extension():
    session_id = create_session()
    response = client.post(
        "/upload",
        data={"session_id": session_id},
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert response.status_code == 400


def test_upload_rejects_corrupt_pdf():
    session_id = create_session()
    response = client.post(
        "/upload",
        data={"session_id": session_id},
        files={"file": ("broken.pdf", b"this is not a real pdf", "application/pdf")},
    )
    assert response.status_code == 422


def test_upload_rejects_unknown_session():
    response = client.post(
        "/upload",
        data={"session_id": "does-not-exist"},
        files={"file": ("doc.pdf", page_boundary_pdf_bytes(), "application/pdf")},
    )
    assert response.status_code == 404


def test_upload_reports_no_extractable_text_for_blank_pdf():
    session_id = create_session()
    pdf_bytes = render_pdf([[], []])
    response = upload(session_id, "scanned.pdf", pdf_bytes)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "no_extractable_text"
    assert body["total_chunks"] == 0


def test_upload_succeeds_for_text_pdf_and_indexes_chunks():
    session_id = create_session()
    response = upload(session_id, "qa.pdf", page_boundary_pdf_bytes())
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "indexed"
    assert body["pages"] == 2
    assert body["total_chunks"] > 0
    assert len(body["documents"]) == 1


# ---------- /query endpoint (full pipeline, requires GOOGLE_API_KEY) ----------

@pytest.mark.skipif(not os.getenv("GOOGLE_API_KEY"), reason="requires a configured Gemini API key")
def test_query_answers_question_spanning_a_page_boundary():
    session_id = create_session()
    upload_response = upload(session_id, "qa_e2e.pdf", page_boundary_pdf_bytes())
    assert upload_response.status_code == 200

    query_response = client.post(
        "/query",
        json={"query": "Why is X important?", "session_id": session_id},
    )
    assert query_response.status_code == 200
    body = query_response.json()
    answer = body["answer"].lower()
    assert "reliability" in answer or "cost" in answer
    assert any(s["filename"] == "qa_e2e.pdf" for s in body["sources"])
