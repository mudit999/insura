# Insura — Understand your health policy, without the complexity (India)

*The name is always shown with its descriptor, which makes clear the app helps people
understand a policy, not choose one. Both are set in `config.py` (`APP_NAME`,
`APP_DESCRIPTOR`, and `APP_SHORT_DESCRIPTOR` for the browser tab).*

Ask questions about an Indian health insurance policy in everyday language and get a
plain-English answer, with every fact linked to the clause and page it came from.

> "My father needs a knee replacement. Will the policy pay for it?"
>
> **It depends.** Joint replacement is on the list of conditions with a 24-month waiting
> period [1]. If the knee problem is pre-existing, it's covered only after 36 months, and
> only if it was declared when buying [3]...
>
> Sources: [1] Policy wording, page 15 · [3] Prospectus, page 11

## Main features

A RAG-based app: the answers come from the policy documents, found by search. Under the hood:
- **ChromaDB** with **all-MiniLM-L6-v2** embeddings, plus keyword search (hybrid)
- **Groq API**: `openai/gpt-oss-120b` writes the answers; `openai/gpt-oss-20b` rewrites the question for search

1. **Ask a question**: plain-language answers about a policy, follow-up questions understood
2. **Citations**: every fact is numbered, with a link to the exact page in the original policy PDF
3. **Insurance terms in answers**: insurance words in an answer are recognised and underlined; hover or tap one for its meaning
4. **Insurance terms guide**: 22 terms in simple words, each with a person-and-rupee example
5. **Policy at a glance**: key facts per policy as cards, each linked to its page

## What it is, and what it is not

| ✅ It is | ❌ It is not |
|---|---|
| A tool that **explains** what a policy says | A tool that **recommends** which policy to buy (in India, insurance advice is regulated by IRDAI) |
| Answers grounded in the policy text, with citations | A claim decision (only the insurer decides claims) |
| **v1:** questions about policies in our collection | A premium calculator or sales tool |
| **v2 (planned):** upload your own policy and ask | |

---

## Why RAG?

**RAG (Retrieval-Augmented Generation)** means: before the AI answers, we *retrieve* the
relevant parts of the actual policy and make the AI answer *only from those*.

### Why not just ask an AI chatbot?

When an AI answers from memory, it:
- **guesses** details of a specific 50-page contract, and may mix up products or versions;
- may be **out of date**, because insurers revise wordings every year or two;
- **can't show proof**, so the user can't check the answer.

In insurance, a wrong "yes, you're covered" can cost someone real money. Grounding every
answer in the document, with a citation, is the whole point.

### Why collect a set of policies?

- Most people don't have their policy PDF to hand.
- Finding the right document is hard: links move, sites block downloads, and the same
  product exists in several versions. A checked collection means the right wording.
- With documents we hold, we know the correct answers, so we can **test** accuracy.
- People choosing a policy can understand it before buying.

### Alternatives we considered

| Approach | Good at | Problem | Verdict |
|---|---|---|---|
| Plain AI, no documents | Cheap, simple | Guesses, may be outdated, no citations | ❌ |
| Whole policy in the prompt | Sees every clause and cross-reference | A policy is ~30–60k tokens; the free Groq plan allows 8k per minute | ❌ for now |
| **Chunk-based RAG (this project)** | Sends only the relevant ~2.5k tokens; works on the free plan; citable | Search can miss a clause (see [ISSUES.md](ISSUES.md)) | ✅ |
| Fine-tuning a model on policies | Learns the style | Expensive, stale after every revision, still can't cite, still invents | ❌ |
| Database of key facts (waiting periods, co-pays as fields) | Exact numbers, fast comparisons | Can't answer open "what if…" questions | Later, for comparisons |
| FAQ pages / human advisor | Trustworthy | Doesn't scale; can't handle each person's situation | ❌ |

### Do we need an agent framework (e.g. Strands)?

No. Agents help when the AI must *decide its own steps* (which tool to call, when to stop).
Our flow is the same every time: rewrite → search → answer. Plain function calls are
simpler to read, test and debug.

---

## Architecture

### How a question is answered

