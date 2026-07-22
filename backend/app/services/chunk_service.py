from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document

def chunk_text(page_data:list,filename:str):
    splitter= RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200
    )

    documents=[]

    for page in page_data:
        page_document=Document(
            page_content=page["text"],
            metadata={
                "source":filename,
                "page":page["page"]
            }
        )

        chunks=splitter.split_documents([page_document])

        for chunk_index , chunk in enumerate(chunks,start=1):
            chunk.metadata["chunk"]=chunk_index
            documents.append(chunk)