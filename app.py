"""
app.py
------
WHAT THIS FILE DOES:
    The web page people use. From top to bottom:
      1. A short intro: what this tool does and why its answers can be trusted.
         Under it, a button that opens "Insurance words" (plain-language meanings) in a
         panel BESIDE the page. It's the same for every policy, so it's there before choosing one.
      2. "Choose a policy", with labels (plan type, version, which documents we hold).
      3. Two tabs for the chosen policy:
           - Ask a question:     the chat, with sources under every answer (opens first)
           - At a glance:        key facts as cards, each linking to its page in the PDF

    It is built with Streamlit, which turns a Python script into a web page.
    Streamlit re-runs this whole file from top to bottom every time the user does
    something (picks a policy, sends a question). Anything that must survive between
    runs, like the chat so far, is kept in `st.session_state`.

    The real work happens in rag/ (answer.py, policy_info.py, glossary.py, sources.py);
    this file only shows it.

TRY IT:
    .venv/bin/streamlit run app.py
    (Opens in your browser at http://localhost:8501)
"""

import csv
import hmac

import groq
import streamlit as st

import config
from rag.answer import DOC_TYPE_NAMES, answer
from rag.glossary import GLOSSARY, mark_terms, terms_in
from rag.policy_info import policy_facts, policy_labels
from rag.retrieve import list_policies
from rag.sources import bold_numbers, clean_text, key_lines

# The two tab names. Kept here because the code also uses ASK_TAB to open that tab itself.
ASK_TAB = ":material/chat: Ask a question"
GLANCE_TAB = ":material/fact_check: At a glance"

# Shown under an answer when the app judged the question to be a new topic,
# so it was answered without the earlier conversation (see rag/answer.py).
NEW_TOPIC_NOTE = "↺ Answered as a new question: your earlier questions weren't used for this one."

# "centered" keeps lines of text short enough to read comfortably. While the insurance words
# panel is open, the page switches to "wide" so the page and the words fit side by side.
# (Reading st.session_state before set_page_config is fine: it doesn't draw anything.)
st.set_page_config(
    page_title=f"{config.APP_NAME} – {config.APP_SHORT_DESCRIPTOR}",  # the browser tab's title
    page_icon=config.LOGO_PATH,  # the shield-and-tick logo (an SVG file, sharp at any size)
    layout="wide" if st.session_state.get("show_words", False) else "centered",
)


# ---------------------------------------------------------------------------
# Access code: only people with the shared code can use the hosted test version
# ---------------------------------------------------------------------------
def check_access_code() -> None:
    """
    If config.ACCESS_CODE is set, ask for it before showing anything else.
    A right code is remembered for this visit, so it's asked only once.
    A wrong or missing code stops the page here (st.stop), so no question reaches Groq.
    """
    if not config.ACCESS_CODE or st.session_state.get("access_ok"):
        return

    st.html(
        "<div style='display:flex;align-items:center;gap:.75rem'>"
        f"<img src='{config.LOGO_URL}' alt='' width='44' height='44'>"
        f"<h2 style='margin:0'>{config.APP_NAME}</h2></div>"
    )
    st.write("This is a test version. Enter the access code you were given.")

    # A form, so pressing Enter in the box also submits.
    with st.form("access_form"):
        code = st.text_input("Access code", type="password")
        submitted = st.form_submit_button("Continue", type="primary")

    if submitted:
        # hmac.compare_digest compares safely (takes the same time for any wrong code).
        if hmac.compare_digest(code.strip(), config.ACCESS_CODE):
            st.session_state.access_ok = True
            st.rerun()  # draw the real app straight away
        st.error("That code didn't work. Check it and try again.")
    st.stop()


check_access_code()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def documents_for(insurer: str, product: str) -> list[str]:
    """Which document types we hold for this policy (from manifest.csv)."""
    with open(config.MANIFEST_PATH, encoding="utf-8") as f:
        return [
            row["doc_type"] for row in csv.DictReader(f)
            if row["insurer"] == insurer and row["product"] == product and row["file"]
        ]


