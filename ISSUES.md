# Known Issues

Everything we know is wrong, weak or missing, found while building and testing.
Each issue says what happens, how we know (evidence), and the likely fix.

**Severity**
- 🔴 **High**: can give a user a wrong or harmful answer
- 🟠 **Medium**: makes answers worse or less reliable
- 🟢 **Low**: cosmetic, or only matters later

**Status** is `Open` unless noted. Last updated: 9 Nov 2026.

---

## Search and answers

### I-01 🔴 Moratorium question: search sometimes misses the clause
- **What happens:** "After how many years can the insurer no longer reject my claim for something I forgot to disclose?" (Niva Bupa ReAssure 2.0). The moratorium clause (60 months, wording page 22) was missed in 1 of 3 search runs. When it was missed, the answer opened with *"the policy does not set a time..."*, which is a confident wrong claim.
- **Why:** The rewriter writes 4 searches with fixed roles (benefit, waiting period, exclusion, limit). A question about a *rule* like the moratorium doesn't fit those roles.
- **Evidence:** Test question 4. The search check fell from 3/3 to 2/3 after the 4-role change; the answer test failed.
- **Possible fix:** Make the first search "the clause that directly answers the question" instead of "the benefit". Also strengthen prompt rule 7: the first line must never claim something is absent.

### I-02 🟠 Maternity question: everyday word ≠ policy word
- **What happens:** "Will this policy pay for my wife's delivery?" (Care Supreme). The right answer is "No, maternity is excluded (Code Excl18, page 19)". The system says the parts it found don't mention maternity. That's safe, but it isn't the answer.
- **Why:** The rewriter uses "delivery", but the policy says "maternity" and "childbirth". Keyword search has no stemming, so "delivery" doesn't match "deliveries". With good searches the exclusion ranks 8th to 12th, but we keep the top 5.
- **Evidence:** Test question 9. The exclusion chunk wasn't retrieved in 7 of 7 runs, including with more rewriter reasoning.
- **Possible fix:** Add a few common synonyms to the rewrite prompt (delivery → maternity/childbirth); add simple stemming to keyword search; or raise `TOP_K` to 6–8 (costs tokens).

### I-03 🔴 Answers vary between runs
- **What happens:** The same question can get a correct answer one time and a wrong one the next. Before neighbour expansion, the Star diabetes question once said "24 months" (correct: 36).
- **Why:** The rewritten searches differ each run, so the retrieved text differs; the AI's wording also varies.
- **Evidence:** Diabetes question: 1 wrong out of 4 runs before the fix.
- **Possible fix:** Lower `LLM_TEMPERATURE`; run each test question several times and count the pass rate (needs more token budget).

### I-04 🟠 Chunks mix topics and lose their section heading
- **What happens:** A chunk can hold the end of one clause, a full clause and the start of the next, without the heading that says what they are (e.g. "Exclusions"). Search ranks such mixed chunks poorly, and the AI can join a number to the wrong clause.
- **Evidence:** Star's 30-day clause ranked 11th to 66th of 205 for meaning search. The "24 months" diabetes error.
- **Mitigated by:** neighbour expansion (whole clauses reach the AI) and hybrid search (exact words still match).
- **Possible fix:** Attach the most recent section heading to each chunk during chunking.

### I-05 🟠 Page headers and footers repeated inside the text
- **What happens:** Every page's header ("STAR HEALTH AND ALLIED INSURANCE COMPANY LIMITED | POLICY WORDINGS 29 / 43 ... UIN ...") ends up in the middle of chunks. It adds noise to search and wastes tokens.
- **Possible fix:** In `rag/load_documents.py`, drop lines that repeat on most pages of a document.
- **Partly fixed, 9 Nov 2026:** the app's Sources section now hides them (`rag/sources.py`: a line repeated in 10+ chunks of a document is a header). They are still in the text used for *search* and sent to the AI.

