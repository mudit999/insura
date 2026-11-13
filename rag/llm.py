"""
rag/llm.py
----------
WHAT THIS FILE DOES:
    The only file in the project that talks to the AI model (Groq).
    Every other file that needs an answer from the AI calls ask_llm() from here.
    So if we ever switch model or provider, this is the only file that changes
    (plus the settings in config.py).

TRY IT:
    From the project folder, run:
        .venv/bin/python -m rag.llm
    It sends one test question to Groq and prints the reply.
"""

from groq import Groq

import config

# Stop early with a clear message if the key is missing.
if not config.GROQ_API_KEY:
    raise SystemExit("GROQ_API_KEY is missing. Copy .env.example to .env and put your key in it.")

# One connection to Groq, reused for every question.
client = Groq(api_key=config.GROQ_API_KEY)


def ask_llm(messages: list[dict], model: str = config.LLM_MODEL,
            reasoning_effort: str = config.LLM_REASONING_EFFORT) -> str:
    """
    Send a conversation to the model and return its reply as text.

    `messages` is a list of turns, for example:
        [
            {"role": "system", "content": "You explain insurance simply."},
            {"role": "user",   "content": "What is a co-pay?"},
        ]
    "system" sets the AI's instructions; "user" is what the person asked.

    `model` and `reasoning_effort` default to the main settings in config.py;
    pass different ones for smaller jobs (e.g. rewriting a search question).
    """
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=config.LLM_TEMPERATURE,
        reasoning_effort=reasoning_effort,
        max_completion_tokens=config.LLM_MAX_OUTPUT_TOKENS,
    )
    # The API can return several alternative replies; we only ask for one.
    return response.choices[0].message.content


# This part only runs when you run this file directly (not when another file imports it).
if __name__ == "__main__":
    test_question = [
        {"role": "user", "content": "In two simple sentences, what is a waiting period in health insurance?"}
    ]
    print(ask_llm(test_question))