def document_name(doc_id: str) -> str:
    """'Policy wording', 'Prospectus' or 'Customer Information Sheet', from manifest.csv."""
    with open(config.MANIFEST_PATH, encoding="utf-8") as f:
        doc_type = next((row["doc_type"] for row in csv.DictReader(f) if row["doc_id"] == doc_id), "")
    return DOC_TYPE_NAMES.get(doc_type, "Policy document")


def document_link(doc_id: str | None, page: int | str | None, label: str = "") -> str:
    """
    A link that opens the policy document in a new browser tab, at the cited page.
    PDFs open at the page ("#page=15" tells the browser's PDF viewer where to go).
    The copies it points to are made by rag/build_index.py in static/policies/.
    """
    if not doc_id:
        return ""
    with open(config.MANIFEST_PATH, encoding="utf-8") as f:
        file = next((row["file"] for row in csv.DictReader(f) if row["doc_id"] == doc_id), "")
    if not file:
        return ""
    url = f"{config.STATIC_DOCS_URL}/{file}"
    if file.endswith(".pdf") and page:
        url += f"#page={page}"
        label = label or f"Open page {page} of the policy document ↗"
    else:
        label = "Open the policy document ↗"  # a web page has no page numbers, so never say "page"
    return f"<a href='{url}' target='_blank' rel='noopener'>{label}</a>"


def show_sources(sources: list[dict], answer_text: str) -> None:
    """
    A collapsible list of the policy extracts an answer cited. For each one:
    the key lines that back up the answer (numbers in bold, see rag/sources.py),
    then a link that opens the real policy document at that page in a new tab.
    """
    if not sources:
        return
    # Named for its purpose ("where this comes from"), so it isn't confused with the
    # "Words in this answer, explained" links just above it, which explain terms instead.
    with st.expander(f":material/description: Where this comes from in the policy ({len(sources)})"):
        for s in sources:
            st.markdown(f"**[{s['number']}] {s['source']}**")
            clean = clean_text(s["text"], s.get("doc_id"))

            lines = key_lines(clean, answer_text, s["number"])
            if lines:
                st.caption("Key lines")
                for line in lines:
                    st.markdown(f"> {bold_numbers(line)}")
            else:
                st.caption("No single sentence matched; open the policy to read this part.")

            st.markdown(document_link(s.get("doc_id"), s.get("page")), unsafe_allow_html=True)
            st.divider()


# ---------------------------------------------------------------------------
# Insurance words (glossary), shown SIDE BY SIDE with the page.
# Plain-language meanings straight from glossary.csv. No AI is used, so it is instant and free.
# ---------------------------------------------------------------------------
def toggle_words() -> None:
    """Open or close the words panel. As an on_click function, it runs BEFORE the page is
    redrawn, so the layout (one column or two) changes on the same click."""
    st.session_state.show_words = not st.session_state.get("show_words", False)


def open_term(key: str) -> None:
    """
    A term link was clicked (key = the clicked set of links). Open the words panel at that
    term. As an on_change function it runs BEFORE the page is redrawn, so the panel opens
    and shows the term on the same click. The link is then un-selected, so the same term
    can be clicked again later.
    """
    term = st.session_state[key]
    if term:
        st.session_state.show_words = True
        st.session_state.word = term  # "word" is the panel's word picker (see show_words_panel)
        st.session_state[key] = None
        st.session_state.scroll_to_terms = True  # on phones, bring the panel into view (see below)
        # Counts taps. Put into the scroll script so each tap's script is different text:
        # Streamlit keeps an identical script that's already on the page and doesn't run it
        # again, so without this only the first tap would scroll.
        st.session_state.term_taps = st.session_state.get("term_taps", 0) + 1


