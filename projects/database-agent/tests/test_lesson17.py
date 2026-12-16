"""通过真实 LangGraph 图运行离线测试；仅替换外部 RAG 服务。"""

import pytest

from app import lesson17
from app.lesson15 import RAGQualityError, RAGResponse, SourceCitation


def install_fake_rag(monkeypatch, outcomes):
    calls = []

    def fake_rag(query, **kwargs):
        insufficient = outcomes[len(calls)]
        calls.append((query, kwargs))
        return RAGResponse(
            query=query,
            answer="证据不足。" if insufficient else "客单价的分母是订单数。[1]",
            insufficient_evidence=insufficient,
            evidence_note="证据不足" if insufficient else "资料直接支持回答",
            citations=[] if insufficient else [
                SourceCitation(
                    citation_id=1,
                    source="business_metrics.md",
                    document_id="doc-1",
                    chunk_id="doc-1:0000",
                    chunk_index=0,
                    content="客单价等于订单总金额除以订单数。",
                )
            ],
            candidate_count=kwargs["candidate_k"],
            result_count=min(kwargs["candidate_k"], kwargs["top_n"]),
            embedding_model="test-embedding",
        )

    monkeypatch.setattr(lesson17, "run_rag", fake_rag)
    return calls


def test_sufficient_first_attempt_stops(monkeypatch):
    calls = install_fake_rag(monkeypatch, [False])
    result = lesson17.run_adaptive_rag("  客单价怎么算？  ")
    assert result["attempts"] == 1
    assert result["status"] == "completed"
    assert result["citation_count"] == 1
    assert calls == [("客单价怎么算？", {"candidate_k": 8, "top_n": 3, "rerank": True})]


def test_insufficient_followed_by_success_expands_retrieval(monkeypatch):
    calls = install_fake_rag(monkeypatch, [True, False])
    result = lesson17.run_adaptive_rag("客单价怎么算？", candidate_k=2, top_n=1, rerank=False)
    assert result["attempts"] == 2
    assert result["status"] == "completed"
    assert result["insufficient_evidence"] is False
    assert result["response"].answer.endswith("[1]")
    assert calls == [
        ("客单价怎么算？", {"candidate_k": 2, "top_n": 1, "rerank": False}),
        ("客单价怎么算？", {"candidate_k": 4, "top_n": 2, "rerank": False}),
    ]


@pytest.mark.parametrize("max_attempts", [1, 3, 5])
def test_insufficient_stops_at_limit(monkeypatch, max_attempts):
    calls = install_fake_rag(monkeypatch, [True] * max_attempts)
    result = lesson17.run_adaptive_rag("未知问题", max_attempts=max_attempts)
    assert len(calls) == max_attempts
    assert result["attempts"] == max_attempts
    assert result["status"] == "insufficient_evidence"
    assert result["insufficient_evidence"] is True
    assert result["citation_count"] == 0
    assert [kwargs["candidate_k"] for _, kwargs in calls] == [
        8 * 2**i for i in range(max_attempts)
    ]


@pytest.mark.parametrize("max_attempts", [0, 6, True, 1.5])
def test_invalid_attempt_limit_fails_before_rag(monkeypatch, max_attempts):
    calls = install_fake_rag(monkeypatch, [])
    with pytest.raises(ValueError, match="max_attempts"):
        lesson17.run_adaptive_rag("问题", max_attempts=max_attempts)
    assert calls == []


def test_invalid_query_fails_before_rag(monkeypatch):
    calls = install_fake_rag(monkeypatch, [])
    with pytest.raises(ValueError, match="问题不能为空"):
        lesson17.run_adaptive_rag(" ")
    assert calls == []


def test_quality_error_is_not_evidence_insufficiency(monkeypatch):
    calls = []

    def broken_rag(*args, **kwargs):
        calls.append(1)
        raise RAGQualityError("引用校验失败")

    monkeypatch.setattr(lesson17, "run_rag", broken_rag)
    with pytest.raises(RAGQualityError, match="引用校验失败"):
        lesson17.run_adaptive_rag("问题")
    assert calls == [1]


def test_attempt_count_resets_between_invocations(monkeypatch):
    calls = install_fake_rag(monkeypatch, [True, False, False])
    first = lesson17.run_adaptive_rag("问题一")
    second = lesson17.run_adaptive_rag("问题二")
    assert first["attempts"] == 2
    assert second["attempts"] == 1
    assert calls[-1][1]["candidate_k"] == 8
