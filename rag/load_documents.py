"""
rag/load_documents.py
---------------------
WHAT THIS FILE DOES:
    Reads every downloaded policy document and turns it into plain text, page by page.

    Each page becomes one small record like this:
        {
            "doc_id":   "nivabupa_reassure2_wording",
            "insurer":  "Niva Bupa",
            "product":  "ReAssure 2.0",
            "doc_type": "policy_wording",
            "page":     12,
            "text":     "...the words on page 12...",
        }

    We keep the page number on purpose: later, every answer cites the page it came from,
    so the user can open the policy and check it.

    Which documents to read comes from manifest.csv (written by the download script).

TRY IT:
    .venv/bin/python -m rag.load_documents                           # summary of all documents
    .venv/bin/python -m rag.load_documents care_supreme_terms 5      # print page 5 of one document
"""

import csv
import re
import sys

import pymupdf  # reads PDFs
from bs4 import BeautifulSoup  # reads HTML web pages

import config


def read_pdf(path) -> list[str]:
    """Return the text of each page of a PDF, as a list (index 0 = page 1)."""
    with pymupdf.open(path) as pdf:
        # We use the default reading order (block by block). It keeps each column of a
        # two-column page together. The option sort=True reads straight across the page
        # instead, which mixes lines from both columns into nonsense.
        pages = [page.get_text() for page in pdf]

    # PDFs often contain long runs of spaces. Shrink them to one space: same meaning,
    # fewer tokens, which matters because the free Groq plan limits tokens per minute.
    return [re.sub(r"[ \t]+", " ", text) for text in pages]


def read_html(path) -> list[str]:
    """Return the readable text of a web page. A web page has no pages, so it is one 'page'."""
    html = path.read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):  # code and styling, not policy text
        tag.decompose()
    return [soup.get_text(separator="\n", strip=True)]


def load_documents() -> list[dict]:
    """Read every document listed in manifest.csv and return one record per page."""
    pages = []

    with open(config.MANIFEST_PATH, encoding="utf-8") as f:
        documents = list(csv.DictReader(f))

    for doc in documents:
        if not doc["file"]:  # the download failed, so there is no file to read
            continue

        path = config.DOCS_DIR / doc["file"]
        page_texts = read_pdf(path) if path.suffix == ".pdf" else read_html(path)

        for page_number, text in enumerate(page_texts, start=1):
            pages.append({
                "doc_id": doc["doc_id"],
                "insurer": doc["insurer"],
                "product": doc["product"],
                "doc_type": doc["doc_type"],
                "page": page_number,
                "text": text,
            })

    return pages


# Runs only when you run this file directly, so you can look at what was extracted.
if __name__ == "__main__":
    all_pages = load_documents()

    if len(sys.argv) == 3:
        # Show one page:  python -m rag.load_documents <doc_id> <page>
        doc_id, page_number = sys.argv[1], int(sys.argv[2])
        for p in all_pages:
            if p["doc_id"] == doc_id and p["page"] == page_number:
                print(p["text"])
                break
        else:
            print(f"No page {page_number} found for '{doc_id}'.")
    else:
        # Show a summary: pages and characters per document.
        # A page with almost no text is probably a scanned image we cannot read.
        print(f"{'document':<34} {'pages':>5} {'characters':>11}  empty pages")
        for doc_id in dict.fromkeys(p["doc_id"] for p in all_pages):
            doc_pages = [p for p in all_pages if p["doc_id"] == doc_id]
            characters = sum(len(p["text"]) for p in doc_pages)
            empty = [p["page"] for p in doc_pages if len(p["text"].strip()) < 50]
            print(f"{doc_id:<34} {len(doc_pages):>5} {characters:>11,}  {empty or ''}")
        print(f"\nTotal: {len(all_pages)} pages")
