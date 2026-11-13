"""
evals/run_evals.py
------------------
WHAT THIS FILE DOES:
    Tests the whole system against questions whose correct answers we checked by hand
    in the policy documents (evals/questions.csv), and gives a score.

    Why: the AI's answers vary from run to run, so reading one answer proves little.
    A fixed test set lets us measure a change: run the tests, change something, run again,
    compare the scores.

    HOW A QUESTION IS SCORED (simple text checks, so you can see exactly why it passed):
      - must_include:     facts the answer must contain. Groups are separated by " ; "
                          and ALL groups must appear. Inside a group, "|" separates
                          accepted alternatives, e.g. "36 months|3 years".
      - must_not_include: wrong facts that must NOT appear, e.g. "48 months".
    Before checking, the answer is lower-cased, bold marks (**) are removed, special
    spaces and hyphens become normal ones, and thousands commas are dropped ("5,000" -> "5000").

    Every answer is saved to evals/results/, so you can read the failures in full.

TRY IT:
    .venv/bin/python -m evals.run_evals
    (About 1 minute per question because of the free plan's rate limit.)
"""

import csv
import re
import time
from datetime import datetime

import config
from rag.answer import answer


def normalise(text: str) -> str:
    """Make the answer easy to check: lower case, plain hyphens, no bold, no thousands commas."""
    text = text.lower().replace("**", "")
    # The AI sometimes uses invisible special spaces ("36 months", "5 %").
    # \s matches every kind of space, so this turns them all into a normal space.
    text = re.sub(r"\s+", " ", text)
    text = text.replace(" %", "%")  # "5 %" -> "5%"
    # The AI sometimes writes special hyphens ("36‑month"); turn them into a normal "-".
    for odd_hyphen in ["‐", "‑", "‒"]:
        text = text.replace(odd_hyphen, "-")
    # Drop commas inside numbers: "5,000" -> "5000". Indian amounts like "5,00,000" have
    # two commas next to each other's digits, so we do it twice.
    text = re.sub(r"(\d),(\d)", r"\1\2", text)
    text = re.sub(r"(\d),(\d)", r"\1\2", text)
    return text


def check(answer_text: str, must_include: str, must_not_include: str) -> tuple[list, list]:
    """Return (missing facts, forbidden facts found). Both empty = PASS."""
    text = normalise(answer_text)

    missing = []
    for group in filter(None, (g.strip() for g in must_include.split(";"))):
        alternatives = [a.strip().lower() for a in group.split("|")]
        if not any(a in text for a in alternatives):
            missing.append(group)

    forbidden = [w.strip() for w in must_not_include.split("|") if w.strip() and w.strip().lower() in text]
    return missing, forbidden


def run() -> None:
    with open(config.EVAL_QUESTIONS_PATH, encoding="utf-8") as f:
        questions = list(csv.DictReader(f))

    results = []
    for i, q in enumerate(questions):
        if i > 0:
            time.sleep(config.EVAL_PAUSE_SECONDS)  # stay within the free plan's tokens per minute

        print(f"[{q['id']}] {q['insurer']} - {q['product']}: {q['question']}")
        try:
            result = answer(q["question"], q["insurer"], q["product"])
            missing, forbidden = check(result["answer"], q["must_include"], q["must_not_include"])
            status = "PASS" if not missing and not forbidden else "FAIL"
            answer_text = result["answer"]
            sources = "; ".join(f"[{s['number']}] {s['source']}" for s in result["sources"])
        except Exception as error:  # e.g. rate limit; record it and carry on
            status, missing, forbidden, answer_text, sources = "ERROR", [], [], str(error), ""

        detail = ""
        if missing:
            detail += f" missing: {missing}"
        if forbidden:
            detail += f" wrong facts: {forbidden}"
        print(f"    {status}{detail}\n")

        results.append({
            "id": q["id"], "status": status, "question": q["question"],
            "missing": "; ".join(missing), "wrong_facts": "; ".join(forbidden),
            "sources": sources, "answer": answer_text,
        })

    # Save every answer so failures can be read in full.
    config.EVAL_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.EVAL_RESULTS_DIR / f"run_{datetime.now():%Y%m%d_%H%M}.csv"
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    passed = sum(r["status"] == "PASS" for r in results)
    print(f"Score: {passed}/{len(results)} passed. Answers saved to {out_path}")


if __name__ == "__main__":
    run()
