from langchain_huggingface import HuggingFaceEmbeddings

embedding_model= HuggingFaceEmbeddings(
    model_name="BAAI/bge-small-en-v1.5"
)


def get_embedding_model():
    return embedding_model