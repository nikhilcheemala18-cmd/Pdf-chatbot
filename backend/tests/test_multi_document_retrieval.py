from fastapi.testclient import TestClient

from app.main import app
from app.services.retrieval_service import retrieve_documents
from tests.pdf_helpers import render_pdf, wrap_text

client = TestClient(app)

QUANTUM_TEXT = wrap_text(
    "Quantum entanglement is a physical phenomenon that occurs when a group "
    "of particles interact in such a way that the quantum state of each "
    "particle cannot be described independently of the others, even when "
    "the particles are separated by a large distance. " * 4
)
SOURDOUGH_TEXT = wrap_text(
    "A sourdough starter is a fermented mixture of flour and water that "
    "contains wild yeast and lactic acid bacteria. To keep a starter alive "
    "you must feed it regularly with fresh flour and water at room "
    "temperature. " * 4
)
GARDENING_TEXT = wrap_text(
    "Companion planting is a gardening technique that pairs vegetables "
    "together to deter pests and improve soil health, such as growing "
    "marigolds next to tomatoes to repel nematodes. " * 4
)


def create_session():
    response = client.post("/session")
    assert response.status_code == 200
    return response.json()["session_id"]


def upload(session_id, filename, lines):
    pdf_bytes = render_pdf([lines])
    response = client.post(
        "/upload",
        data={"session_id": session_id},
        files={"file": (filename, pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 200
    return response.json()


def test_query_about_topic_in_doc_a_only_retrieves_doc_a():
    session_id = create_session()
    upload(session_id, "quantum.pdf", QUANTUM_TEXT)
    upload(session_id, "sourdough.pdf", SOURDOUGH_TEXT)

    # k=1: this corpus is only a couple of chunks per doc, so asking for the
    # single best match is what actually proves embedding relevance picked
    # the right document (a larger k would just return everything there is).
    results = retrieve_documents("What is quantum entanglement?", session_id, k=1)
    assert results
    assert results[0].metadata["filename"] == "quantum.pdf"


def test_query_about_topic_in_doc_b_only_retrieves_doc_b():
    session_id = create_session()
    upload(session_id, "quantum.pdf", QUANTUM_TEXT)
    upload(session_id, "sourdough.pdf", SOURDOUGH_TEXT)

    results = retrieve_documents("How do I feed a sourdough starter?", session_id, k=1)
    assert results
    assert results[0].metadata["filename"] == "sourdough.pdf"


def test_query_needing_both_documents_retrieves_chunks_from_both():
    session_id = create_session()
    upload(session_id, "quantum.pdf", QUANTUM_TEXT)
    upload(session_id, "sourdough.pdf", SOURDOUGH_TEXT)

    results = retrieve_documents(
        "Compare quantum entanglement in physics with feeding a sourdough starter in baking",
        session_id,
        k=4,
    )
    filenames = {r.metadata["filename"] for r in results}
    assert "quantum.pdf" in filenames
    assert "sourdough.pdf" in filenames


def test_session_documents_are_never_retrieved_for_another_session():
    session_a = create_session()
    session_b = create_session()
    upload(session_a, "quantum.pdf", QUANTUM_TEXT)
    upload(session_b, "gardening.pdf", GARDENING_TEXT)

    # A query about session B's unique topic, run against session A, must
    # never surface session B's content -- the metadata filter enforces
    # isolation at the database level, not by post-hoc content matching.
    results = retrieve_documents("Tell me about companion planting and marigolds", session_a, k=3)
    assert all(r.metadata["session_id"] == session_a for r in results)
    assert all(r.metadata["filename"] != "gardening.pdf" for r in results)

    results_b = retrieve_documents("Tell me about companion planting and marigolds", session_b, k=3)
    assert results_b
    assert all(r.metadata["session_id"] == session_b for r in results_b)
    assert any(r.metadata["filename"] == "gardening.pdf" for r in results_b)


def test_query_rejected_when_no_documents_indexed_yet():
    session_id = create_session()
    response = client.post(
        "/query",
        json={"query": "anything", "session_id": session_id},
    )
    assert response.status_code == 400


def test_upload_rejects_a_fourth_document():
    session_id = create_session()
    upload(session_id, "quantum.pdf", QUANTUM_TEXT)
    upload(session_id, "sourdough.pdf", SOURDOUGH_TEXT)
    upload(session_id, "gardening.pdf", GARDENING_TEXT)

    fourth = client.post(
        "/upload",
        data={"session_id": session_id},
        files={"file": ("extra.pdf", render_pdf([["one more document"]]), "application/pdf")},
    )
    assert fourth.status_code == 400


def test_removing_a_document_deletes_its_vectors_and_stops_retrieval():
    session_id = create_session()
    upload(session_id, "quantum.pdf", QUANTUM_TEXT)
    doc_b = upload(session_id, "sourdough.pdf", SOURDOUGH_TEXT)
    document_id = doc_b["document_id"]

    delete_response = client.delete(f"/document/{document_id}", params={"session_id": session_id})
    assert delete_response.status_code == 200
    assert len(delete_response.json()["documents"]) == 1

    results = retrieve_documents("How do I feed a sourdough starter?", session_id, k=3)
    assert all(r.metadata["filename"] != "sourdough.pdf" for r in results)

    # The other document in the session must be unaffected.
    remaining = retrieve_documents("What is quantum entanglement?", session_id, k=3)
    assert any(r.metadata["filename"] == "quantum.pdf" for r in remaining)
