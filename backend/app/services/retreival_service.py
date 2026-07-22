from app.services.vector_store_service import get_vector_store

vector_store=get_vector_store()

def retrieve_documents(query:str,k:int=3):
    results=vector_store.similarity_search(
        query=query,
        k=k
    )

    return results
