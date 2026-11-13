"""
config.py
---------
WHAT THIS FILE DOES:
    Holds every setting for the project in one place.
    Other files never hard-code a model name, path or number; they import it from here:

        import config
        config.LLM_MODEL

    To change how the project behaves, change it here and nowhere else.
    Secrets (like the API key) are NOT written here. They live in the .env file,
    which this file loads.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Read the .env file in this folder and put its values into the environment.
load_dotenv()

# The folder this config.py file sits in (the project folder).
# Every path below is built from it, so the project works no matter where you run it from.
PROJECT_DIR = Path(__file__).parent

# ---------------------------------------------------------------------------
# Policy documents
# ---------------------------------------------------------------------------

# Folder with the downloaded policy PDFs/HTML (made by download_india_health_policies.py).
DOCS_DIR = PROJECT_DIR / "india_health_policies"

# The list of documents with their details (insurer, product, document type, ...).
MANIFEST_PATH = DOCS_DIR / "manifest.csv"

# ---------------------------------------------------------------------------
# Chunking (splitting documents into small pieces we can search)
# ---------------------------------------------------------------------------

# Target size of one chunk, in characters. Roughly 4 characters = 1 token,
# so 1,000 characters is about 250 tokens.
# Why this size: the search model (see "Search index" below) only reads the first
# 256 tokens of a chunk and ignores the rest, so chunks must stay under that.
CHUNK_SIZE_CHARS = 1000

# How much text each chunk repeats from the end of the previous chunk.
# This overlap means a sentence cut at a chunk border still appears whole in one of them.
CHUNK_OVERLAP_CHARS = 150

# ---------------------------------------------------------------------------
# Search index (ChromaDB)
# ---------------------------------------------------------------------------

# Folder where ChromaDB saves the index. Created by rag/build_index.py.
VECTOR_STORE_DIR = PROJECT_DIR / "vector_store"

# Name of the table ("collection") inside ChromaDB that holds our chunks.
COLLECTION_NAME = "policy_chunks"

# The embedding model (turns text into numbers that capture meaning) is ChromaDB's
# built-in default: all-MiniLM-L6-v2. It runs on your computer, free, no API key.
# It is downloaded (~80 MB) the first time you build the index.

# How many chunks search picks for each question.
TOP_K = 5

# Hybrid search (see rag/retrieve.py): every single search, meaning-based or keyword-based,
# contributes its best SEARCH_CANDIDATES chunks to the combined ranking.
SEARCH_CANDIDATES = 20

# Used when combining rankings (Reciprocal Rank Fusion): each chunk earns 1 / (RRF_K + rank)
# from every ranking it appears in. 60 is the standard value; a larger number makes
# a top rank matter less compared with appearing in many rankings.
RRF_K = 60

# A chunk found by search can start or end mid-clause. So we also send the AI this many
# chunks before and after each one, joined into a single passage (whole clauses).
# 5 chunks x up to 3 = at most ~15 chunks x ~250 tokens = ~3,750 tokens of policy text,
# which leaves room for instructions and the answer within the free plan's 8,000 tokens per minute.
NEIGHBOUR_CHUNKS = 1

# People say "knee replacement"; policies say "joint replacement" and "specific disease
# waiting period". So before searching, the AI rewrites the question into extra searches
# in policy language: one each for the benefit, its waiting period, its exclusion and its
# limit (the instructions are in rag/prompts.py). We search with all of them plus the
# original question. If you change this number, also change the prompt.
NUM_SEARCH_QUERIES = 4

# ---------------------------------------------------------------------------
# Conversation (follow-up questions)
# ---------------------------------------------------------------------------

# How many earlier question-and-answer pairs the AI sees, so it understands follow-ups
# like "what if it was already a problem before I bought it?".
# Each pair adds ~400 tokens; 2 keeps a question within the free plan's 8,000 tokens per minute.
CHAT_HISTORY_TURNS = 2

# ---------------------------------------------------------------------------
# Glossary (plain-language meanings of insurance terms, for beginners)
# ---------------------------------------------------------------------------

# Hand-written, reviewed meanings and examples. Shown exactly as written; the AI never changes them.
GLOSSARY_PATH = PROJECT_DIR / "glossary.csv"

# A question counts as "what does this term mean?" when it names a glossary term AND
# contains one of these phrases. Then the answer starts with the simple meaning.
DEFINITION_PHRASES = ["what is", "what's", "what are", "what does", "mean", "explain", "define", "definition"]

# ---------------------------------------------------------------------------
# Showing sources in the app (rag/sources.py)
# ---------------------------------------------------------------------------

# A line that appears in at least this many chunks of the same document is a page
# header or footer (e.g. the insurer's name and address on every page), so we hide it.
# Real policy text repeats in at most ~8 chunks; headers repeat in 30-50.
HEADER_MIN_REPEATS = 10

# How many "key lines" (the sentences that back up the answer) to show per source.
KEY_LINES_PER_SOURCE = 2

# So people can open the real policy at the cited page, the app serves copies of the
# documents. Streamlit only serves files inside a folder called "static" next to app.py
# (switched on in .streamlit/config.toml). rag/build_index.py copies the documents there.
STATIC_DOCS_DIR = PROJECT_DIR / "static" / "policies"

# The web address of that folder, as the browser sees it.
STATIC_DOCS_URL = "app/static/policies"

# ---------------------------------------------------------------------------
# Policy information shown in the app (rag/policy_info.py)
# ---------------------------------------------------------------------------

# One row per policy: plan type, version, whether it's an older version, and a short note.
POLICIES_PATH = PROJECT_DIR / "policies.csv"

# "Policy at a glance": key facts per policy, written by hand from the PDFs and checked,
# each with the page it came from. Policies without rows here show no fact cards yet.
POLICY_FACTS_PATH = PROJECT_DIR / "policy_facts.csv"

# ---------------------------------------------------------------------------
# The app's name
# ---------------------------------------------------------------------------

# The name is always shown with a descriptor that says what the app does: it helps people
# UNDERSTAND their policy (not choose one, which would be advice).
APP_NAME = "Insura"
APP_DESCRIPTOR = "Understand your health policy, without the complexity."  # shown on the page
APP_SHORT_DESCRIPTOR = "Health policy, made simple"  # browser tab, where space is tight

# The logo (a white shield with a tick on teal). Kept in static/ so the browser can load it:
# used as the browser tab icon (file path) and beside the page heading (web address).
LOGO_PATH = PROJECT_DIR / "static" / "logo.svg"
LOGO_URL = "app/static/logo.svg"

# At most this many "Words in this answer, explained" links under an answer,
# so the row stays short. Terms are listed in the order they first appear.
TERM_LINKS_MAX = 5

# Shown as buttons when a chat is empty, because many people don't know what to ask.
# Written to make sense for any policy in the list.
EXAMPLE_QUESTIONS = [
    "How long must I wait before I can make a claim?",
    "I already have diabetes. When will it be covered?",
    "Will I have to pay part of the hospital bill myself?",
    "Is there a limit on hospital room rent?",
]

# ---------------------------------------------------------------------------
# Tests (evals/)
# ---------------------------------------------------------------------------

# Test questions with the facts a correct answer must contain.
EVAL_QUESTIONS_PATH = PROJECT_DIR / "evals" / "questions.csv"

# Each test run saves every answer here, so you can read the ones that failed.
EVAL_RESULTS_DIR = PROJECT_DIR / "evals" / "results"

# Seconds to wait between questions. One answer uses ~5,000 tokens and the free plan
# allows 8,000 tokens per minute, so we ask about one question per minute.
EVAL_PAUSE_SECONDS = 60

# ---------------------------------------------------------------------------
# AI model (Groq)
# ---------------------------------------------------------------------------

# Your secret key from console.groq.com, read from the .env file.
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# Groq's most capable production model (131k-token context, supports prompt caching).
LLM_MODEL = "openai/gpt-oss-120b"

# How much the wording varies between answers. 0 = always the same, 1 = more creative.
# Low, because we want careful, factual answers about policies.
LLM_TEMPERATURE = 0.2

# This model "thinks" before it answers: "low", "medium" or "high".
# More thinking = better checking of exclusions and limits, but uses more tokens.
LLM_REASONING_EFFORT = "medium"

# Upper limit on tokens the model may produce per answer (its thinking + the answer).
# Free plan allows 8,000 tokens per minute in total (prompt + answer), so we keep this modest.
LLM_MAX_OUTPUT_TOKENS = 2000

# A smaller, faster model for the simple job of rewriting a question into search terms
# (see rag/retrieve.py). Groq counts rate limits per model, so this also keeps the
# main model's free-plan token budget for the actual answer.
REWRITE_MODEL = "openai/gpt-oss-20b"
REWRITE_REASONING_EFFORT = "low"

# ---------------------------------------------------------------------------
# Access code (for a small test group on the hosted app)
# ---------------------------------------------------------------------------

# The code testers must type before they can use the app, read from .env (on your
# laptop) or from the host's Secrets (on Streamlit Cloud). Change it to cut off access.
# If it's not set, the app opens without asking, so local testing is unchanged.
ACCESS_CODE = os.getenv("ACCESS_CODE")
