import pytest

from cw_tool.domain.dataset import Scenario
from cw_tool.infrastructure.retrieval import TfidfExampleRetriever, tokenize
from tests.builders import rich_bank_model

pytestmark = pytest.mark.unit


def scenario(sid: str, domain: str, description: str) -> Scenario:
    return Scenario(sid, domain, sid.title(), description, rich_bank_model())


CORPUS = [
    scenario("bank", "finance", "Tellers post deposits into customer account balances."),
    scenario("hospital", "healthcare", "Physicians record diagnoses in patient records."),
    scenario("meter", "iot_energy", "Smart meter telemetry feeds consumption records."),
]


class TestTokenize:
    def test_lowercases_and_drops_stopwords_and_short_words(self) -> None:
        assert tokenize("The Teller IS at a Bank, OK?") == ["teller", "bank"]

    def test_ignores_digits_and_punctuation(self) -> None:
        assert tokenize("IoT-2025: sensor_data!") == ["iot", "sensor", "data"]


class TestTfidfRetriever:
    retriever = TfidfExampleRetriever(CORPUS)

    def test_most_similar_first(self) -> None:
        [first] = self.retriever.retrieve("A clinic where physicians update patient records", 1)
        assert first.id == "hospital"

    def test_iot_query_finds_iot_scenario(self) -> None:
        assert self.retriever.retrieve("sensor telemetry from smart meters", 1)[0].id == "meter"

    def test_returns_k_results(self) -> None:
        assert len(self.retriever.retrieve("deposits", 2)) == 2

    def test_k_larger_than_corpus(self) -> None:
        assert len(self.retriever.retrieve("deposits", 10)) == 3

    @pytest.mark.parametrize("k", [0, -1])
    def test_non_positive_k_returns_nothing(self, k: int) -> None:
        assert self.retriever.retrieve("deposits", k) == []

    def test_unrelated_query_keeps_stable_order(self) -> None:
        ids = [s.id for s in self.retriever.retrieve("zebra", 3)]
        assert ids == ["bank", "hospital", "meter"]

    def test_similarity_is_cosine_between_zero_and_one(self) -> None:
        # the indexed document is "title domain description"
        scores = self.retriever.similarity(
            "Bank finance Tellers post deposits into customer account balances."
        )
        assert scores[0] == pytest.approx(1.0)
        assert all(0.0 <= s <= 1.0 + 1e-9 for s in scores)

    def test_empty_corpus(self) -> None:
        assert TfidfExampleRetriever([]).retrieve("anything", 3) == []