### I-28 🟢 "Key lines" are picked by simple word and number matching
- **What happens:** `rag/sources.py` picks the sentences in a source that share the most numbers and words with what the answer said for that citation. It can pick a wrong line: before a fix, "2%" in the answer matched the bare "2" in a list of sum insured options ("1, 1.5, 2, 2.5..."). Fixed by keeping "%" attached; other near-misses are possible.
- **Mitigated by:** "Show full text" is always one click away.
- **Possible fix:** Score whole phrases (e.g. "room rent"), not single words.

### I-06 🟠 Search model reads only the first 256 tokens of a chunk
- **What happens:** ChromaDB's built-in embedding model (all-MiniLM-L6-v2) ignores text after 256 tokens. About 6% of chunks (148), mostly number-heavy tables, have a tail that meaning search can't see. When retrieved, the AI still reads the full text.
- **Mitigated by:** keyword search, which reads every word.
- **Possible fix:** An embedding model that reads 512 tokens (e.g. bge-small-en-v1.5): one config line, one library, rebuild the index.

### I-07 🟢 The AI uses its own citation styles
- **What happens:** gpt-oss sometimes writes `【5】` or `【5†L1-L4】` instead of `[5]`, or adds suffixes like `[3]a`, `[1]iii`.
- **Mitigated by:** `rag/answer.py` converts the 【】 styles to `[5]`. Suffixes are left as they are.
- **Possible fix:** Strip the suffixes too, or ask the model for clause numbers explicitly.

### I-08 🟢 No "nothing relevant found" check
- **What happens:** Search always returns its best 5 chunks, even when nothing in the policy is relevant (e.g. car repairs). We rely on the AI noticing the extracts don't fit.
- **Possible fix:** Skip the AI call when the best combined score is below a threshold. Needs testing to choose the threshold.

### I-18 🔴 AI treats optional add-ons as if they always apply — **Status: Fixed (prompt rule 8), 9 Nov 2026**
- **Fix:** Rule 8 in `rag/prompts.py`: optional or blank (`<>`) features apply only if the customer chose them; a definition alone doesn't mean a feature applies. Test question 13 added.
- **Result:** Q13 passed (1 run). The answer said co-payment and deductible "apply only if you chose them when buying". Not yet checked across several runs (I-03), and section headings (I-04) are still missing.
- **What happens:** In the knee follow-up test (Niva Bupa ReAssure 2.0), the answer said the claim "will still be subject to the policy's co-payment ... which applies to most claims". **That's wrong.** In ReAssure 2.0, co-payment is an **optional benefit** (clause 4.19): it applies only if the customer chose it when buying, at 20%, 30%, 40% or 50% (Prospectus page 32). The CIS shows it as a blank to fill in ("Co-payment of <>%"), because it depends on each person's policy schedule.
- **Why:** The AI received the clause "4.19 Co-Payment: It is the percentage of admissible claim amount You would have to bear" without its section heading ("Optional Benefits"), so it read an optional feature as a standard one. This is the same lost-heading problem as I-04.
- **The same risk affects other answers:** ReAssure 2.0 also has optional *deductibles*, *room type changes* and *pre-existing disease waiting time modification* ("options to modify PED waiting periods - 1 year or 2 year"). So "pre-existing diseases are covered after 36 months" is true only if the customer didn't choose the shorter option. ICICI Elevate has a similar optional PED reduction.
- **Evidence:** Follow-up test, 9 Nov 2026 (terminal); checked against policy wording page 14, prospectus pages 10 and 32-33, CIS pages 2 and 5.
- **Possible fix:**
  1. Prompt rule: "If a feature is an optional benefit, or its value is blank (<>) in the documents, say it applies only if chosen and shown in the customer's policy schedule."
  2. Attach section headings to chunks (I-04), so "Optional Benefits" travels with clause 4.19.
  3. Add a test question: "Will I have to pay part of the bill myself?" for ReAssure 2.0. The correct answer: only if you chose the co-payment option.