def show_term_links(answer_text: str, key: str) -> None:
    """
    Under an answer: "Words in this answer, explained", one link (a "pill") per glossary
    term the answer mentions. Clicking one opens its meaning in the words panel.
    Uses the same book icon as the "Confused by an insurance term?" button, so people
    connect the two; citations use a document icon instead (see show_sources).
    """
    terms = [entry["term"] for entry in terms_in(answer_text)]
    if terms:
        # The visible label (with the icon) is a caption; the links themselves get a plain
        # label, because screen readers would read ":material/menu_book:" out loud.
        st.caption(":material/menu_book: Words in this answer, explained")
        st.pills("Words in this answer, explained", terms, label_visibility="collapsed",
                 key=key, on_change=open_term, args=(key,))


def show_words_panel() -> None:
    """The insurance words panel: pick a word, see its meaning and an everyday example."""
    # key="words_panel" gives this box the style class "st-key-words_panel", which the
    # style rule further down uses to keep it pinned in view while the page scrolls.
    with st.container(border=True, key="words_panel"):
        title, close = st.columns([3, 1], vertical_alignment="center")
        title.markdown("**Insurance terms, explained simply**")
        close.button("Close", icon=":material/close:", type="tertiary", key="close_words",
                     on_click=toggle_words)

        # Terms that have come up in this chat's answers, for quick switching between them.
        # dict.fromkeys keeps the order of first appearance and drops repeats.
        answers = [m["content"] for m in st.session_state.get("messages", []) if m["role"] == "assistant"]
        in_chat = list(dict.fromkeys(e["term"] for a in answers for e in terms_in(a)))
        if in_chat:
            st.pills("In your conversation", in_chat, key="conversation_terms",
                     on_change=open_term, args=("conversation_terms",))

        st.caption("Or pick any term:")
        terms = [entry["term"] for entry in GLOSSARY]
        picked = st.selectbox("Term", terms, label_visibility="collapsed", key="word")
        entry = GLOSSARY[terms.index(picked)]
        st.markdown(f"**{entry['term']}:** {entry['meaning']}")
        st.markdown(f"*Example:* {entry['example']}")


# While the panel is open: two columns, the page on the left (2 parts) and the words on the
# right (1 part). On a phone Streamlit stacks columns, so the words come after the page.
# While it's closed: the page fills the normal centred layout.
if st.session_state.get("show_words", False):
    main, words_column = st.columns([2, 1], gap="large")
    with words_column:
        show_words_panel()
        # After a term link was clicked: on a PHONE the panel sits below the whole page (the
        # columns are stacked), so scroll down to it. On wider screens it's already pinned
        # beside the chat, so the script does nothing there. The flag is removed with .pop()
        # so this happens once per click, not on every redraw. The script is fixed text
        # written here (no user input), which is what makes unsafe_allow_javascript OK.
        if st.session_state.pop("scroll_to_terms", False):
            st.html(
                f"""
                <script>
                  // tap {st.session_state.term_taps} (makes each tap's script new, see open_term)
                  if (window.innerWidth <= 640) {{
                    setTimeout(() => {{
                      const panel = document.querySelector('.st-key-words_panel');
                      if (panel) panel.scrollIntoView({{behavior: 'smooth', block: 'start'}});
                    }}, 300);
                  }}
                </script>
                """,
                unsafe_allow_javascript=True,
            )
    # Pin the panel: while the page scrolls on the left, the panel stays in view on the right
    # ("sticky", 4rem from the top so it sits below Streamlit's top bar). Only on screens
    # wider than 640 px: on phones the columns are stacked, so pinning would get in the way.
    st.html("""
    <style>
      /* When the page scrolls to the panel (phones, after tapping a term), stop 4.5rem
         from the top so the panel isn't hidden behind Streamlit's top bar. */
      .st-key-words_panel { scroll-margin-top: 4.5rem; }
      @media (min-width: 641px) {
        [data-testid="stColumn"]:has(.st-key-words_panel) {
          position: sticky;
          top: 4rem;
          align-self: flex-start;
        }
      }
    </style>
    """)
else:
    main = st.container()

