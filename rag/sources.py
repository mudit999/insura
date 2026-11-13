"""
rag/sources.py
--------------
WHAT THIS FILE DOES:
    Makes the policy extracts in the app's "Sources" section easy to read.
    No AI is used here: it is plain text processing, so it is instant and free.

    Three jobs:
      1. clean_text():  turn raw PDF text into readable paragraphs
                          - remove page headers/footers repeated on every page
                          - join lines that the PDF broke in the middle of a sentence
                          - keep clause numbers ("4.1", "ii.", "•") on their own lines
      2. key_lines():   pick the 1-2 sentences of an extract that back up the answer,
                        by matching the numbers and words the answer used with that
                        citation, e.g. "[1]".
      3. bold_numbers(): make amounts, percentages and time periods bold, so a reader's
                        eye goes straight to them.

TRY IT:
    .venv/bin/python -m rag.sources
    (Cleans one extract and picks its key lines for a sample answer.)
"""

import re
from collections import Counter
from functools import lru_cache

import config
from rag.retrieve import collection

# A line starting like this begins a new item: "4.1", "4.1.2.", "ii.", "(a)", "a)", "•", "-"
NEW_ITEM = re.compile(r"^(\d+(\.\d+)*\.?\s|\(?[ivx]{1,5}[.)]\s|\(?[a-z][.)]\s|[•·▪\-–]\s?)", re.IGNORECASE)

# Lines that are just a page number, like "29 / 43", "3 of 16", "Page 4" or a lone "8".
PAGE_NUMBER = re.compile(r"^(page\s*)?\d+\s*(/|of)\s*\d+$|^page\s*\d+$|^\d{1,3}$", re.IGNORECASE)

# Amounts, percentages and time periods worth making bold.
IMPORTANT_NUMBER = re.compile(
    r"(Rs\s?\.?\s?[\d,]+\s?(?:/-)?|₹\s?[\d,]+(?:/-)?|\d+(?:\.\d+)?\s?%|\d+\s?(?:days?|months?|years?|hours?|hrs?|lakhs?))",
    re.IGNORECASE,
)

# Common words that say nothing about which sentence matters.
COMMON_WORDS = {
    "the", "and", "for", "that", "this", "with", "will", "from", "your", "you", "are", "any", "only",
    "policy", "insured", "insurer", "person", "shall", "which", "such", "under", "have", "been",
    "pay", "paid", "pays", "covered", "cover", "per", "not", "also", "their", "they", "them",
}


@lru_cache(maxsize=None)
def repeated_lines(doc_id: str) -> frozenset:
    """Lines that repeat in many chunks of this document: page headers and footers."""
    texts = collection.get(where={"doc_id": doc_id}, include=["documents"])["documents"]
    counts = Counter(line.strip() for text in texts for line in set(text.splitlines()))
    return frozenset(line for line, n in counts.items() if n >= config.HEADER_MIN_REPEATS)


def clean_text(text: str, doc_id: str | None = None) -> str:
    """Raw PDF text -> readable paragraphs (one paragraph or list item per line)."""
    headers = repeated_lines(doc_id) if doc_id else frozenset()
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line and line not in headers and not PAGE_NUMBER.match(line)]
    if not lines:
        return ""

    # A line the PDF wrapped at the edge of the page (or column) is nearly as long as the
    # longest lines around it. A short line is a table cell or a heading: keep it on its own.
    # (This also works for two-column pages, where every line is short, and for web pages,
    # where lines are never wrapped.)
    widest = max(len(line) for line in lines)

    paragraphs = []
    previous = ""
    for line in lines:
        previous_was_wrapped = len(previous) >= 0.6 * widest
        starts_new = (
            not paragraphs
            or not previous_was_wrapped
            or NEW_ITEM.match(line)
            or paragraphs[-1].endswith(":")
            or (line.isupper() and len(line) > 3)  # a heading in capitals
        )
        previous = line
        if starts_new:
            paragraphs.append(line)
        elif paragraphs[-1].endswith("-") and paragraphs[-1][-2:-1].isalpha():
            paragraphs[-1] += line  # a word split across lines: "pre-" + "existing"
        else:
            paragraphs[-1] += " " + line  # the PDF broke the line mid-sentence: join it
    return "\n".join(paragraphs)


def numbers_in(text: str) -> set[str]:
    """
    Numbers in a text, written the same way: '5,000' and 'Rs.5000/-' both give '5000'.
    A percent sign stays attached ('2 %' -> '2%'), so "2%" does not match a plain "2"
    in an unrelated list like "1, 1.5, 2, 2.5".
    """
    text = re.sub(r"\s+%", "%", text.replace(",", ""))
    return set(re.findall(r"\d+(?:\.\d+)?%?", text))


def words_in(text: str) -> set[str]:
    """Meaningful lower-case words (4+ letters, not too common)."""
    return {w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in COMMON_WORDS}


def key_lines(clean: str, answer: str, number: int) -> list[str]:
    """
    The sentences of a cleaned extract that best back up what the answer said with [number].
    Score = 3 points for each shared number + 1 point for each shared word.
    """
    # What did the answer say with this citation? (Every answer line that cites [number].)
    claims = " ".join(line for line in answer.splitlines() if f"[{number}]" in line)
    if not claims:
        return []
    claim_numbers, claim_words = numbers_in(claims), words_in(claims)

    # Split the extract into sentences (or list items).
    sentences = [s.strip() for s in re.split(r"(?<=[.;])\s+|\n", clean) if len(s.strip()) > 20]

    scored = []
    for position, sentence in enumerate(sentences):
        score = 3 * len(claim_numbers & numbers_in(sentence)) + len(claim_words & words_in(sentence))
        if score >= 2:
            scored.append((score, position, sentence))

    best = sorted(scored, reverse=True)[:config.KEY_LINES_PER_SOURCE]
    in_order = [sentence for _, _, sentence in sorted(best, key=lambda s: s[1])]  # keep reading order
    # A "key line" should be quick to read; cut very long ones (the full text is one click away).
    return [s if len(s) <= 400 else s[:400].rsplit(" ", 1)[0] + " …" for s in in_order]


def escape_markdown(text: str) -> str:
    """Policy text can contain *, _, $ and similar characters that Markdown would treat as formatting."""
    return re.sub(r"([\\`*_\[\]#$<>])", r"\\\1", text)


def bold_numbers(text: str) -> str:
    """Escape the text for Markdown, then make amounts, % and time periods bold."""
    return IMPORTANT_NUMBER.sub(lambda m: f"**{m.group(0)}**", escape_markdown(text))


# Runs only when you run this file directly: see the cleaning and key lines on a real extract.
if __name__ == "__main__":
    doc_id = "arogya_raheja_qbe"
    # The Raheja QBE chunk that mentions the room rent limit.
    chunks = collection.get(where={"doc_id": doc_id}, include=["documents"])["documents"]
    chunk = next(c for c in chunks if "Room Rent, Boarding" in c)
    sample_answer = "- Room rent is covered up to 2% of the sum insured, at most ₹5,000 a day [1]."

    print("=== RAW ===\n" + chunk)
    cleaned = clean_text(chunk, doc_id)
    print("\n=== CLEANED ===\n" + cleaned)
    print("\n=== KEY LINES for: " + sample_answer + " ===")
    for line in key_lines(cleaned, sample_answer, 1):
        print("> " + bold_numbers(line))
