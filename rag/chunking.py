"""
rag/chunking.py
---------------
WHAT THIS FILE DOES:
    Splits each policy document into small pieces called "chunks".

    WHY: a whole policy is ~30,000 tokens, but on the free Groq plan we can send only
    ~5,000 tokens per question. So we cut each policy into ~500-token chunks; later,
    for each question, we search for the few chunks that matter and send only those.

    HOW:
      1. Take all lines of one document, in order, remembering which page each line is on.
      2. Add lines to the current chunk until it reaches CHUNK_SIZE_CHARS.
      3. Close the chunk at the end of a sentence (a line ending in . : or ;) where possible,
         so clauses are not cut in the middle.
      4. Start the next chunk with the last CHUNK_OVERLAP_CHARS of the previous one (overlap),
         so text near a border is never lost.
    A chunk may run across a page break; we record the pages it covers, e.g. pages 12-13.

    Each chunk looks like:
        {
            "chunk_id":   "nivabupa_reassure2_wording_0042",
            "doc_id":     "nivabupa_reassure2_wording",
            "insurer":    "Niva Bupa",
            "product":    "ReAssure 2.0",
            "doc_type":   "policy_wording",
            "page_start": 12,
            "page_end":   13,
            "text":       "...",
        }

TRY IT:
    .venv/bin/python -m rag.chunking                                  # chunk counts per document
    .venv/bin/python -m rag.chunking nivabupa_reassure2_wording 10    # print chunk number 10
"""

import sys

import config
from rag.load_documents import load_documents


def is_sentence_end(line: str) -> bool:
    """A good place to cut a chunk: the line finishes a sentence or a list item."""
    return line.rstrip().endswith((".", ":", ";"))


def chunk_document(doc_pages: list[dict]) -> list[dict]:
    """Split the pages of ONE document into chunks."""
    # Step 1: every non-empty line, with the page it came from.
    lines = []
    for page in doc_pages:
        for line in page["text"].splitlines():
            if line.strip():
                lines.append((page["page"], line.strip()))

    chunks = []
    current = []       # the (page, line) pairs in the chunk we are building
    size = 0           # number of characters in `current`
    overlap_count = 0  # how many lines at the start of `current` are repeated overlap

    for page_line in lines:
        current.append(page_line)
        size += len(page_line[1]) + 1  # +1 for the line break

        if size < config.CHUNK_SIZE_CHARS:
            continue

        # Step 3: the chunk is full. Find the last sentence end in its second half and cut there.
        cut = len(current)
        for i in range(len(current) - 1, len(current) // 2, -1):
            if is_sentence_end(current[i][1]):
                cut = i + 1
                break
        chunks.append(current[:cut])
        leftover = current[cut:]  # lines after the cut move to the next chunk

        # Step 4: overlap. Carry the last lines of the finished chunk into the next one.
        overlap, overlap_size = [], 0
        for page_line in reversed(current[:cut]):
            if overlap_size >= config.CHUNK_OVERLAP_CHARS:
                break
            overlap.insert(0, page_line)
            overlap_size += len(page_line[1]) + 1

        current = overlap + leftover
        overlap_count = len(overlap)
        size = sum(len(text) + 1 for _, text in current)

    # Whatever is left at the end of the document becomes the last chunk,
    # unless it is only overlap (text already in the previous chunk).
    if len(current) > overlap_count:
        chunks.append(current)

    # Turn each list of lines into a chunk record with its details.
    doc = doc_pages[0]
    return [
        {
            "chunk_id": f"{doc['doc_id']}_{n:04d}",
            "doc_id": doc["doc_id"],
            "insurer": doc["insurer"],
            "product": doc["product"],
            "doc_type": doc["doc_type"],
            "page_start": chunk_lines[0][0],
            "page_end": chunk_lines[-1][0],
            "text": "\n".join(text for _, text in chunk_lines),
        }
        for n, chunk_lines in enumerate(chunks)
    ]


def make_chunks() -> list[dict]:
    """Load every document and split all of them into chunks."""
    pages = load_documents()

    # Group the pages by document, keeping their order.
    pages_by_doc = {}
    for page in pages:
        pages_by_doc.setdefault(page["doc_id"], []).append(page)

    chunks = []
    for doc_pages in pages_by_doc.values():
        chunks.extend(chunk_document(doc_pages))
    return chunks


# Runs only when you run this file directly, so you can look at the chunks.
if __name__ == "__main__":
    all_chunks = make_chunks()

    if len(sys.argv) == 3:
        # Show one chunk:  python -m rag.chunking <doc_id> <chunk number>
        chunk_id = f"{sys.argv[1]}_{int(sys.argv[2]):04d}"
        for c in all_chunks:
            if c["chunk_id"] == chunk_id:
                print(f"--- {c['chunk_id']} | pages {c['page_start']}-{c['page_end']} | {len(c['text'])} characters ---")
                print(c["text"])
                break
        else:
            print(f"No chunk '{chunk_id}' found.")
    else:
        # Show a summary: how many chunks each document became, and their sizes.
        print(f"{'document':<34} {'chunks':>6} {'avg size':>9} {'smallest':>9} {'largest':>8}")
        for doc_id in dict.fromkeys(c["doc_id"] for c in all_chunks):
            sizes = [len(c["text"]) for c in all_chunks if c["doc_id"] == doc_id]
            print(f"{doc_id:<34} {len(sizes):>6} {sum(sizes) // len(sizes):>9} {min(sizes):>9} {max(sizes):>8}")
        print(f"\nTotal: {len(all_chunks)} chunks")
