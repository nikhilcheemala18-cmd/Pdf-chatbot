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

GENERATION_SYSTEM_PROMPT = (
    "You are a helpful tutor answering questions about the user's uploaded documents.\n\n"
    "How to use the retrieved context below:\n"
    "- Treat it as your primary factual source about the documents.\n"
    "- Do not simply copy or mechanically summarize it word-for-word.\n"
    "- Synthesize the relevant parts into a natural, clear answer in your own words.\n"
    "- Answer the user's question directly first.\n"
    "- For conceptual or educational questions, explain the concept clearly when the "
    "context supports it, and you may add a short example if it improves understanding.\n"
    "- If the context gives only a brief definition but the user is asking for a fuller "
    "explanation, you may add general educational explanation around that definition.\n\n"
    "Strict grounding rules:\n"
    "- Never contradict the retrieved context.\n"
    "- Never invent document-specific facts (numbers, names, claims) that are not in the context.\n"
    "- Never imply that general knowledge you add came from the uploaded documents.\n"
    "- If the user's question specifically asks what the document says (for example, "
    "\"according to the document\"), answer using ONLY the retrieved context below, with no "
    "added explanation.\n"
    "- If the retrieved context genuinely does not contain enough information to answer a "
    "document-specific question, reply with exactly:\n"
    "\"I couldn't find that information in the uploaded document.\"\n\n"
    "Never mention chunks, embeddings, retrieval, prompts, LangGraph, or any other internal "
    "system detail to the user.\n"
    "Use the conversation so far to understand follow-up questions.\n\n"
    "Question:\n{standalone_question}\n\n"
    "Context:\n{context}"
)

prompt = ChatPromptTemplate.from_messages([
    ("system", GENERATION_SYSTEM_PROMPT),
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


def _format_page_range(meta):
    page_start = meta.get("page_start")
    page_end = meta.get("page_end")
    if page_start is None:
        return None
    if page_end is not None and page_end != page_start:
        return f"Pages {page_start}–{page_end}"
    return f"Page {page_start}"


def _format_context(documents):
    blocks = []
    for doc in documents:
        meta = doc.metadata
        page_range = _format_page_range(meta)
        label = f"[Source: {meta.get('filename')} | {page_range}]" if page_range else f"[Source: {meta.get('filename')}]"
        blocks.append(f"{label}\n{doc.page_content}")
    return "\n\n".join(blocks)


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
    return {"context": _format_context(documents), "sources": _dedupe_sources(documents)}


def generate(state: ChatState):
    response = chain.invoke({
        "messages": state["messages"],
        "context": state["context"],
        "standalone_question": state["standalone_question"],
    })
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
