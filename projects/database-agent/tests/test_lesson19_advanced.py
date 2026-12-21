"""Mock model calls; exercise the real memory store and orchestration."""
import json

import pytest

from app import lesson19_advanced as lesson
from app.lesson19 import ResolvedQuery, SessionHistory
from app.lesson19_memory_store import SemanticMemoryStore


class FakeEmbeddings:
    model = "fake"

    def embed_documents(self, texts):
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text):
        return [1.0, 0.0]


class FakeModel:
    def __init__(self, output):
        self.output = output
        self.calls = []

    def invoke(self, messages):
        self.calls.append(messages)
        return self.output


def candidate():
    return {"memories": [{"key": "preference.metric", "content": "营收",
                          "evidence": "我关注营收"}]}


def test_extraction_validates_evidence_and_normalizes_metric(monkeypatch):
    model = FakeModel(candidate())
    monkeypatch.setattr(lesson, "build_extract_model", lambda: model)
    result = lesson.extract_memory_candidates("我关注营收")
    assert result[0].content == "销售额"
    assert model.calls[0][-1].content == "我关注营收"


@pytest.mark.parametrize("payload", [
    {"memories": [{"key": "private.password", "content": "营收", "evidence": "我关注营收"}]},
    {"memories": [{"key": "preference.metric", "content": "订单数", "evidence": "我关注营收"}]},
    {"memories": [{"key": "preference.metric", "content": "营收", "evidence": "我爱营收"}]},
    {"memories": [{"key": "preference.metric", "content": 1, "evidence": "我关注营收"}]},
])
def test_reject_bad_extraction(monkeypatch, payload):
    monkeypatch.setattr(lesson, "build_extract_model", lambda: FakeModel(payload))
    with pytest.raises(ValueError):
        lesson.extract_memory_candidates("我关注营收")


def test_empty_extraction_does_not_write(monkeypatch, tmp_path):
    monkeypatch.setattr(lesson, "build_extract_model", lambda: FakeModel({"memories": []}))
    store = SemanticMemoryStore(tmp_path / "memory.db")
    assert lesson.learn_from_text("订单数是什么？", user_id="alice", store=store,
                                  embeddings=FakeEmbeddings()) == []
    assert store.list("alice") == []


def test_exact_and_semantic_memory_injected_once(monkeypatch, tmp_path):
    store = SemanticMemoryStore(tmp_path / "memory.db")
    embeddings = FakeEmbeddings()
    store.put("alice", "preference.metric", "销售额", embeddings)
    store.put("bob", "preference.metric", "订单数", embeddings)
    resolver = FakeModel(ResolvedQuery(query="销售额的计算口径是什么？"))
    monkeypatch.setattr(lesson, "build_resolve_model", lambda: resolver)
    monkeypatch.setattr(lesson, "build_extract_model", lambda: pytest.fail("默认不提取"))
    calls = []

    def graph(query, **kwargs):
        calls.append(query)
        return {"answer": "销售额定义", "status": "completed"}

    monkeypatch.setattr(lesson, "run_hybrid", graph)
    history = SessionHistory()
    result = lesson.run_advanced_memory_turn(
        "我关注的指标怎么算？", user_id="alice", session_id="new", history_store=history,
        memory_store=store, embeddings=embeddings,
    )
    payload = json.loads(resolver.calls[0][-1].content)
    assert payload["long_term_memories"] == [{"key": "preference.metric", "content": "销售额"}]
    assert calls == ["销售额的计算口径是什么？"]
    assert result.answer == "销售额定义"
    assert history.get("alice", "new")[0].question == "我关注的指标怎么算？"


def test_auto_extract_only_after_valid_answer(monkeypatch, tmp_path):
    store = SemanticMemoryStore(tmp_path / "memory.db")
    history = SessionHistory()
    extract = FakeModel(candidate())
    monkeypatch.setattr(lesson, "build_extract_model", lambda: extract)
    monkeypatch.setattr(lesson, "run_hybrid", lambda *a, **k: {"answer": "已了解"})
    result = lesson.run_advanced_memory_turn(
        "我关注营收", user_id="alice", session_id="a", history_store=history,
        memory_store=store, embeddings=FakeEmbeddings(), auto_remember=True,
    )
    assert result.learned[0].status == "created"
    assert extract.calls[0][-1].content == "我关注营收"
    assert store.get("alice", "preference.metric").content == "销售额"


def test_graph_failure_does_not_extract_or_append(monkeypatch, tmp_path):
    store = SemanticMemoryStore(tmp_path / "memory.db")
    history = SessionHistory()
    monkeypatch.setattr(lesson, "build_extract_model", lambda: pytest.fail("不得提取"))

    def fail(*a, **k):
        raise RuntimeError("failed")

    monkeypatch.setattr(lesson, "run_hybrid", fail)
    with pytest.raises(RuntimeError):
        lesson.run_advanced_memory_turn(
            "我关注营收", user_id="alice", session_id="a", history_store=history,
            memory_store=store, embeddings=FakeEmbeddings(), auto_remember=True,
        )
    assert store.list("alice") == []
    assert history.get("alice", "a") == ()


def test_extraction_failure_preserves_answer(monkeypatch, tmp_path):
    store = SemanticMemoryStore(tmp_path / "memory.db")
    history = SessionHistory()
    monkeypatch.setattr(lesson, "run_hybrid", lambda *a, **k: {"answer": "回答"})
    monkeypatch.setattr(lesson, "build_extract_model", lambda: FakeModel({"memories": [1]}))
    result = lesson.run_advanced_memory_turn(
        "我关注营收", user_id="alice", session_id="a", history_store=history,
        memory_store=store, embeddings=FakeEmbeddings(), auto_remember=True,
    )
    assert result.answer == "回答"
    assert result.learning_warning
    assert len(history.get("alice", "a")) == 1
    assert store.list("alice") == []
