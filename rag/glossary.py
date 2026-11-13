"""
rag/glossary.py
---------------
WHAT THIS FILE DOES:
    Gives plain-language meanings of insurance terms, for people new to insurance.

    The meanings and examples live in glossary.csv. They were written by hand in
    everyday words, checked against the policy documents (the "backed_by" column),
    and are shown exactly as written. The AI never makes up a definition.

    Three jobs:
      1. load_glossary(): every term, for the app's "Insurance terms" panel.
      2. find_term(question): if the question asks what a term means
         ("What is a waiting period?"), return that term's entry, so the answer
         can start with the simple meaning before the policy details.
      3. terms_in(text): the terms mentioned in an answer, for the
         "Words in this answer, explained" links under it.

TRY IT:
    .venv/bin/python -m rag.glossary "What does co-pay mean?"
"""

import csv
import html
import re
import sys

import config


def load_glossary() -> list[dict]:
    """All glossary entries, in file order. Each has term, also_called, meaning, example, backed_by."""
    with open(config.GLOSSARY_PATH, encoding="utf-8") as f:
        return list(csv.DictReader(f))


GLOSSARY = load_glossary()


def find_term(question: str) -> dict | None:
    """
    Return the glossary entry if the question asks what a term means, otherwise None.

    It needs both:
      - a definition phrase, like "what is" or "mean" (config.DEFINITION_PHRASES), and
      - a glossary term or one of its other names ("co-pay", "PED", ...).
    """
    q = normalise(question)
    if not any(phrase in q for phrase in config.DEFINITION_PHRASES):
        return None

    for name, entry in all_names():
        # \b = word boundary, so "port" does not match inside "support".
        if re.search(rf"\b{re.escape(name)}\b", q):
            return entry
    return None


def normalise(text: str) -> str:
    """Lower case, with the AI's special hyphens (as in "co‑payment") turned into normal ones."""
    return text.lower().replace("‑", "-").replace("‐", "-")


def all_names() -> list[tuple[str, dict]]:
    """
    Every name a glossary entry can be found by (its term plus its other names), each
    with its entry. Longest first, so "pre-existing disease" wins over "existing disease".
    """
    names = []
    for entry in GLOSSARY:
        for name in [entry["term"]] + entry["also_called"].split("|"):
            names.append((name.strip().lower(), entry))
    return sorted(names, key=lambda pair: len(pair[0]), reverse=True)


def terms_in(text: str) -> list[dict]:
    """
    The glossary entries mentioned in a text (e.g. an answer), in the order they first
    appear, at most config.TERM_LINKS_MAX. Used for the "Words in this answer" links.
    """
    t = normalise(text)
    first_seen = {}  # term -> position of its first mention
    for name, entry in all_names():
        match = re.search(rf"\b{re.escape(name)}\b", t)
        if match:
            term = entry["term"]
            first_seen[term] = min(first_seen.get(term, match.start()), match.start())
    in_order = sorted(first_seen, key=first_seen.get)[:config.TERM_LINKS_MAX]
    by_term = {entry["term"]: entry for entry in GLOSSARY}
    return [by_term[term] for term in in_order]


def mark_terms(text: str) -> str:
    """
    Return the answer text with the FIRST mention of each glossary term wrapped in a
    dotted underline that shows the term's meaning in a small bubble on hover or tap.
    The look is defined by the "term" style rule in app.py.

    Safety: the answer is HTML-escaped first, so any "<...>" in it shows as plain text
    and can't run in the page. Only our own <span> tags are added afterwards.
    """
    marked = html.escape(text, quote=False)
    finished = []  # the finished underline + bubble for each marked term

    for entry in terms_in(text):
        # Any of the entry's names; "-" also matches the AI's special hyphens (‑ and ‐).
        names = [entry["term"]] + entry["also_called"].split("|")
        patterns = sorted((re.escape(n.strip()) for n in names), key=len, reverse=True)
        pattern = "|".join(p.replace(r"\-", "[-‑‐]") for p in patterns)
        bubble = (f"<span class='term-tip'><b>{html.escape(entry['term'])}:</b> "
                  f"{html.escape(entry['meaning'], quote=False)}</span>")

        def placeholder(match: re.Match) -> str:
            # tabindex="0" lets a tap (phones) or the Tab key focus the word, which opens the bubble.
            finished.append(f"<span class='term' tabindex='0'>{match.group(1)}{bubble}</span>")
            return f"\x00{len(finished) - 1}\x00"

        # First put a placeholder (no letters in it), so the next term's search can't match
        # words inside an earlier term's bubble text.
        marked = re.sub(rf"\b({pattern})\b", placeholder, marked, count=1, flags=re.IGNORECASE)

    # Now swap every placeholder for its finished underline + bubble.
    return re.sub(r"\x00(\d+)\x00", lambda m: finished[int(m.group(1))], marked)


# Runs only when you run this file directly: test which term a question finds.
if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else "What is a waiting period?"
    entry = find_term(question)
    if entry:
        print(f"Term: {entry['term']}\n\nMeaning: {entry['meaning']}\n\nExample: {entry['example']}")
    else:
        print("Not a 'what does this term mean' question (no glossary term + definition phrase).")