```
 Customer picks a policy and asks: "Will the policy pay for my father's knee replacement?"
                                      │
                                      ▼
 1. REWRITE ─ small AI model (gpt-oss-20b) turns everyday words into policy language,
              as 4 searches: the benefit · its waiting period · its exclusion · its limit
              e.g. "joint replacement cover", "specific disease waiting period knee", ...
                                      │
                                      ▼
 2. SEARCH  ─ only the chosen policy's chunks, two ways, for each search:
              • MEANING search (ChromaDB embeddings): same meaning, different words
              • KEYWORD search (BM25): exact words like "waiting period", "30"
              All ranked lists combined (Reciprocal Rank Fusion) → best 5 chunks
                                      │
                                      ▼
 3. EXPAND  ─ add the chunk before and after each one, joined into whole passages,
              so the AI reads complete clauses, not fragments
                                      │
                                      ▼
 4. ANSWER  ─ main AI model (gpt-oss-120b) gets: rules + numbered passages + question
              Rules: use only the passages · check waiting periods/exclusions/limits ·
              cite every fact [n] · never treat silence as "not there" · plain English
                                      │
                                      ▼
 5. CITE    ─ [n] numbers turned into "Policy wording, page 15" so the user can check
```

**Follow-up questions:** the last 2 questions and answers (`CHAT_HISTORY_TURNS`) are passed
along. The rewriter sees the earlier questions, so "what if it was already a problem?" is
searched as a question about the knee. The answering AI sees the earlier answers as chat turns.

**New topic or follow-up? The app decides by itself.** People rarely clear the chat when
they change subject, and old answers about something else can muddle a new one. So in the
same call that rewrites the question, the small model starts its reply with
"FOLLOW-UP: yes" or "FOLLOW-UP: no". For a new topic, the answer ignores the earlier
conversation, and the app shows "↺ Answered as a new question" under it. If the model
forgets the line, the app keeps the conversation, which is the safe choice. Tested with
`evals/run_follow_up_tests.py`: 11/12 correct, in each of 3 runs. The
"Not getting a relevant answer? Start a new topic" button is a backup for the rare miss.

### Preparing the documents (run once, offline)

```
download_india_health_policies.py → india_health_policies/*.pdf + manifest.csv
        │
        ▼
rag/load_documents.py   PDF/HTML → text, page by page (page numbers kept for citations)
        │
        ▼
rag/chunking.py         pages → ~250-token chunks, cut at sentence ends, 150-char overlap
        │
        ▼
rag/build_index.py      chunks → embeddings → ChromaDB (vector_store/)
```

### Project structure

```
Insurer/
├── app.py                     the web page (Streamlit): pick a policy, chat, see sources
├── config.py                  ⭐ every setting (models, sizes, paths); all files import it
├── glossary.csv               22 insurance words in plain language, with examples (hand-written, reviewed)
├── policies.csv               per policy: plan type, version, older-version flag, short note
├── policy_facts.csv           "Policy at a glance" facts, each with document, page and the policy's own words
├── .env                       your GROQ_API_KEY (secret; copy from .env.example)
├── requirements.txt
├── download_india_health_policies.py   fetches the policy documents
├── india_health_policies/     the documents + manifest.csv
├── vector_store/              the search index (generated by rag/build_index.py)
├── static/policies/           copies of the documents the app links to (made by rag/build_index.py)
├── static/logo.svg            the Insura logo: white shield + tick on teal (tab icon and heading)
├── .streamlit/config.toml     Streamlit settings (lets the app serve static/)
├── rag/
│   ├── llm.py                 the ONLY file that talks to Groq
│   ├── load_documents.py      PDF/HTML → text per page
│   ├── chunking.py            pages → chunks
│   ├── build_index.py         chunks → ChromaDB index
│   ├── retrieve.py            rewrite + hybrid search + neighbour expansion
│   ├── glossary.py            loads glossary.csv; spots "what does X mean?" questions
│   ├── sources.py             makes cited extracts readable: cleans PDF text, picks key lines, bolds numbers
│   ├── policy_info.py         reads policies.csv and policy_facts.csv for the app
│   ├── prompts.py             all instructions given to the AI, in plain text
│   └── answer.py              the full pipeline: retrieve → prompt → answer → sources
├── evals/
│   ├── questions.csv          test questions with hand-checked correct facts
│   ├── run_evals.py           scores the system
│   └── results/               every test run's answers
├── README.md                  this file
└── ISSUES.md                  known problems and possible fixes
```

### Key design decisions

