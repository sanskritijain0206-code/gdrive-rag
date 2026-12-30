"""The question flow: cache -> search -> LLM -> answer with sources."""
import re
from dataclasses import astuple, dataclass, replace

from app.llm.llm_client import LLMClient
from app.llm.prompts import NOT_FOUND, SYSTEM_PROMPT, build_prompt
from app.models import RetrievedChunk, SearchFilters
from app.search.retriever import Retriever
from app.services.answer_cache import AnswerCache

NOT_FOUND_MESSAGE = "I couldn't find this in the documents."
CITATION = re.compile(r"[\[【]([\d,\s]+)[\]】]")   # matches [1] and [1, 2]
CITATION_GROUP = re.compile(rf"\s*{CITATION.pattern}(?:[\s,]*{CITATION.pattern})*")   # [1], [2]


@dataclass
class Answer:
    answer: str
    sources: list[str]
    mode: str              # "llm", "not_found" or "passages_only" (no LLM key set)
    chunks: list[RetrievedChunk]
    cached: bool = False


class AskService:
    def __init__(self, retriever: Retriever, llm: LLMClient, cache: AnswerCache):
        self.retriever = retriever
        self.llm = llm
        self.cache = cache

    def ask(self, question: str, filters: SearchFilters, top_k: int) -> Answer:
        # The key has the index version, so old answers are ignored after a sync.
        # It also has the filters, so admin answers never reach normal users.
        key = (" ".join(question.lower().split()), astuple(filters), top_k,
               self.retriever.index.version)
        saved = self.cache.get(key)
        if saved:
            return replace(saved, cached=True)

        answer = self._create_answer(question, filters, top_k)
        self.cache.put(key, answer)
        return answer

    def _create_answer(self, question: str, filters: SearchFilters, top_k: int) -> Answer:
        chunks = self.retriever.search(question, filters, top_k)
        if not chunks:
            return Answer(NOT_FOUND_MESSAGE, [], "not_found", [])

        if not self.llm.is_configured:
            text = "No LLM key is set. Closest passage:\n" + chunks[0].text
            return Answer(text, [chunks[0].file_name], "passages_only", chunks)

        reply = self.llm.ask(SYSTEM_PROMPT, build_prompt(question, chunks))
        if NOT_FOUND in reply:
            return Answer(NOT_FOUND_MESSAGE, [], "not_found", chunks)
        return Answer(CITATION_GROUP.sub("", reply).strip(), find_sources(reply, chunks), "llm", chunks)


def find_sources(reply: str, chunks: list[RetrievedChunk]) -> list[str]:
    """Turn citations such as [2] into file names.

    The LLM only gives numbers and we look up the names, so it cannot invent a file.
    """
    numbers = [int(n) for group in CITATION.findall(reply) for n in re.findall(r"\d+", group)]
    cited = [chunks[n - 1] for n in numbers if 1 <= n <= len(chunks)]
    # If the LLM forgot to cite, list every file that it was given.
    return list(dict.fromkeys(chunk.file_name for chunk in cited or chunks))
