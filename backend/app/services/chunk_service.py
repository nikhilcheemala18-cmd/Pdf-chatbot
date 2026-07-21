from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document

def chunk_text(text:str):
    splitter= RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200
    )

    document=Document(page_content=text)
    chunks=splitter.split_documents([document])

    return chunks