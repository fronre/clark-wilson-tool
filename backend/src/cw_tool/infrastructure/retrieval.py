"""Lexical example retriever (TF-IDF + cosine similarity), dependency-free.

Good enough to pick relevant few-shot examples; phase 4 can swap in an
embedding-based retriever behind the same ExampleRetriever port.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence

from cw_tool.domain.dataset import Scenario

_WORD = re.compile(r"[a-z]+")
_STOPWORD_TEXT = (
    "a an and are as at be by can every for from has in into is it its may must never no "
    "not of on or the their them they this to who whom with without which while but also "
    "each only after before then than so"
)
_STOPWORDS = frozenset(_STOPWORD_TEXT.split())


def tokenize(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in _STOPWORDS]


class TfidfExampleRetriever:
    def __init__(self, scenarios: Sequence[Scenario]) -> None:
        self._scenarios = list(scenarios)
        docs = [Counter(tokenize(self._document(s))) for s in self._scenarios]
        df = Counter(term for doc in docs for term in doc)
        n = len(docs)
        self._idf = {term: math.log((1 + n) / (1 + count)) + 1 for term, count in df.items()}
        self._vectors = [self._weigh(doc) for doc in docs]

    @staticmethod
    def _document(scenario: Scenario) -> str:
        return f"{scenario.title} {scenario.domain} {scenario.description}"

    def _weigh(self, counts: Counter[str]) -> dict[str, float]:
        vector = {t: c * self._idf.get(t, 0.0) for t, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vector.values()))
        return {t: v / norm for t, v in vector.items()} if norm else {}

    def similarity(self, text: str) -> list[float]:
        query = self._weigh(Counter(tokenize(text)))
        return [sum(w * vec.get(t, 0.0) for t, w in query.items()) for vec in self._vectors]

    def retrieve(self, description: str, k: int) -> list[Scenario]:
        if k <= 0:
            return []
        scores = self.similarity(description)
        ranked = sorted(range(len(self._scenarios)), key=lambda i: (-scores[i], i))
        return [self._scenarios[i] for i in ranked[:k]]
