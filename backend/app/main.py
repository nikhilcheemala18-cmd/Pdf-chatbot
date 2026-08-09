import os
import re
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pypdf.errors import PyPdfError

load_dotenv()

from app.services import db_service
from app.services.pdf_service import extract_pdf_text
from app.services.chunk_service import chunk_text
from app.services.vector_store_service import get_vector_store
from app.services.memory_service import ask_with_memory

app = FastAPI()

# ALLOWED_ORIGINS: comma-separated list of exact origins, e.g.
#   ALLOWED_ORIGINS=https://myapp.example.com,https://staging.example.com
# When unset (local dev default), any http://localhost:<port> origin is allowed.
_allowed_origins_env = os.getenv("ALLOWED_ORIGINS")
if _allowed_origins_env:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in _allowed_origins_env.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://localhost:\d+",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

vector_store = get_vector_store()

MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024
MAX_SESSION_UPLOAD_BYTES = 60 * 1024 * 1024
MAX_DOCUMENTS_PER_SESSION = 3
UPLOAD_READ_CHUNK_BYTES = 1024 * 1024


class QueryRequest(BaseModel):
    query: str
    session_id: str


def _safe_stored_filename(document_id: str, filename: str) -> str:
    name = os.path.basename(filename or "")
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name) or "upload.pdf"
    # The document_id prefix -- not the untrusted original name -- is what
    # guarantees a safe, unique path on disk.
    return f"{document_id}_{name}"


def _require_session(session_id: str) -> dict:
    session = db_service.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    return session


def _session_payload(session_id: str) -> dict:
    session = db_service.get_session(session_id)
    return {
        "session_id": session_id,
        "created_at": session["created_at"],
        "updated_at": session["updated_at"],
        "documents": db_service.list_documents(session_id),
        "messages": db_service.list_messages(session_id),
    }


@app.get("/")
def home():
    return {
        "status": "Running",
        "message": "PDF Chatbot Backend"
    }


@app.post("/session")
def create_session():
    session = db_service.create_session()
    return _session_payload(session["id"])


@app.get("/session/{session_id}")
def get_session(session_id: str):
    _require_session(session_id)
    return _session_payload(session_id)


@app.post("/upload")
def upload_pdf(session_id: str = Form(...), file: UploadFile = File(...)):
    _require_session(session_id)

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    if db_service.count_documents(session_id) >= MAX_DOCUMENTS_PER_SESSION:
        raise HTTPException(
            status_code=400,
            detail=(
                f"This chat already has {MAX_DOCUMENTS_PER_SESSION} documents. "
                "Remove one before adding another, or start a new chat."
            ),
        )

    upload_dir = Path(os.getenv("UPLOAD_DIR", "uploads"))
    upload_dir.mkdir(exist_ok=True)
    document_id = db_service.new_document_id()
    file_path = upload_dir / _safe_stored_filename(document_id, file.filename)

    already_uploaded = db_service.total_uploaded_bytes(session_id)
    size = 0
    try:
        with open(file_path, "wb") as buffer:
            while True:
                block = file.file.read(UPLOAD_READ_CHUNK_BYTES)
                if not block:
                    break
                size += len(block)
                if size > MAX_FILE_SIZE_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="File is too large. Please upload a PDF under 25 MB.",
                    )
                if already_uploaded + size > MAX_SESSION_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="This chat's total upload limit (60 MB across all documents) would be exceeded.",
                    )
                buffer.write(block)
    except HTTPException:
        file_path.unlink(missing_ok=True)
        raise

    try:
        pdf_data = extract_pdf_text(file_path)
    except PyPdfError:
        file_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=422,
            detail="Could not read this file as a PDF. It may be corrupted, password-protected, or not a real PDF.",
        )

    chunks = chunk_text(pdf_data["page_data"], file.filename)
    for i, chunk in enumerate(chunks, start=1):
        chunk.metadata["session_id"] = session_id
        chunk.metadata["document_id"] = document_id
        chunk.metadata["filename"] = file.filename
        chunk.metadata["chunk_id"] = f"{document_id}:{i}"

    if not chunks:
        db_service.add_document(
            document_id, session_id, file.filename, str(file_path),
            status="no_extractable_text", pages=pdf_data["pages"], total_chunks=0, size_bytes=size,
        )
        return {
            "document_id": document_id,
            "filename": file.filename,
            "pages": pdf_data["pages"],
            "total_chunks": 0,
            "status": "no_extractable_text",
            "message": (
                "No extractable text was found in this PDF. It may be a scanned "
                "or image-based document, which this system does not currently "
                "process (no OCR support). Please upload a text-based PDF."
            ),
            "documents": db_service.list_documents(session_id),
        }

    # Chunks are added to the shared collection tagged with this session's id
    # and this document's id -- the collection itself is never reset, so
    # other documents (this session's or another session's) are untouched.
    vector_store.add_documents(chunks)
    db_service.add_document(
        document_id, session_id, file.filename, str(file_path),
        status="indexed", pages=pdf_data["pages"], total_chunks=len(chunks), size_bytes=size,
    )
    db_service.touch_session(session_id)

    return {
        "document_id": document_id,
        "filename": file.filename,
        "pages": pdf_data["pages"],
        "total_chunks": len(chunks),
        "status": "indexed",
        "message": "Document stored successfully in ChromaDB",
        "documents": db_service.list_documents(session_id),
    }


@app.delete("/document/{document_id}")
def delete_document(document_id: str, session_id: str):
    _require_session(session_id)

    doc = db_service.get_document(document_id)
    if not doc or doc["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Document not found in this chat.")

    vector_store.delete(where={"document_id": document_id})
    db_service.remove_document(document_id)
    Path(doc["stored_path"]).unlink(missing_ok=True)
    db_service.touch_session(session_id)

    return {"removed": True, "documents": db_service.list_documents(session_id)}


@app.post("/query")
def query_pdf(request: QueryRequest):
    _require_session(request.session_id)

    if db_service.count_indexed_documents(request.session_id) == 0:
        raise HTTPException(
            status_code=400,
            detail="Upload at least one PDF before asking a question.",
        )

    db_service.add_message(request.session_id, "user", request.query)
    result = ask_with_memory(request.query, request.session_id)
    db_service.add_message(request.session_id, "assistant", result["answer"], sources=result["sources"])
    db_service.touch_session(request.session_id)

    return {
        "query": request.query,
        "answer": result["answer"],
        "sources": result["sources"],
    }
