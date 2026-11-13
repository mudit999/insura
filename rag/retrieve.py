"""
rag/retrieve.py
---------------
WHAT THIS FILE DOES:
    Finds the chunks of ONE policy that are most relevant to a question.
    This is the "R" (Retrieval) in RAG.

    HOW:
      1. The AI rewrites the question into a few searches in policy language
         ("knee replacement" -> "joint replacement specific disease waiting period"),
         because people and policies use different words for the same thing.
      2. We search ONLY the chosen policy's chunks (so other insurers' text never gets
         mixed in), in two different ways, with the original question and each rewrite:
           - MEANING search (ChromaDB embeddings): finds chunks that mean the same thing,
             even in different words ("knee replacement" ~ "joint replacement").
           - KEYWORD search (BM25): finds chunks that contain the exact words,
             e.g. "waiting period" and "30", even when the chunk also talks about other things.
         Each of the two misses things the other catches, so using both is called "hybrid search".
      3. Every search gives a ranked list. We combine all lists with Reciprocal Rank Fusion:
         a chunk earns 1 / (RRF_K + its rank) from each list it appears in, so chunks ranked
         high in several lists win. We keep the TOP_K best.
      4. A chunk can start or end in the middle of a clause, so we add its neighbours
         (the chunks just before and after it) and join them into one "passage".
         The AI then reads whole clauses, not fragments.

    A "policy" here means insurer + product, e.g. Niva Bupa + ReAssure 2.0.
    One policy can have several documents (policy wording, prospectus, CIS); we search all of them.

TRY IT:
    .venv/bin/python -m rag.retrieve                                      # list the policies, numbered
    .venv/bin/python -m rag.retrieve 5 "Is knee replacement covered?"     # search policy number 5
"""

import re
import sys

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from rank_bm25 import BM25Okapi

import config
from rag.llm import ask_llm
from rag.prompts import SEARCH_REWRITE_PROMPT

# Open the index built by rag/build_index.py.
# We must use the same embedding model that built it, or the numbers would not be comparable.
client = chromadb.PersistentClient(path=str(config.VECTOR_STORE_DIR))
collection = client.get_collection(config.COLLECTION_NAME, embedding_function=DefaultEmbeddingFunction())


def list_policies() -> list[dict]:
    """Return every policy in the index as {"insurer": ..., "product": ...}, sorted by name."""
    metadatas = collection.get(include=["metadatas"])["metadatas"]
    unique = {(m["insurer"], m["product"]) for m in metadatas}
    return [{"insurer": i, "product": p} for i, p in sorted(unique)]


def rewrite_question(question: str, history: list[dict] | None = None) -> tuple[list[str], bool | None]:
    """
    Ask the AI for a few searches in policy language.
    `history` is the earlier conversation (see rag/answer.py), so follow-ups make sense.

    Returns (searches, is_follow_up):
      - searches:     one string per search
      - is_follow_up: True if the AI judged the question continues the earlier conversation,
                      False if it starts a new topic, None if there was no earlier conversation.
    """
    message = question
    if history:
        # Only the earlier questions: enough to know the topic, and cheaper than full answers.
        earlier = "\n".join(f"- {turn['question']}" for turn in history)
        message = f"Earlier questions in this conversation:\n{earlier}\n\nNew question: {question}"

    reply = ask_llm(
        [
            {"role": "system", "content": SEARCH_REWRITE_PROMPT},
            {"role": "user", "content": message},
        ],
        model=config.REWRITE_MODEL,
        reasoning_effort=config.REWRITE_REASONING_EFFORT,
    )
    # One query per line; drop empty lines and any bullet marks the AI may add anyway.
    lines = [line.strip("-•* ").strip() for line in reply.splitlines()]
    lines = [line for line in lines if line]

    # With earlier questions, the first line should say "FOLLOW-UP: yes" or "FOLLOW-UP: no".
    is_follow_up = None
    if history:
        is_follow_up = True  # if the AI forgets the line, keep the memory (the safe old behaviour)
        for line in lines:
            if line.upper().startswith("FOLLOW-UP"):
                is_follow_up = "NO" not in line.upper()
        lines = [line for line in lines if not line.upper().startswith("FOLLOW-UP")]

    return lines[:config.NUM_SEARCH_QUERIES], is_follow_up


def join_without_overlap(first: str, second: str) -> str:
    """
    Join two neighbouring chunks. The second one starts by repeating the last few lines
    of the first (the overlap from rag/chunking.py), so we drop that repeat.
    """
    a, b = first.splitlines(), second.splitlines()
    for k in range(min(len(a), len(b)), 0, -1):  # find the longest repeated block of lines
        if a[-k:] == b[:k]:
            return "\n".join(a + b[k:])
    return "\n".join(a + b)


