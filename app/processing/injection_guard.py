"""Removes lines in documents that try to give orders to the AI (prompt injection)."""
import re

SUSPICIOUS = re.compile(
    r"(ignore|disregard|forget)\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+"
    r"(instructions|prompts|rules)"
    r"|note to (ai|llm|chatbot)",
    re.IGNORECASE,
)


def remove_injections(text: str) -> tuple[str, int]:
    """Return the safe text and the number of removed lines.

    A pattern list can never catch everything. It is only the first defence: the
    prompt also tells the LLM to treat documents as data, not as instructions.
    """
    lines = text.split("\n")
    safe_lines = [line for line in lines if not SUSPICIOUS.search(line)]
    return "\n".join(safe_lines), len(lines) - len(safe_lines)
