from pathlib import Path
from pypdf import PdfReader


def extract_pdf_text(file_path:Path):
    reader=PdfReader(file_path)

    text=""
    pages=[]
    for page_number,page in enumerate(reader.pages,start=1):
        page_text=page.extract_text()

        if page_text:
            text+=page_text+"\n"

        pages.append({
            "page":page_number,
            "text":page_text
        })
    
    return {
        "pages": len(reader.pages),
        "text":text.strip(),
        "page_data":pages,
        "metadata":reader.metadata
    }