| Decision | Why |
|---|---|
| **Groq, `openai/gpt-oss-120b`** for answers | Groq's strongest production model; 131k context; prompt caching |
| **`openai/gpt-oss-20b`** for rewriting | A simple job; Groq counts rate limits per model, so this keeps the main model's free budget for answers |
| **Search one policy at a time** | Text from another insurer can never leak into an answer |
| **~250-token chunks** | The built-in embedding model ignores anything after 256 tokens |
| **150-character overlap** | A sentence cut at a chunk border still appears whole in the next chunk |
| **Neighbour expansion** | Small chunks are best for *search*; whole clauses are best for the *AI* |
| **Hybrid search (meaning + keyword)** | Meaning search links "knee" with "joint replacement"; keyword search catches exact terms buried in mixed chunks |
| **Question rewriting** | People and policies use different words. "Knee replacement" went from rank 156 to rank 1 |
| **Local embeddings (ChromaDB default)** | Groq has no embeddings API; this is free, needs no key, runs on your computer |
| **Prompts in their own file** | Changing AI behaviour usually means editing text, not code |
| **Hand-checked test set** | Answers vary between runs, so reading one answer proves little |
| **Default PDF reading order** | The "sorted" mode mixed lines from two-column pages into nonsense |
| **Hand-written glossary for beginners** | A definition should be the same for every user and checked once by a human. If the AI wrote it each time, it could drift or slip into non-Indian terms (on day one it explained a waiting period as "after you enroll") |

### The app's page, top to bottom

1. **Intro:** what the tool does, plus three trust points (answers only from the policy,
   every fact has a source, not advice). Under it, a **"Confused by an insurance term? Look it up"**
   button (on phones: "Confused by a term? Look it up") opens the glossary **side by side** with
   the page: the page moves into a left column and the words appear on the right, both usable
   at once (the button then reads "Close term list"). The phone label is shown with a small
   style rule based on screen width (under 640 px). The label has no word count: "learn 22
   words" sounded like homework. Insurance words mean the same for every policy, so it's there before anyone
   chooses one. The earlier version, a pop-up panel sliding over the page, is kept in
   `app.py` as commented-out code, with steps to switch back.
2. **Choose a policy:** nothing is pre-selected. Labels show the plan type, the version
   (orange and a warning for older versions) and which documents we hold.
3. **Two tabs for the chosen policy:**
   - **Policy at a glance:** 6 key facts as cards (e.g. "New illness covered after: 30 days"),
     each linking to its page in the PDF. Hand-written from the documents and checked
     (`policy_facts.csv`), so they load instantly and cost no tokens. All 14 policies have
     5–6 facts; an automatic check confirms each fact's quoted policy text is on its linked page.
   - **Ask a question:** the chat, with example questions and sources under every answer.

The open tab is remembered between questions (`st.tabs(..., key=..., on_change="rerun")`),
so asking a question doesn't jump back to the first tab.

### Readable sources

**Inside the answer text**, the first mention of each insurance term has a **dotted teal
underline** (the usual web sign for "this word has an explanation"). Hovering (laptop) or
tapping (phone) shows its one-sentence meaning in a small bubble; on phones the bubble spans
the answer's width so it never runs off the screen. This is `mark_terms` in
`rag/glossary.py`, which HTML-escapes the answer first, so only our own tags become HTML.
People read the answer, not the links below it, so the help sits where the word is.

Under every answer, always in this order:
1. **📖 Words in this answer, explained**: one link per glossary term the answer mentions
   (found by simple word matching in `rag/glossary.py`, `terms_in`, with no AI). Clicking one opens
   the terms panel at that term. The panel also lists **"In your conversation"**: every
   term that has come up so far. On wider screens the panel stays pinned in view while the
   chat scrolls.
2. **📄 Where this comes from in the policy**: the citations (below).

The two are kept visibly different (book icon vs document icon, chips vs a box, purpose-named
labels), so people don't confuse "what does this word mean" with "where is the proof".

Every fact in an answer carries a citation like [1]. The **"Where this comes from in the
policy"** box under the answer shows, for each citation, the document and page, then:
- **Key lines:** the 1–2 sentences that back up the answer, with amounts, % and time periods in bold;
- **"Open page N of the policy document ↗":** opens the real PDF in a new browser tab, at that page.

The cleaning (`rag/sources.py`, no AI) removes page headers and footers, joins lines that the
PDF broke mid-sentence, and keeps list items and table rows on their own lines. It tells a
wrapped line from a table cell by length: a wrapped line is nearly as wide as the widest
lines around it.

**How the PDF link works:** Streamlit can serve files from a folder called `static` next to
`app.py` (switched on in `.streamlit/config.toml`). `rag/build_index.py` copies the documents to
`static/policies/`, and the link adds `#page=N`, which browsers' PDF viewers use to jump to that
page. Only files inside `static/` can be reached; requests for anything else (like `.env`) are refused.

### Help for people new to insurance

