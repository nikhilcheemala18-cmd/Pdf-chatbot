from pathlib import Path
from pypdf import PdfReader


def extract_pdf_text(file_path:Path):
    reader=PdfReader(file_path)

    text=""

    for page in reader.pages:
        page_text=page.extract_text()

        if page_text:
            text+=page_text+"\n"
    
    return {
        "pages": len(reader.pages),
        "text":text.strip(),
        "metadata":reader.metadata
    }