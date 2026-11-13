"""
rag/build_index.py
------------------
WHAT THIS FILE DOES:
    Builds the search index. Run it once, and again whenever the documents or the
    chunk settings change.

    HOW:
      1. Split all policy documents into chunks (rag/chunking.py).
      2. For each chunk, ChromaDB computes an "embedding": a list of 384 numbers that
         captures what the text means. Texts with similar meaning get similar numbers,
         even if they use different words ("knee replacement" ~ "joint replacement surgery").
      3. Save the chunks, their embeddings and their details (insurer, product, pages)
         to the vector_store/ folder.
      4. Copy the policy documents to static/policies/, so the app can link to the
         real PDF at the cited page ("Open page 15 of the policy").

    Later, rag/retrieve.py turns a question into an embedding the same way and asks
    ChromaDB for the chunks whose numbers are closest.

TRY IT:
    .venv/bin/python -m rag.build_index
    (The first run downloads the small embedding model, ~80 MB.)
"""

import shutil

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

import config
from rag.chunking import make_chunks

# How many chunks to send to ChromaDB at a time (keeps memory use small).
BATCH_SIZE = 200


def publish_documents() -> None:
    """Copy every PDF/HTML policy document into static/policies/ for the app to link to."""
    config.STATIC_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    copied = 0
    for path in config.DOCS_DIR.iterdir():
        if path.suffix in (".pdf", ".html"):
            shutil.copy2(path, config.STATIC_DOCS_DIR / path.name)
            copied += 1
    print(f"Copied {copied} documents to {config.STATIC_DOCS_DIR}/")


def build_index() -> None:
    chunks = make_chunks()

    client = chromadb.PersistentClient(path=str(config.VECTOR_STORE_DIR))

    # Start fresh every time, so the index always matches the current documents.
    existing = [c.name for c in client.list_collections()]
    if config.COLLECTION_NAME in existing:
        client.delete_collection(config.COLLECTION_NAME)

    collection = client.create_collection(
        name=config.COLLECTION_NAME,
        embedding_function=DefaultEmbeddingFunction(),
        # "cosine" compares the direction of two embeddings: the usual way to measure
        # how similar two texts are in meaning.
        configuration={"hnsw": {"space": "cosine"}},
    )

    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start:start + BATCH_SIZE]
        collection.add(
            ids=[c["chunk_id"] for c in batch],
            documents=[c["text"] for c in batch],  # ChromaDB embeds these
            metadatas=[  # the details we filter by and cite later
                {
                    "doc_id": c["doc_id"],
                    "insurer": c["insurer"],
                    "product": c["product"],
                    "doc_type": c["doc_type"],
                    "page_start": c["page_start"],
                    "page_end": c["page_end"],
                }
                for c in batch
            ],
        )
        print(f"Indexed {start + len(batch)} / {len(chunks)} chunks")

    print(f"\nDone. {collection.count()} chunks saved in {config.VECTOR_STORE_DIR}/")

    publish_documents()


if __name__ == "__main__":
    build_index()