### I-23 🔴 Raheja: AI said medicines are "not covered at all" (reversed meaning)
- **What happens:** "Will I have to pay part of the hospital bill myself?" (Raheja QBE Arogya Sanjeevani). The answer said *"Cost of medicines is not covered at all, so you must pay those yourself."* The clause actually says that if your room costs more than the limit, other expenses are cut proportionately **"with the exception of cost of medicines"**, meaning medicines are *not* cut. The AI turned a protection into an exclusion.
- **Also:** The same answer never mentioned the policy's **mandatory 5% co-payment** (clause 9.3), which is the main correct answer.
- **The test wrongly passed:** the checker found "5%" in "5% of the Sum Insured" (the ICU limit). Question 10 now requires "co-pay" *and* "5%", and fails on "medicines are not covered".
- **Evidence:** Run on 9 Nov 2026 after adding rule 8. The same question gave the correct 5% answer in both earlier runs, so this is answer variability (I-03), possibly made worse by the new rule. To be checked.
- **Possible fix:** Re-run Q10 several times to see if rule 8 made the AI cautious about real (mandatory) features; if so, reword rule 8 to say mandatory features must still be stated plainly.

---

## Web app

### I-19 🟢 Desktop app's preview runner can't start the app
- **What happens:** The Claude desktop app's preview runner isn't allowed into the Desktop folder (macOS permission), so `.claude/launch.json` fails with "Operation not permitted".
- **Workaround:** Start it from a terminal: `.venv/bin/streamlit run app.py`.
- **Also:** Streamlit reloads `app.py` when it changes, but *not* `config.py` or the `rag/` files. After changing those, stop the app (Ctrl+C) and start it again. Seen on 9 Nov 2026: new settings in `config.py` caused an `AttributeError` until restart.

### I-20 🟢 Streamlit sends anonymous usage statistics
- **What happens:** By default Streamlit reports anonymous usage stats ("Collecting usage statistics" on startup).
- **Possible fix:** Add `.streamlit/config.toml` with `[browser]` `gatherUsageStats = false`.

### I-21 🟢 Not checked: the Sources section's extract text — **Status: Fixed (checked), 9 Nov 2026**
- **Result:** Checked in the browser: the Sources section shows the document, page and full extract text, and the extract supports the answer (Acko room rent: 2% of sum insured, max ₹5,000/day).

### I-24 🟠 AI cites extracts that don't exist; their facts show no source
- **What happens:** Acko, "Is there a limit on hospital room rent?" The answer cited [1] and [4], but there were fewer than 4 extracts. `rag/answer.py` silently drops out-of-range numbers, so the Sources box said "Sources (1)" and the proportionate-deduction claim had no visible source.
- **Why (likely):** Neighbouring chunks merge into passages (I-04 fix), so a policy can end up with only 2–3 passages. The AI may assume there are more, or mix up numbers.
- **Evidence:** App test, 9 Nov 2026.
- **Possible fix:** Tell the AI how many extracts there are ("You have 3 extracts, numbered 1–3"); in `answer.py`, flag a citation to a missing extract instead of hiding it.

### I-30 🟠 "Policy at a glance" facts need a human review
- **What happens:** `policy_facts.csv` has 79 facts, 5–6 for every one of the 14 policies (all filled on 10 Nov 2026). An automatic check confirmed every fact's `policy_says` quote appears on the exact page its card links to, but the plain-language wording on the cards is Claude's.
- **Worth knowing:**
  - Go Digit Arogya Sanjeevani's summary (CIS) is a template with blanks ("Covered after <<>> months"), so its card says "See your schedule".
  - Digit Supreme Care (group) sets the pre-existing wait and co-pay per employer ("as opted"), so its cards say "As chosen" / "Depends on the option".
  - Left out because the documents give no fixed number: HDFC ERGO's "Secure Benefit" ("an additional amount as specified in the Policy Schedule") and how Niva Bupa's original ReAssure refills cover.
