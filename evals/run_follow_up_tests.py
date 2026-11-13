"""
evals/run_follow_up_tests.py
----------------------------
WHAT THIS FILE DOES:
    Tests the "is this a follow-up or a new topic?" judgement (rag/retrieve.py, rewrite_question).

    People rarely press "Start a new topic", so the app decides by itself: a follow-up uses
    the earlier conversation, a new topic is answered fresh. This checks that judgement on
    question pairs whose right answer we wrote down by hand (evals/follow_up_questions.csv).

    It only uses the small rewrite model (config.REWRITE_MODEL), which has its own free-plan
    limit, so it doesn't use up the main model's budget.

TRY IT:
    .venv/bin/python -m evals.run_follow_up_tests
"""

import csv

import config
from rag.retrieve import rewrite_question

TESTS_PATH = config.PROJECT_DIR / "evals" / "follow_up_questions.csv"


def run() -> None:
    with open(TESTS_PATH, encoding="utf-8") as f:
        tests = list(csv.DictReader(f))

    correct = 0
    for t in tests:
        history = [{"question": t["earlier_question"], "answer": ""}]
        _, is_follow_up = rewrite_question(t["new_question"], history)
        expected = t["is_follow_up"] == "yes"
        ok = is_follow_up == expected
        correct += ok
        said = "follow-up" if is_follow_up else "new topic"
        print(f"{'PASS' if ok else 'FAIL'}  said {said:<9} | {t['earlier_question']}  ->  {t['new_question']}")

    print(f"\nScore: {correct}/{len(tests)}")


if __name__ == "__main__":
    run()
