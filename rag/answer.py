"""
rag/answer.py
-------------
WHAT THIS FILE DOES:
    Answers a question about one policy. This is the whole RAG pipeline in one place:

      1. RETRIEVE: find the most relevant passages of the chosen policy (rag/retrieve.py).
      2. AUGMENT:  put those passages, numbered, into the message to the AI,
                   together with the instructions in rag/prompts.py.
      3. GENERATE: the AI writes a plain-language answer, citing extracts like [3].

    Then we turn the [3]-style citations into readable sources,
    e.g. "[3] Policy wording, page 15", so the user can check the policy themselves.

    For beginners: if the question asks what a term means ("What is a waiting period?"),
    we also give the AI the term's hand-written simple meaning from glossary.csv
    (rag/glossary.py). The answer then starts "In simple words: ..." before the policy facts.

TRY IT:
    .venv/bin/python -m rag.answer                                        # list the policies, numbered
    .venv/bin/python -m rag.answer 10 "Is knee replacement covered?"      # ask about policy number 10
"""

import re
import sys

import config
from rag.glossary import find_term
from rag.llm import ask_llm
from rag.prompts import ANSWER_PROMPT
from rag.retrieve import list_policies, retrieve

# Friendly names for the document types, shown to the AI and in the sources list.
DOC_TYPE_NAMES = {
    "policy_wording": "Policy wording",
    "prospectus": "Prospectus",
    "cis": "Customer Information Sheet",
}


def describe_source(chunk: dict) -> str:
    """E.g. 'Policy wording, page 15' or 'Prospectus, pages 9-10'."""
    name = DOC_TYPE_NAMES.get(chunk["doc_type"], chunk["doc_type"])
    if chunk["page_start"] == chunk["page_end"]:
        return f"{name}, page {chunk['page_start']}"
    return f"{name}, pages {chunk['page_start']}-{chunk['page_end']}"


def answer(question: str, insurer: str, product: str, history: list[dict] | None = None) -> dict:
    """
    Answer a question about one policy.

    `history` (optional) is the earlier conversation, oldest first, as a list of
        {"question": "...", "answer": "..."}
    Only the last CHAT_HISTORY_TURNS pairs are used, to stay within the token budget.

    Returns:
        {
            "answer":   the AI's plain-language answer,
            "sources":  the extracts the answer cited, as {"number", "source", "text", "doc_id", "page"},
            "searches": the searches used to find the extracts,
            "glossary_term": the glossary term explained, or None,
            "new_topic": True if there was an earlier conversation but this question was
                         judged to be about something else (so the earlier answers were not used),
        }
    """
    history = (history or [])[-config.CHAT_HISTORY_TURNS:]

    # Is this a "what does this term mean?" question? If so, bring the simple meaning.
    term = find_term(question)
    simple_meaning = ""
    if term:
        simple_meaning = (
            f"SIMPLE MEANING of '{term['term']}': {term['meaning']}\n"
            f"EXAMPLE: {term['example']}\n\n"
        )

    # 1. RETRIEVE (this step also judges whether the question is a follow-up)
    chunks, searches, is_follow_up = retrieve(question, insurer, product, history)

    # People rarely clear the chat when they change subject. So if this question starts a
    # new topic, answer it fresh: earlier answers about something else could only confuse it.
    new_topic = is_follow_up is False
    if new_topic:
        history = []

    # 2. AUGMENT: number each extract and say where it comes from.
    extracts = "\n\n".join(
        f"[{n}] ({describe_source(c)})\n{c['text']}" for n, c in enumerate(chunks, start=1)
    )
    messages = [{"role": "system", "content": ANSWER_PROMPT}]
    # The earlier conversation, as normal chat turns, so the AI understands follow-ups.
    # (Their extracts are not repeated: the new question gets fresh extracts below.)
    for turn in history:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages += [
        {"role": "user", "content": (
            f"POLICY: {insurer} - {product}\n\n"
            f"{simple_meaning}"
            f"EXTRACTS:\n{extracts}\n\n"
            f"CUSTOMER'S QUESTION: {question}"
        )},
    ]

    # 3. GENERATE
    reply = ask_llm(messages)

    # This model sometimes cites in its own built-in style, like 【5】 or 【5†L1-L4】.
    # Turn that into our [5] style so the sources list below still works.
    reply = re.sub(r"【(\d+)[^】]*】", r"[\1]", reply)

    # Find which extract numbers the answer cited, e.g. [3], and list them as sources.
    cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", reply) if 1 <= int(n) <= len(chunks)})
    sources = [
        {
            "number": n,
            "source": describe_source(chunks[n - 1]),
            "text": chunks[n - 1]["text"],
            "doc_id": chunks[n - 1]["doc_id"],  # lets the app hide this document's page headers
            "page": chunks[n - 1]["page_start"],  # lets the app link to this page of the PDF
        }
        for n in cited
    ]

    return {
        "answer": reply,
        "sources": sources,
        "searches": searches,
        "glossary_term": term["term"] if term else None,
        "new_topic": new_topic,
    }


# Runs only when you run this file directly: ask a question from the terminal.
if __name__ == "__main__":
    policies = list_policies()

    if len(sys.argv) != 3:
        print("Policies:")
        for number, p in enumerate(policies, start=1):
            print(f"  {number:>2}. {p['insurer']} - {p['product']}")
        print('\nAsk one:  .venv/bin/python -m rag.answer <number> "<your question>"')
    else:
        policy = policies[int(sys.argv[1]) - 1]
        result = answer(sys.argv[2], policy["insurer"], policy["product"])

        print(f"Policy: {policy['insurer']} - {policy['product']}\n")
        print(result["answer"])
        print("\nSources:")
        for s in result["sources"]:
            print(f"  [{s['number']}] {s['source']}")