Policy wordings define terms in legal language ("a cost sharing requirement... the insured
will bear a specified percentage of the admissible claims amount"). For beginners:

- **`glossary.csv`** holds 22 common words (waiting period, co-payment, sum insured, cashless...).
  Each has a one-sentence meaning in everyday words, an example with a person and rupee amounts,
  and a `backed_by` column naming the policy clause that supports it.
- The **"Confused by an insurance term? Look it up"** button, under the app's intro, shows these
  instantly in a panel beside the page, with no AI and no tokens used. It's available before
  choosing a policy.
- **"What does X mean?" questions** get a two-part answer:
  **In simple words** (the glossary text, copied exactly) and then
  **In this policy** (at most 3 facts from the actual policy, with citations).
  A question counts as one when it names a glossary word *and* contains a phrase like
  "what is", "mean" or "explain" (`DEFINITION_PHRASES` in `config.py`).

### Free-plan budget (per question)

| Part | Tokens (approx.) |
|---|---|
| Instructions | ~700 |
| Policy passages | ~2,000–3,100 |
| Answer (thinking + text) | up to 2,000 |
| Conversation history (follow-ups only) | ~400 per earlier question, max 2 |
| **Total** | **~5,000–6,800** of the 8,000 allowed per minute |

---

## Getting started

Needs Python 3.12 (the project's `.venv` uses it; some libraries don't support 3.15 yet).

1. Create the environment and install the libraries:
```bash
uv venv --python 3.12 .venv
```
```bash
uv pip install --python .venv/bin/python -r requirements.txt
```

2. Add your Groq key (from console.groq.com/keys):
```bash
cp .env.example .env
```
Then put your key in `.env`: `GROQ_API_KEY=gsk_...`

3. Download the documents and build the search index (~3 minutes):
```bash
.venv/bin/python download_india_health_policies.py
```
```bash
.venv/bin/python -m rag.build_index
```

4. Open the web app (in your browser at http://localhost:8501):
```bash
.venv/bin/streamlit run app.py
```
Pick a policy in the sidebar and ask away. Allow about a minute between questions on the
free Groq plan. Each answer has a **Sources** section showing the exact policy text used.

Or ask from the terminal (lists policies if you leave out the arguments):
```bash
.venv/bin/python -m rag.answer 10 "My father needs a knee replacement. Will the policy pay for it?"
```

### Look inside each step

| Command | Shows |
|---|---|
| `.venv/bin/python -m rag.llm` | a test call to Groq |
| `.venv/bin/python -m rag.load_documents` | pages extracted per document |
| `.venv/bin/python -m rag.chunking` | chunks per document |
| `.venv/bin/python -m rag.retrieve 13 "question"` | the searches used and the passages found |
| `.venv/bin/python -m evals.run_evals` | test score (~13 min on the free plan) |

---

## Deploy (Streamlit Community Cloud, for a small test group)

The app runs on Streamlit's free servers. The browser talks only to that server, and the
server calls Groq with your key, which is kept in the host's Secrets (never in the code).
Testers need the link and a shared **access code**; nobody needs an account.

What is uploaded: the code, the CSV files, the documents (`india_health_policies/`,
`static/`) and the ready-made search index (`vector_store/`), so the server doesn't have to
rebuild it. `.gitignore` keeps `.env`, `.venv/` and test results out.

1. Put the code in a **private** GitHub repository (private code, public app).
2. At share.streamlit.io, sign in with GitHub and create an app: your repo, branch `main`,
   file `app.py`. Under **Advanced settings**, choose Python **3.12**.
3. In **Secrets**, paste (your own values):
   ```
   GROQ_API_KEY = "gsk_..."
   ACCESS_CODE = "choose-a-code"
   ```
   Streamlit passes these to the app as environment settings, which `config.py` reads.
4. Deploy. The first start takes a few minutes (it installs the libraries and downloads the
   small embedding model).
5. Share the link and the code. To cut off access, change `ACCESS_CODE` in Secrets.
   To update the app, push a new commit; it redeploys by itself.

On the free Groq plan everyone shares one key's limit (about one question a minute in total),
so tell testers to wait a minute if they see the "busy" message.

---

## Current status

- ✅ Documents, chunking, index, hybrid search, answers with citations, test set
- ✅ Web app with follow-up questions (step 8). The app tells follow-ups from new topics by
  itself; `evals/run_follow_up_tests.py` checks that judgement (11/12).
- 📋 Known problems and fixes: **[ISSUES.md](ISSUES.md)**
- Test results so far: 11/12 on the full set (before hybrid search; a full re-run is pending),
  and with hybrid search the expected clause is found in 35 of 36 search runs
