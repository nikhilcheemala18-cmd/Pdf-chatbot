from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
from pathlib import Path
from dotenv import load_dotenv
import shutil
load_dotenv()

from app.services.pdf_service import extract_pdf_text
from app.services.chunk_service import chunk_text
from app.services.vector_store_service import get_vector_store
from app.services.retreival_service import retrieve_documents
from app.services.llm_service import generate_answer

app = FastAPI()
vector_store = get_vector_store()


class HelloRequest(BaseModel):
    name: str
class QueryRequest(BaseModel):
    query:str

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

    chunks = chunk_text(pdf_data["page_data"],file.filename)

    vector_store.add_documents(chunks)

    return {
        "filename": file.filename,
        "pages": pdf_data["pages"],
        "total_chunks": len(chunks),
        "message": "Document stored successfully in ChromaDB"
    }

@app.post("/query")
def query_pdf(request:QueryRequest):
    documents=retrieve_documents(request.query)
    answer=generate_answer(
        request.query,
        documents
    )

    return{
        "query":request.query,
        "answer":answer
    }