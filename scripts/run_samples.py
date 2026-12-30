"""Asks the sample questions and saves the answers. The API must be running.

Usage: python scripts/run_samples.py docs/sample_outputs.md
"""
import sys
import time

import httpx

API = "http://127.0.0.1:8000"
SECONDS_BETWEEN_QUESTIONS = 7   # free LLM plans allow only a few requests a minute
ATTEMPTS = 5
QUESTIONS = [
    "What is our refund policy?",
    "What are our company policies on compliance?",
    "How many earned leaves does an intern get?",
    "What is the hotel limit for grade G7 in a Tier 2 city?",
    "What should I do if I lose my laptop?",
    "What does SOP-SEC-014 cover?",
    "What is the annual learning budget?",
    "What are the payment terms with Kaveri Logistics?",
    "When are supplier deliveries?",
    "What is the CEO's salary?",
    "What is our stock option policy?",
]


def ask(question: str) -> dict:
    for attempt in range(1, ATTEMPTS + 1):
        response = httpx.post(f"{API}/ask", json={"query": question}, timeout=600)
        if response.status_code == 200:
            return response.json()
        error = response.json()["detail"]
        print(f"'{question}' failed (try {attempt} of {ATTEMPTS}): {error}")
        if attempt < ATTEMPTS:
            time.sleep(30)
    sys.exit("Stopped. Please run this again later.")


def main(output_file: str) -> None:
    lines = ["# Sample questions and outputs", ""]
    for question in QUESTIONS:
        result = ask(question)
        sources = ", ".join(result["sources"]) or "none"
        lines += [f"## {question}", "", result["answer"], "",
                  f"*Sources: {sources} | Mode: {result['mode']}*", ""]
        print(f"{question}\n  -> {' '.join(result['answer'].split())[:150]}")
        if result["mode"] == "llm" and not result["cached"]:
            time.sleep(SECONDS_BETWEEN_QUESTIONS)
    with open(output_file, "w", encoding="utf-8") as file:
        file.write("\n".join(lines))
    print(f"\nSaved to {output_file}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python scripts/run_samples.py <output file>")
    main(sys.argv[1])