- **Possible fix:** Review the 79 rows (each has the policy's own words beside the plain version).

### I-31 🔴 Answers can cite a clause number as if it were an extract, and overclaim
- **What happens:** Star Family Health Optima, "Will I have to pay part of the hospital bill myself?" The answer cited **[28]**: the policy's clause *number* ("28. Mandatory Co-payment"), not an extract, so no source showed. It also said that under 61 "the hospital bill would be covered in full", although the policy also has an optional voluntary co-payment (page 28). That's the "silence means none" mistake that rule 7 forbids.
- **Evidence:** App test, 9 Nov 2026.
- **Possible fix:** Same as I-24: tell the AI how many extracts it has ("numbered 1 to 4"), and flag citations outside that range. Strengthen rule 7 with an example ("never say 'covered in full'").

### I-36 🔴 Raheja co-pay answer missed the 5% again (I-23 repeating)
- **What happens:** Raheja QBE Arogya Sanjeevani, "Will I have to pay part of the hospital bill myself?" (app, 10 Nov 2026). The answer said the parts of the policy it found "don't specify the exact percentages", but clause 9.3 sets a mandatory **5% co-payment** on every claim. This is the same question as I-23, which also missed the 5%.
- **Likely cause:** the 9.3 clause isn't being retrieved for this wording of the question, or prompt rule 8 (optional features) makes the AI too cautious about mandatory ones.
- **Possible fix:** Check what search returns for this question (`.venv/bin/python -m rag.retrieve`); re-run test Q10 a few times.

### I-35 🟠 ICICI diabetes answer: "covered right away" should be "after 30 days"
- **What happens:** ICICI Lombard Elevate, "I already have diabetes. When will it be covered?" The answer said that with the optional cover listing diabetes, "diabetes is covered right away". The policy (page 17) says that with this optional cover the pre-existing disease exclusion doesn't apply, but a **"reduced waiting period of 30 days"** does. So: covered after 30 days, not immediately. The answer also called it a "Chronic Disease" cover; page 10 suggests its name is "Jumpstart". It also printed a citation twice ("[3][3]").
- **Evidence:** App test by the user, 10 Nov 2026; checked against `icici_elevate_wording` pages 10 and 17.
- **Possible fix:** Prompt rule: "when a waiting period is reduced, give the reduced number; never say 'right away' unless the policy says so". Remove duplicate citations in `rag/answer.py`.

### I-25 🟠 Glossary needs a human review
- **What happens:** `glossary.csv` (22 terms) was drafted by Claude: each fact was checked against a policy clause (the `backed_by` column), but the everyday wording and the examples are Claude's. The app already shows it.
- **Possible fix:** Read every row once; change anything unclear or not quite right. The examples are illustrations (names, amounts), not facts about any one policy.

### I-27 🟠 "In this policy" bullets still slip into legal words
- **What happens:** For "What does co-pay mean?" (Raheja), the simple meaning is copied correctly, but the policy bullets still say things like "taken from each claim's admissible amount, not from the total Sum Insured", and two bullets repeat the same point. The prompt asks for everyday words and no repeats; the model follows this only partly.
- **Evidence:** Two runs on 9 Nov 2026: the first used "cost-sharing rule... admissible claim amount"; after a stricter prompt, bullet 1 became plain ("You must pay 5% of the approved claim amount") but bullets 2–3 did not.
- **Possible fix:** A second short AI pass that rewrites the bullets into plain words (costs tokens), or show only the single most important policy fact for beginner questions.

### I-26 🟢 "What is the waiting period for cataract?" is treated as a beginner question
- **What happens:** Detection (`rag/glossary.py`) only needs a glossary word plus a phrase like "what is". So a specific question that happens to name a term also gets the two-part answer: the simple meaning first, then the cataract facts. That's longer, but not wrong.
- **Possible fix:** Only trigger when nothing follows the term ("what is a waiting period?"), or let the rewriter's AI call decide.

### I-29 🟢 PDF link: not seen opening at the page; small limits
- **What happens:** The "Open page N of the policy document ↗" link was checked to point at the right file and page, and the server sends a real PDF (`application/pdf`, no "download" instruction). But the Claude app's built-in browser pane has no PDF viewer (it offers a download instead), so the jump to the page wasn't watched. Please check it in Chrome or Safari.
- **Also:**
  - A source covering pages 28–29 links to page 28 (where it starts).
  - Acko's link opens the saved web page, which may look unstyled and has no page numbers.
  - If documents change, run `rag/build_index.py` again so `static/policies/` gets the new copies.

### I-34 🟢 Insurance words panel on phones appears at the bottom
- **What happens:** On a laptop, the words panel opens beside the page (right column). On a phone, Streamlit stacks the two columns, so the panel appears after the whole page. With a policy chosen, that's below all the fact cards and the chat, far from the "Learn 22 key words" button. Also on phones, the panel's "Close" button drops onto its own line.
- **Evidence:** Browser check at 375 px wide, 10 Nov 2026.
- **Possible fix:** On narrow screens, show the words just under the button instead (needs a way to know the screen width), or fall back to the pop-up version kept in `app.py` for phones.
- **Also affects (10 Nov 2026):** the "Words in this answer, explained" links. On a phone, clicking one opens the panel at the bottom of the page. The panel is pinned in view only on screens wider than 640 px.
- **Partly fixed (10 Nov 2026):** on screens 640 px or narrower, clicking a term link now scrolls the page down to the panel automatically (a small script in `app.py`). Checked: at 375 px the panel moved from 688 px down the screen to 141 px; on a laptop the page doesn't move. To get back to the chat, people still scroll up themselves.
- **Bug found and fixed (10 Nov 2026):** only the FIRST tap scrolled. Streamlit kept the identical script already on the page and didn't run it again. Fix: each tap's script includes a tap counter, so it's new text every time. Also added `scroll-margin-top` so the panel stops below Streamlit's top bar instead of behind it. Re-tested at 375 px: first tap, a second tap on another term, and a tap with the panel closed all scroll to the panel.

### I-33 🟢 Follow-up or new topic: one borderline miss
- **What happens:** The app decides by itself whether a question continues the conversation (`rag/retrieve.py`). In tests (`evals/run_follow_up_tests.py`, 12 pairs, 3 runs) it scored 11/12 each time. The miss: after "Is cataract surgery covered?", "Will I have to pay part of the hospital bill myself?" is treated as a follow-up. That's arguable (it may mean the cataract bill), and it fails safe: the conversation is kept, as before this feature.
- **Also:** in one app test the new-topic judgement didn't apply, most likely because the first question was stopped by the free plan's per-minute limit, leaving no conversation. A repeat test worked. If the first question fails, there's no earlier conversation, so "new topic" can't apply.
- **Possible fix:** Add more test pairs; if misses show a pattern, add an example of it to the rewrite prompt.

### I-32 🟢 No dark mode option (light only, by choice)
- **What happens:** `.streamlit/config.toml` sets `base = "light"`, so the app always opens light, even on dark-mode devices. In this Streamlit version, a fixed theme also removes the theme choice from the ⋮ menu → Settings, so users can't switch to dark.
- **Decision (10 Nov 2026):** keep light only for now.
- **Possible fix later:** remove `base`, so Streamlit shows its theme switcher again, plus a small script that sets "light" as each visitor's first choice (relies on Streamlit internals, so it could break on updates).

### I-22 🟢 App works only on this computer
- **What happens:** It runs at localhost, so it can't be opened from a phone or by other people. Sharing it would need hosting, plus a paid Groq plan for more than one user.

---

## Documents (data)

### I-09 🔴 Some documents are out of date
- **What happens:** These are older versions, from before IRDAI's 2024 rule changes (for example, the pre-existing disease wait capped at 36 months). Answers may not match what people buy today.

  | Document | UIN on the document | Problem |
  |---|---|---|
  | `arogya_iffco_tokio` | IFFHLIP20161V011920 | 2019–20 version |
  | `arogya_sbi_general` | SBIHLIP20180V011920 | 2019–20 version |
  | `care_supreme_terms` | CHIHLIP23128V012223 | 2022–23; current is CHIHLIP25047V022425 |
  | `arogya_acko_html` | none shown (web page) | Says pre-existing diseases are covered "after a waiting period of 4 years"; current rules cap it at 3 years (found in app test, 9 Nov 2026) |

- **Possible fix:** Find current versions (check the UIN printed in each file), update `download_india_health_policies.py`, rebuild the index.
- **Note (10 Nov 2026):** while writing the "at a glance" facts, IFFCO-Tokio's and SBI General's wordings turned out to already use today's numbers (36 months for pre-existing illness, 60-month moratorium; SBI also a 30-day free look). Their "older version" label may be too strict. Acko (48 months) and Care Supreme (48 months, 15-day free look) really are older.

### I-10 🟠 ICICI Lombard documents missing
- **What happens:** icicilombard.com blocks automated downloads (403). We have the Elevate policy wording (from OneAssure) but not the Elevate prospectus, the Elevate CIS or ICICI's Arogya Sanjeevani wording.
- **Possible fix:** Download them by hand in a browser into `india_health_policies/`, add them to the manifest, rebuild the index.

### I-11 🟠 Some policies have no policy wording (the actual contract)
- **What happens:** For Go Digit Arogya Sanjeevani we only have the CIS (a 4-page summary); for New India Arogya Sanjeevani, only the prospectus. Answers come from summaries, not the contract.
- **Possible fix:** Add their policy wordings. Meanwhile, show this in the app when the policy is picked.

### I-12 🟢 Download script notes don't match the files
- **What happens:** The `version_note` values in `download_india_health_policies.py` are stale for Niva Bupa. The files now carry newer UINs (ReAssure 2.0: NBHHLIP27054V032627; ReAssure: NBHHLIP26050V042526), because Niva updates files at the same links.
- **Possible fix:** Read the UIN from each downloaded file and write that to the manifest, instead of hand-written notes.

### I-13 🟢 Acko policy is a web page, so "page 1" citations
- **What happens:** The Acko document is HTML with no pages, so every citation says "page 1". A few of its paragraphs are longer than a chunk.
- **Possible fix:** Cite the nearest section heading for HTML documents instead of a page.

### I-14 🟢 Potentially confusing policy list
- **What happens:** Niva Bupa "ReAssure (original)" and "ReAssure 2.0" are both listed, so users may pick the wrong one. "Digit Supreme Care (group)" is a group policy (usually through an employer), not one you buy yourself. Care Supreme page 1 is a blank cover image (harmless).
- **Possible fix:** Show a one-line description per policy in the app.

---

## Testing

### I-15 🟠 Simple text checks can pass weak answers
- **What happens:** The checker looks for words like "not covered". Question 9 passed with a safe non-answer ("the parts I found don't mention maternity"). Question 5's check passes for many answers.
- **Possible fix:** Tighten the expected facts (e.g. require "maternity" plus "excluded"), or add an AI-based judge that compares the answer with the correct one (costs tokens).

### I-16 🟠 Small test set, one run per question
- **What happens:** 12 questions across 6 of the 14 policies. One run per question can't measure answer variability (I-03). There are no tests yet for follow-up questions (they're built now, in the app and `answer(history=...)`, but only tested by hand).
- **Possible fix:** Grow to ~30 questions covering every policy; run each 3 times when the budget allows.

---

## Limits of the free Groq plan

### I-17 🟠 About one question per minute, ~30–40 per day
- **What happens:** The free plan allows 8,000 tokens per minute and 200,000 per day for `openai/gpt-oss-120b`, and one answer uses ~5,000–6,000 tokens. A second question within a minute can fail with a rate-limit error (HTTP 429). A full test run uses about a third of the daily budget.
- **Possible fix:** In the app, catch the rate-limit error and show "please wait a minute". For real users, a paid plan.

---

## Not built yet (planned)

- **Uploading your own policy:** planned for version 2.
- **Comparing two policies:** planned for later.
