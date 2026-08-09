from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200

# A single space joins pages, the same as any other word boundary inside a
# page. Any stronger separator ("\n" or "\n\n") outranks " " in the
# splitter's hierarchy and becomes a preferred split point -- whenever a
# page's text is shorter than chunk_size, the whole page turns into one
# atomic split unit and the merge step can no longer overlap into the next
# page at all, silently recreating the exact cross-page context loss this
# chunker exists to fix. A plain space keeps the page edge indistinguishable
# from a normal mid-sentence gap, so the splitter overlaps across it exactly
# like it would across any other sentence.
PAGE_JOIN = " "


def _page_for_offset(page_ranges, offset):
    for start, end, page_num in page_ranges:
        if start <= offset < end:
            return page_num
    return page_ranges[-1][2] if page_ranges else None


def chunk_text(page_data: list, filename: str):
    full_text = ""
    page_ranges = []
    for page in page_data:
        text = (page["text"] or "").strip()
        start = len(full_text)
        full_text += text + PAGE_JOIN
        page_ranges.append((start, start + len(text), page["page"]))

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        add_start_index=True,
    )
    raw_docs = splitter.create_documents([full_text])

    documents = []
    for chunk_index, doc in enumerate(raw_docs, start=1):
        start_index = doc.metadata["start_index"]
        end_index = min(start_index + len(doc.page_content) - 1, len(full_text) - 1)

        page_start = _page_for_offset(page_ranges, start_index)
        page_end = _page_for_offset(page_ranges, end_index)

        documents.append(Document(
            page_content=doc.page_content,
            metadata={
                "source": filename,
                "chunk": chunk_index,
                "page_start": page_start,
                "page_end": page_end,
            },
        ))

    return documents
