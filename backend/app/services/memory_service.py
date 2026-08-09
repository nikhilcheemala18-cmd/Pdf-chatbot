from typing import Annotated, List, TypedDict

from langchain_core.messages import HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from app.services.llm_service import get_llm
from app.services.retrieval_service import retrieve_documents

llm = get_llm()


def _extract_text(content):
    if isinstance(content, str):
        return content

    return "".join(
        block.get("text", "")
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    )


contextualize_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "Given the chat history and the latest user question, rewrite the "
        "question as a standalone question that can be understood without "
        "the chat history. Do NOT answer the question. If it is already "
        "standalone, return it unchanged.",
    ),
    ("placeholder", "{messages}"),
])

contextualize_chain = contextualize_prompt | llm

prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are a helpful assistant.\n\n"
        "Answer ONLY using the provided context.\n"
        "If the answer is not present in the context, say:\n"
        "\"I couldn't find that information in the uploaded document.\"\n\n"
        "Context:\n{context}",
    ),
    ("placeholder", "{messages}"),
])

chain = prompt | llm


class ChatState(TypedDict):
    messages: Annotated[List, add_messages]
    session_id: str
    standalone_question: str
    context: str
    sources: list


def contextualize(state: ChatState):
    if len(state["messages"]) <= 1:
        return {"standalone_question": state["messages"][-1].content}

    response = contextualize_chain.invoke({"messages": state["messages"]})
    return {"standalone_question": _extract_text(response.content)}


def _dedupe_sources(documents):
    sources = []
    seen = set()
    for doc in documents:
        meta = doc.metadata
        key = (meta.get("filename"), meta.get("page_start"), meta.get("page_end"))
        if key in seen:
            continue
        seen.add(key)
        sources.append({
            "filename": meta.get("filename"),
            "page_start": meta.get("page_start"),
            "page_end": meta.get("page_end"),
        })
    return sources


def retrieve(state: ChatState):
    documents = retrieve_documents(state["standalone_question"], state["session_id"], k=4)
    context = "\n\n".join(doc.page_content for doc in documents)
    return {"context": context, "sources": _dedupe_sources(documents)}


def generate(state: ChatState):
    response = chain.invoke({"messages": state["messages"], "context": state["context"]})
    return {"messages": [response]}


graph_builder = StateGraph(ChatState)
graph_builder.add_node("contextualize", contextualize)
graph_builder.add_node("retrieve", retrieve)
graph_builder.add_node("generate", generate)
graph_builder.add_edge(START, "contextualize")
graph_builder.add_edge("contextualize", "retrieve")
graph_builder.add_edge("retrieve", "generate")
graph_builder.add_edge("generate", END)

checkpointer = MemorySaver()
chat_graph = graph_builder.compile(checkpointer=checkpointer)


def ask_with_memory(question: str, session_id: str) -> dict:
    config = {"configurable": {"thread_id": session_id}}
    result = chat_graph.invoke(
        {"messages": [HumanMessage(content=question)], "session_id": session_id},
        config=config,
    )
    return {
        "answer": _extract_text(result["messages"][-1].content),
        "sources": result.get("sources", []),
    }