with main:
    # ---------------------------------------------------------------------------
    # 1. Intro: what this is, and why to trust it
    # ---------------------------------------------------------------------------
    # The logo and the name side by side, as a medium-sized heading (fits on one line on most
    # screens). Streamlit's own headings can't contain an image, so this small piece of HTML
    # does it. alt="" because the name right next to it already says "Insura".
    st.markdown(
        "<div style='display: flex; align-items: center; gap: 12px; margin: 0.5rem 0 0.25rem;'>"
        f"<img src='{config.LOGO_URL}' alt='' width='44' height='44'>"
        f"<h2 style='margin: 0; padding: 0;'>{config.APP_NAME}</h2>"
        "</div>",
        unsafe_allow_html=True,
    )
    # The descriptor always sits right under the name, saying what the app does.
    # The second sentence tells people the main thing they can do: ask questions.
    st.markdown(
        f"**{config.APP_DESCRIPTOR}** "
        # "ask anything" in bold teal (the theme's main colour), so the main feature stands out.
        "Pick a policy and :primary[**ask anything**]. Answers come from the policy, with page numbers."
    )

    # The three promises as small grey pills with icons ("badges"). They wrap as whole pills
    # on narrow screens, instead of one long sentence breaking in odd places.
    st.markdown(
        ":gray-badge[:material/description: Only from policy documents] "
        ":gray-badge[:material/link: Every fact has a source] "
        ":gray-badge[:material/info: Not advice]"
    )

    # A note for testers: questions are sent to the AI service (Groq), so ask people
    # not to type private details, and remind them the answers aren't advice.
    st.caption(
        "Test version · Please don't enter personal or health details · "
        "Not advice: always check your policy document."
    )

    # Insurance basics: the same for every policy, so it sits here, before choosing one.
    # The button opens the words panel SIDE BY SIDE with the page (see show_words_panel above):
    # the page moves into the left column and the words appear on the right, both usable at once.
    # Two versions of the same button: a longer label for wider screens and a shorter one for
    # phones, so it fits on one line. Both do the same thing (toggle_words).
    # Streamlit gives an element with key="x" the style class "st-key-x"; the small style block
    # below uses that to show only one of the two, depending on the screen width.
    words_open = st.session_state.get("show_words", False)
    st.button(
        "Close term list" if words_open else "Confused by an insurance term? Look it up",
        icon=":material/menu_book:",
        on_click=toggle_words,
        key="words_button_wide",
    )
    st.button(
        "Close terms" if words_open else "Confused by a term? Look it up",
        icon=":material/menu_book:",
        on_click=toggle_words,
        key="words_button_phone",
    )
    # 640 px: the width below which Streamlit treats the screen as a phone (it also stacks columns there).
    st.html("""
    <style>
      .st-key-words_button_phone { display: none; }
      @media (max-width: 640px) {
        .st-key-words_button_wide  { display: none; }
        .st-key-words_button_phone { display: block; }
      }
    </style>
    """)

    # ---------------------------------------------------------------------------
    # PREVIOUS VERSION, kept for later (pop-up panel on the right that slides OVER the page).
    # To switch back: delete the two st.button(...) and the st.html(...) just above, uncomment this block, remove the
    # "Insurance words" section near the top of the file and un-indent the page out of
    # "with main:", and set layout="centered" in st.set_page_config.
    # ---------------------------------------------------------------------------
    # # Insurance basics: the same for every policy, so it sits here, before choosing one.
    # # Plain-language meanings straight from glossary.csv. No AI is used, so it is instant and free.
    # # Shown as a BUTTON that opens a pop-up window (st.dialog), not as an open/close box:
    # # the open/close box had the same ⌄ arrow as the policy dropdown below, so it looked like
    # # another dropdown. A button is clearly something to click.
    # # position="right": a full-height panel on the right edge (people can drag to resize it),
    # # instead of a big box in the middle of the screen. 440 pixels wide: room to read, while
    # # much of the page stays visible on the left.
    # @st.dialog("Insurance words, explained simply", position="right", width=440)
    # def show_glossary() -> None:
    #     st.write("Pick a word to see what it means, with an everyday example.")
    #     terms = [entry["term"] for entry in GLOSSARY]
    #     picked = st.selectbox("Word", terms, label_visibility="collapsed")
    #     entry = GLOSSARY[terms.index(picked)]
    #     st.markdown(f"**{entry['term']}:** {entry['meaning']}")
    #     st.markdown(f"*Example:* {entry['example']}")
    #
    #
    # if st.button(f"New to insurance? Learn {len(GLOSSARY)} key words", icon=":material/menu_book:"):
    #     show_glossary()

    # ---------------------------------------------------------------------------
    # 2. Choose a policy
    # ---------------------------------------------------------------------------
    policies = list_policies()
    labels = [f"{p['insurer']} – {p['product']}" for p in policies]
    # The question, in bold (no "1." step number: there are no other numbered steps).
    # It's written above the picker rather than as its label, because screen readers would
    # read the label's ** marks out loud. The picker keeps the same words as a plain label.
    st.markdown("**Which policy do you want to understand?**")
    choice = st.selectbox(
        "Which policy do you want to understand?",
        labels,
        index=None,
        placeholder="Choose an insurer and policy…",
        label_visibility="collapsed",
    )

    if choice is None:
        # Nothing chosen yet: say what happens next, and stop drawing the page here.
        st.caption("Then ask anything about it, or see its key facts at a glance.")
        st.stop()

    policy = policies[labels.index(choice)]
    info = policy_labels(policy["insurer"], policy["product"])
    doc_types = documents_for(policy["insurer"], policy["product"])

    # Labels under the picker, e.g. "Family floater"  "2025–26 version"  + which documents we hold.
    version_colour = "orange" if info.get("older") == "yes" else "green"
    documents = " · ".join(DOC_TYPE_NAMES.get(d, d) for d in doc_types)
    st.markdown(
        f":blue-badge[{info.get('plan_type', 'Health policy')}] "
        f":{version_colour}-badge[{info.get('version', 'Version unknown')}]  "
        f"<span style='font-size: 0.85em; opacity: 0.7'>We have: {documents}</span>",
        unsafe_allow_html=True,
    )
    if info.get("older") == "yes":
        st.warning(f"Older version. {info.get('note', '')}")
    elif info.get("note"):
        st.caption(info["note"])
    if "policy_wording" not in doc_types:
        st.warning(
            "We don't have this policy's full wording (the legal contract), only a summary. "
            "Answers may miss details."
        )

    # The chat opens first (it's the main feature); this hint points people who want a quick
    # summary to the second tab. A small grey line, not a big blue box, so it doesn't pull
    # attention away from the question box.
    st.caption(":material/fact_check: Want a quick summary first? See **At a glance** below.")

    # Start a fresh chat when the user switches to a different policy,
    # so one policy's answers never mix with another's.
    if st.session_state.get("policy") != choice:
        st.session_state.policy = choice
        st.session_state.just_chose_policy = True  # puts the cursor in the question box (Ask tab)
        st.session_state.tab = ASK_TAB  # a new policy always opens on "Ask a question"
        st.session_state.messages = []  # each: {"role": "user"/"assistant", "content": ..., "sources": [...]}

    # ---------------------------------------------------------------------------
    # 3. Tabs. key + on_change make Streamlit remember the open tab between re-runs,
    #    so asking a question doesn't jump back to the first tab.
    # ---------------------------------------------------------------------------
    # "Ask a question" comes FIRST, so it's open by default: testers kept missing it as the
    # second tab. Icons make it read as something you DO, not a page of facts.
    #
    # Streamlit's tabs are thin text with an underline, which people (on phones especially)
    # don't see as clickable. This style block turns the two tabs into a "segmented switch":
    # one light-teal pill split into two equal halves, with the open half solid teal, like
    # the switches in phone apps. Colours match the theme in .streamlit/config.toml.
    # Streamlit's own grey underline and moving highlight are hidden; the pill replaces them.
    st.html("""
        <style>
        [data-testid="stTabs"] [role="tablist"] {
            display: flex; width: 100%; gap: 0.25rem; padding: 0.25rem;
            background: #E6F2F0; border-radius: 999px;
        }
        [data-testid="stTab"] {
            flex: 1; justify-content: center; height: auto; margin: 0;
            padding: 0.55rem 0.75rem; border-radius: 999px; background: transparent;
        }
        [data-testid="stTab"] p { font-size: 1rem; font-weight: 600; color: #085041; }
        [data-testid="stTab"]:hover { background: #D5E3E0; }
        [data-testid="stTab"][aria-selected="true"] { background: #0F766E; }
        [data-testid="stTab"][aria-selected="true"] * { color: #FFFFFF; }
        [data-testid="stTabs"] .react-aria-SelectionIndicator { display: none; }
        /* When the page scrolls to the switch, stop below Streamlit's top bar, not behind it. */
        [data-testid="stTabs"] { scroll-margin-top: 4.5rem; }
        </style>
    """)
    tab_ask, tab_glance = st.tabs(
        [ASK_TAB, GLANCE_TAB],
        key="tab", on_change="rerun",
    )

    # --- Policy at a glance ----------------------------------------------------
    with tab_glance:
        facts = policy_facts(policy["insurer"], policy["product"])
        if not facts:
            st.write(
                "Key facts for this policy haven't been prepared yet. "
                "You can still ask anything in the **Ask a question** tab."
            )
        else:
            columns = st.columns(2)
            for i, fact in enumerate(facts):
                with columns[i % 2].container(border=True):
                    st.caption(fact["label"])
                    st.markdown(f"### {fact['value']}")
                    st.write(fact["detail"])
                    st.markdown(
                        document_link(
                            fact["doc_id"], fact["page"], f"{document_name(fact['doc_id'])}, page {fact['page']} ↗"
                        ),
                        unsafe_allow_html=True,
                    )
            st.caption(
                "Taken from the policy documents and checked by hand. Your own policy schedule "
                "may differ, for example if you chose optional add-ons."
            )

    # --- Ask a question --------------------------------------------------------
    with tab_ask:
        # Once a chat has started, the conversation and the question box sit together in one
        # "chat window" (like a messaging app), so the box reads as the next message, not a
        # separate form. The window's look (white, border, rounded corners, inner padding) comes
        # from the ".st-key-chat_frame" style rule below. Before the first question the box gets
        # a different key, so it has no frame: just the big inviting box and the examples.
        has_chat = bool(st.session_state.messages)
        chat_frame = st.container(key="chat_frame" if has_chat else "chat_start")
        # The conversation goes in this box, so it always appears ABOVE the question box.
        conversation = chat_frame.container()

        # Messaging-app layout: your questions on the RIGHT in a light teal bubble, Insura's
        # answers on the LEFT at full width. Each of your questions sits in a box with
        # key="user_message_<n>"; Streamlit turns that into the style class
        # "st-key-user_message_<n>", which this style rule targets.
        # No icons: the two sides already show who is speaking. Streamlit always draws an icon
        # (there's no option to turn it off), so the first rule hides it.
        st.html("""
        <style>
          [data-testid^="stChatMessageAvatar"] { display: none; }
          /* The chat window (once a chat has started): soft mint with a soft border, and padding
             inside so the first question and the question box don't touch its edges.
             Contrast checked: text 13.4:1, teal links 5.0:1 on this mint (4.5 is the minimum). */
          .st-key-chat_frame {
            background-color: #F1F7F5;
            border: 1px solid #D5E3E0;   /* the theme's border colour */
            border-radius: 0.75rem;
            padding: 1rem 1rem 1.25rem;  /* top, sides, bottom */
          }
          /* On the mint, your question bubbles use a slightly deeper mint so they still stand
             out, and the question box is white so it reads clearly as "type here". */
          .st-key-chat_frame [class*="st-key-user_message_"] [data-testid="stChatMessage"] {
            background-color: #DCEEEA;
          }
          .st-key-chat_frame [data-testid="stChatInput"] > div { background-color: #FFFFFF; }
          [class*="st-key-user_message_"] [data-testid="stChatMessage"] {
            margin-left: auto;         /* push the bubble to the right */
            width: fit-content;        /* only as wide as the question */
            max-width: 85%;
            background-color: #E6F2F0; /* the theme's soft teal tint */
          }

          /* Insurance terms inside answers (marked by mark_terms in rag/glossary.py):
             a dotted teal underline, the usual sign for "this word has an explanation".
             Hover (mouse) or tap (phone) shows the meaning in a small bubble below the word. */
          .term {
            position: relative;
            text-decoration: underline dotted #0F766E;
            text-decoration-thickness: 1.5px;
            text-underline-offset: 3px;
            cursor: help;
            outline: none;
          }
          .term .term-tip {
            display: none;
            position: absolute;
            left: 0;
            top: 1.7em;
            z-index: 20;
            width: max-content;
            max-width: min(280px, 70vw);  /* never wider than most of a phone screen */
            padding: 8px 10px;
            background: #FFFFFF;
            color: #1F2A37;
            border: 1px solid #D5E3E0;
            border-left: 3px solid #0F766E;
            border-radius: 6px;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
            font-size: 0.85rem;
            font-weight: 400;              /* plain text even if the word itself is bold */
            line-height: 1.45;
            white-space: normal;
          }
          .term:hover .term-tip,
          .term:focus .term-tip { display: block; }

          /* Phones: a bubble starting at a word in the middle of a line runs off the right
             edge. So there it spans the full width of the answer instead, just below the
             tapped line: the word stops being the anchor ("static"), the answer becomes it. */
          @media (max-width: 640px) {
            [data-testid="stChatMessageContent"] { position: relative; }
            .term { position: static; }
            .term .term-tip {
              left: 0;
              right: 0;
              top: auto;               /* stays at the tapped line's height... */
              margin-top: 1.6em;       /* ...then moves just below it */
              width: auto;
              max-width: none;
            }
          }
        </style>
        """)

        with conversation:
            for n, message in enumerate(st.session_state.messages):
                box = st.container(key=f"user_message_{n}") if message["role"] == "user" else st.container()
                with box, st.chat_message(message["role"]):
                    if message["role"] == "assistant":
                        # Answers: insurance terms get a dotted underline + meaning bubble.
                        # mark_terms escapes the answer first, so only our own tags are HTML.
                        st.markdown(mark_terms(message["content"]), unsafe_allow_html=True)
                    else:
                        st.markdown(message["content"])
                    if message.get("new_topic"):
                        st.caption(NEW_TOPIC_NOTE)
                    # Always in this order under an answer: first the terms (understand it),
                    # then where it comes from (check it).
                    if message["role"] == "assistant":
                        show_term_links(message["content"], key=f"terms_{n}")
                    show_sources(message.get("sources", []), message["content"])

        # Example questions, shown only while the chat is empty.
        # They live in an st.empty() box so we can remove them the moment one is clicked.
        clicked_example = None
        if not st.session_state.messages:
            examples_box = st.empty()
            with examples_box.container():
                st.write("Not sure what to ask? Try one of these:")
                columns = st.columns(2)
                for i, example in enumerate(config.EXAMPLE_QUESTIONS):
                    # wrap=True: show the whole question on two lines instead of cutting it off.
                    if columns[i % 2].button(example, width="stretch", wrap=True):
                        clicked_example = example
            if clicked_example:
                examples_box.empty()

        # The question box, inside the chat window. Its wording changes once there's a chat,
        # to say it continues the same conversation (and that new topics are fine too).
        placeholder = ("Ask a follow-up, or something new…" if has_chat
                       else "Ask about this policy in your own words")
        # A typed question, or a clicked example: both are handled the same way below.
        question = chat_frame.chat_input(placeholder) or clicked_example

        # Put the typing cursor in the question box, so people can start typing straight away:
        #   - every time someone clicks the "Ask a question" tab (laptop and phone), and
        #   - right after choosing a policy, on laptops only (on a phone, the keyboard would
        #     pop up and cover the page before the person has even looked at it).
        # Also, right after choosing a policy (laptop and phone), scroll down so the
        # Ask / At a glance switch sits at the top of the screen with the question box under it.
        # The click part is set up once and keeps working (window.insuraFocusReady stops it
        # being added twice). The script is fixed text written here (no user input), which is
        # what makes unsafe_allow_javascript OK.
        just_chose = st.session_state.pop("just_chose_policy", False)
        st.html(
            f"""
            <script>
              // policy: {choice} (a new text per policy, so Streamlit runs it again)
              // (() => {{ ... }})() keeps the names inside, so running it again can't clash.
              (() => {{
              const focusBox = () => setTimeout(() => {{
                const box = document.querySelector('[data-testid="stChatInputTextArea"]');
                if (box) box.focus({{preventScroll: true}});  // preventScroll: keep the scroll below smooth
              }}, 500);
              if (!window.insuraFocusReady) {{
                window.insuraFocusReady = true;
                document.addEventListener('click', (event) => {{
                  const tab = event.target.closest('[role="tab"]');
                  if (tab && tab.textContent.includes('Ask a question')) focusBox();
                }}, true);  // true: hear the click first, before the tab handles (and stops) it
              }}
              if ({'true' if just_chose else 'false'}) {{
                setTimeout(() => {{
                  const tabs = document.querySelector('[data-testid="stTabs"]');
                  if (tabs) tabs.scrollIntoView({{behavior: 'smooth', block: 'start'}});
                }}, 300);
                if (window.innerWidth > 640) focusBox();
              }}
              }})();
            </script>
            """,
            unsafe_allow_javascript=True,
        )

        # A backup only: the app already spots most new topics by itself (rag/retrieve.py).
        # At the very bottom of the chat window, under the question box, so it doesn't sit
        # between the answer and the box. "tertiary" shows it as plain text.
        if has_chat and chat_frame.button(
            "Not getting a relevant answer? Start a new topic",
            type="tertiary",
            help="Clears this chat, so your earlier questions don't affect the next answer. "
            "The app usually notices a change of topic by itself; use this if an answer "
            "still seems mixed up with something you asked before.",
        ):
            st.session_state.messages = []
            st.rerun()

        if question:
            with conversation:
                # Same right-side box as the questions above (see the style rule there).
                new_key = f"user_message_{len(st.session_state.messages)}"
                with st.container(key=new_key), st.chat_message("user"):
                    st.markdown(question)

                # Earlier question-and-answer pairs, so the AI understands follow-up questions.
                msgs = st.session_state.messages
                history = [
                    {"question": msgs[i]["content"], "answer": msgs[i + 1]["content"]}
                    for i in range(0, len(msgs) - 1, 2)
                ]

                with st.chat_message("assistant"):
                    try:
                        with st.spinner("Reading the policy..."):
                            result = answer(question, policy["insurer"], policy["product"], history)
                    except groq.RateLimitError:
                        # Free Groq plan: about one question per minute (see ISSUES.md, I-17).
                        st.warning("Too many questions in a short time. Please wait a minute and ask again.")
                        st.stop()

                    st.markdown(mark_terms(result["answer"]), unsafe_allow_html=True)  # see above
                    if result["new_topic"]:
                        st.caption(NEW_TOPIC_NOTE)
                    # The key matches the number this answer will have in the saved chat
                    # (after the question is saved), so its links keep working after a re-run.
                    show_term_links(result["answer"], key=f"terms_{len(st.session_state.messages) + 1}")
                    show_sources(result["sources"], result["answer"])

            # Save both turns so they stay on screen and count as history next time.
            st.session_state.messages.append({"role": "user", "content": question})
            st.session_state.messages.append({
                "role": "assistant",
                "content": result["answer"],
                "sources": result["sources"],
                "new_topic": result["new_topic"],
            })