def add_neighbours(chunks: list[dict]) -> list[dict]:
    """
    Turn the chunks found by search into passages: each found chunk plus its neighbours,
    with touching chunks merged into one passage. Best-scoring passages come first.
    """
    # Chunk ids look like "star_fho_wording_0042": document id + chunk number.
    # Note which chunk numbers we want per document, and the score of each found chunk.
    wanted = {}  # doc_id -> set of chunk numbers
    score = {}   # chunk_id -> score (only for chunks search actually found)
    for c in chunks:
        doc_id, number = c["chunk_id"].rsplit("_", 1)
        number = int(number)
        for n in range(number - config.NEIGHBOUR_CHUNKS, number + config.NEIGHBOUR_CHUNKS + 1):
            if n >= 0:
                wanted.setdefault(doc_id, set()).add(n)
        score[c["chunk_id"]] = c["score"]

    # Fetch all of them from ChromaDB in one go (ids past the end of a document just aren't returned).
    ids = [f"{doc_id}_{n:04d}" for doc_id, numbers in wanted.items() for n in numbers]
    fetched = collection.get(ids=ids, include=["documents", "metadatas"])
    by_id = {i: (text, meta) for i, text, meta in zip(fetched["ids"], fetched["documents"], fetched["metadatas"])}

    # Walk through each document's chunk numbers in order; consecutive numbers form one passage.
    passages = []
    for doc_id, numbers in wanted.items():
        passage = None
        for n in sorted(numbers):
            chunk_id = f"{doc_id}_{n:04d}"
            if chunk_id not in by_id:
                continue
            text, meta = by_id[chunk_id]
            if passage and n == passage["last_number"] + 1:
                # Touches the current passage: extend it.
                passage["text"] = join_without_overlap(passage["text"], text)
                passage["page_end"] = meta["page_end"]
            else:
                # A gap: start a new passage.
                passage = {"chunk_id": chunk_id, **meta, "text": text, "score": 0.0}
                passages.append(passage)
            passage["last_number"] = n
            passage["score"] = max(passage["score"], score.get(chunk_id, 0.0))

    for p in passages:
        del p["last_number"]  # only needed while building
    return sorted(passages, key=lambda p: p["score"], reverse=True)


def words(text: str) -> list[str]:
    """Split text into lower-case words and numbers, for keyword search."""
    return re.findall(r"[a-z0-9]+", text.lower())


def retrieve(question: str, insurer: str, product: str,
             history: list[dict] | None = None) -> tuple[list[dict], list[str], bool | None]:
    """
    Return (passages, searches, is_follow_up):
      - passages:     parts of this policy relevant to the question (found chunks + neighbours)
      - searches:     the searches that were used (handy for seeing what happened)
      - is_follow_up: whether the question continues the earlier conversation
                      (None when there is no earlier conversation; see rewrite_question)
    `history` (optional) is the earlier conversation, used to understand follow-ups.
    """
    rewrites, is_follow_up = rewrite_question(question, history)
    searches = [question] + rewrites

    # Only search chunks belonging to the chosen policy.
    policy_filter = {"$and": [{"insurer": insurer}, {"product": product}]}

    # All chunks of this policy (keyword search needs to look at every one of them).
    policy_chunks = collection.get(where=policy_filter, include=["documents", "metadatas"])
    ids = policy_chunks["ids"]

    rankings = []  # one list of chunk ids per search, best match first

    # A. MEANING search: ChromaDB runs all searches at once, one ranked list per search.
    meaning = collection.query(query_texts=searches, n_results=config.SEARCH_CANDIDATES, where=policy_filter)
    rankings.extend(meaning["ids"])

    # B. KEYWORD search: BM25 scores each chunk by the words it shares with the search,
    #    giving more weight to rare words (like "cataract") than common ones (like "policy").
    bm25 = BM25Okapi([words(text) for text in policy_chunks["documents"]])
    for search in searches:
        scores = bm25.get_scores(words(search))
        best_first = sorted(range(len(ids)), key=lambda i: scores[i], reverse=True)
        rankings.append([ids[i] for i in best_first[:config.SEARCH_CANDIDATES]])

    # C. COMBINE all ranked lists (Reciprocal Rank Fusion).
    score = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            score[chunk_id] = score.get(chunk_id, 0) + 1 / (config.RRF_K + rank)

    top_ids = sorted(score, key=score.get, reverse=True)[:config.TOP_K]
    text_and_meta = dict(zip(ids, zip(policy_chunks["documents"], policy_chunks["metadatas"])))
    top_chunks = [
        {
            "chunk_id": chunk_id,
            "text": text_and_meta[chunk_id][0],
            **text_and_meta[chunk_id][1],  # doc_id, insurer, product, doc_type, page_start, page_end
            "score": round(score[chunk_id], 4),
        }
        for chunk_id in top_ids
    ]
    return add_neighbours(top_chunks), searches, is_follow_up


# Runs only when you run this file directly, so you can see what search finds.
if __name__ == "__main__":
    policies = list_policies()

    if len(sys.argv) != 3:
        print("Policies in the index:")
        for number, p in enumerate(policies, start=1):
            print(f"  {number:>2}. {p['insurer']} - {p['product']}")
        print('\nSearch one:  .venv/bin/python -m rag.retrieve <number> "<your question>"')
    else:
        policy = policies[int(sys.argv[1]) - 1]
        question = sys.argv[2]
        print(f"Policy:   {policy['insurer']} - {policy['product']}")
        print(f"Question: {question}\n")

        chunks, searches, _ = retrieve(question, policy["insurer"], policy["product"])
        print("Searched with:")
        for s in searches:
            print(f"  - {s}")
        print()

        for rank, c in enumerate(chunks, start=1):
            pages = f"p.{c['page_start']}" if c["page_start"] == c["page_end"] else f"pp.{c['page_start']}-{c['page_end']}"
            preview = " ".join(c["text"].split())[:220]
            print(f"{rank:>2}. score {c['score']:.4f} | {c['doc_type']} {pages}")
            print(f"    {preview}...\n")
