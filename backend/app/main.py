from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
from pathlib import Path
import shutil

from app.services.pdf_service import extract_pdf_text

app=FastAPI()

class HelloRequest(BaseModel):
    name:str

@app.get("/")
def home():
    return{
        "status":"Running",
        "message":"Pdf chatbot backend"
    }

@app.post("/hello")
def say_hello(request:HelloRequest):
    return{
        "message":f"hello {request.name}"
    }

@app.post("/upload")
def upload_pdf(file:UploadFile=File(...)):
    upload_dir=Path("uploads")

    file_path=upload_dir/file.filename

    with open(file_path,"wb") as buffer:
        shutil.copyfileobj(file.file,buffer)
    pdf_data = extract_pdf_text(file_path)
    return{
        "filename":file.filename,
        "pages": pdf_data["pages"],
        "metadata": pdf_data["metadata"],
        "text": pdf_data["text"]
    }