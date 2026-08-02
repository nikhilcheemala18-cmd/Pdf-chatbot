# PDF Chatbot — RAG-Powered Document Q&A

Upload a PDF and ask questions about it in plain English. The backend extracts
text, chunks it, embeds it into a vector store, and answers questions using
retrieval-augmented generation — so answers are grounded in the document
itself rather than the model's general knowledge.

## Tech Stack

| Layer | Technologies |
|---|---|
| Backend | FastAPI, LangChain, LangGraph |
| Embeddings | HuggingFace (`BAAI/bge-small-en-v1.5`) |
| Vector Store | ChromaDB |
| LLM | Google Gemini (via `langchain-google-genai`) |
| PDF Parsing | pypdf |
| Frontend | React (Vite) |

## How It Works

```
Upload PDF ──► Extract text (pypdf) ──► Chunk (RecursiveCharacterTextSplitter)
                                              │
                                              ▼
                                   Embed (HuggingFace) ──► Store (ChromaDB)

Ask question ──► Similarity search (top-k) ──► Build context ──► Gemini ──► Answer
```

- **`pdf_service.py`** — extracts text page-by-page from the uploaded PDF.
- **`chunk_service.py`** — splits extracted text into overlapping chunks
  (1000 chars, 200 overlap), tagging each with its source filename and page.
- **`embedding_service.py`** — loads the `bge-small-en-v1.5` embedding model.
- **`vector_store_service.py`** — persists embedded chunks in a local
  Chroma collection.
- **`retreival_service.py`** — runs similarity search against the vector
  store for a given query.
- **`llm_service.py`** — builds the context from retrieved chunks and asks
  Gemini to answer strictly from that context, explicitly refusing to
  answer when the information isn't present in the document.

## API

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Health check |
| `POST` | `/upload` | Upload a PDF, extract + chunk + embed it into ChromaDB |
| `POST` | `/query` | Ask a question; returns an answer grounded in the uploaded document(s) |

## Running Locally

### Backend

```bash
cd backend
pip install -r requirements.txt
```

Create a `.env` file in `backend/` with:

```env
GOOGLE_API_KEY=your_gemini_api_key
```

```bash
uvicorn app.main:app --reload
```

### Frontend

```bash
cd client
npm install
npm run dev
```

## Project Structure

```
backend/
└── app/
    ├── main.py                    # FastAPI routes: /upload, /query
    └── services/
        ├── pdf_service.py         # Text extraction
        ├── chunk_service.py       # Chunking
        ├── embedding_service.py   # Embedding model
        ├── vector_store_service.py# ChromaDB persistence
        ├── retreival_service.py   # Similarity search
        └── llm_service.py         # Gemini-based answer generation
client/
└── src/                           # React (Vite) chat UI
```

## Notes

This is an active learning/portfolio project — the current version keeps
each request stateless (no multi-turn conversation memory yet). It's meant
to demonstrate a clean, working RAG pipeline end to end: parsing → chunking
→ embedding → retrieval → grounded generation.
