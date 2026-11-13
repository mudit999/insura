"""
rag/policy_info.py
------------------
WHAT THIS FILE DOES:
    Reads the hand-written information about each policy that the app shows
    before anyone asks a question. No AI is used, so it is instant and free.

      - policies.csv:      plan type, version, older-version flag and a short note
      - policy_facts.csv:  "Policy at a glance" facts (e.g. "New illness covered after: 30 days"),
                           each with the document and page it came from, and the
                           policy's own words ("policy_says") so a reviewer can check it.

TRY IT:
    .venv/bin/python -m rag.policy_info
"""

import csv

import config


def policy_labels(insurer: str, product: str) -> dict:
    """The row from policies.csv for this policy (empty dict if it has none)."""
    with open(config.POLICIES_PATH, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["insurer"] == insurer and row["product"] == product:
                return row
    return {}


def policy_facts(insurer: str, product: str) -> list[dict]:
    """The "at a glance" facts for this policy, in file order (empty list if none yet)."""
    with open(config.POLICY_FACTS_PATH, encoding="utf-8") as f:
        return [
            row for row in csv.DictReader(f)
            if row["insurer"] == insurer and row["product"] == product
        ]


# Runs only when you run this file directly: print the facts for one policy.
if __name__ == "__main__":
    print(policy_labels("Star Health", "Family Health Optima"))
    for fact in policy_facts("Star Health", "Family Health Optima"):
        print(f"- {fact['label']}: {fact['value']} ({fact['detail']}) [page {fact['page']}]")
