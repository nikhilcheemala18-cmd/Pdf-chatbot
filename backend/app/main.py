from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
from pathlib import Path
import shutil

from app.services.pdf_service import extract_pdf_text
from app.services.chunk_service import chunk_text
from app.services.vector_store_service import get_vector_store

app = FastAPI()

vector_store = get_vector_store()


class HelloRequest(BaseModel):
    name: str


@app.get("/")
def home():
    return {
        "status": "Running",
        "message": "PDF Chatbot Backend"
    }


@app.post("/hello")
def say_hello(request: HelloRequest):
    return {
        "message": f"Hello {request.name}"
    }


@app.post("/upload")
def upload_pdf(file: UploadFile = File(...)):
    upload_dir = Path("uploads")
    upload_dir.mkdir(exist_ok=True)

    file_path = upload_dir / file.filename

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    pdf_data = extract_pdf_text(file_path)

    chunks = chunk_text(pdf_data["text"])

    vector_store.add_documents(chunks)

    return {
        "filename": file.filename,
        "pages": pdf_data["pages"],
        "total_chunks": len(chunks),
        "message": "Document stored successfully in ChromaDB"
    }