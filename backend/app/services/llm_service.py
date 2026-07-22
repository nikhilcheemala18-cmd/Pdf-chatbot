import os
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

llm=ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite",
    google_api_key=os.getenv("GOOGLE_API_KEY"),
    temperature=0
)

prompt=ChatPromptTemplate.from_template(
        """
You are a helpful assistant.

Answer ONLY using the provided context.

If the answer is not present in the context, say:
"I couldn't find that information in the uploaded document."

Context:
{context}

Question:
{question}
"""
    
)

def get_llm():
    return llm


chain= prompt|llm

def generate_answer(question:str,documents):
    context="\n\n".join(
        doc.page_content
        for doc in documents
    )

    response = chain.invoke(
        {
            "context":context,
            "question":question
        }
    )

    return response.content