from langchain_chroma import Chroma
from app.services.embedding_service import get_embedding_model

embedding_model=get_embedding_model()

vector_store=Chroma(
    collection_name="pdf_documents",
    embedding_function=embedding_model,
    persist_directory="./chroma_db"
)

def get_vector_store():
    return vector_store