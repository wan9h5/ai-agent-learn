import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage, SystemMessage

from app import lesson15, lesson15_api
from app.lesson06 import RetryPolicy
from app.lesson14 import ChunkMetadata, SearchHit, SearchResult
from app.lesson15 import (
    RAGAnswerDraft,
    RAGQualityError,
    build_evidence_context,
    run_rag,
    validate_answer_draft,
)


def make_hit(
    content="客单价等于订单总金额除以订单数。",
    source="business_metrics.md",
    chunk_id="doc-1:0000",
):
    return SearchHit(
        id=chunk_id,
        content=content,
        metadata=ChunkMetadata(
            source=source,
            document_id="doc-1",
            chunk_index=0,
            chunk_id=chunk_id,
        ),
        vector_rank=1,
        vector_score=0.91,
        rerank_score=0.95,
    )


def make_retrieval(hits=None):
    selected_hits = [make_hit()] if hits is None else hits
    return SearchResult(
        query="客单价怎么算？",
        embedding_model="BAAI/bge-m3",
        rerank_model="BAAI/bge-reranker-v2-m3",
        candidates=selected_hits,
        results=selected_hits,
    )


class FakeSearch:
    def __init__(self, result=None):
        self.result = result or make_retrieval()
        self.calls = []

    def __call__(self, query, **kwargs):
        self.calls.append((query, kwargs))
        return self.result


class FakeAnswerModel:
    def __init__(self, result):
        self.result = result
        self.messages = None
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        self.messages = messages
        return self.result


def test_build_evidence_context_assigns_local_citation_ids_and_keeps_sources():
    hits = [
        make_hit(source="business_metrics.md", chunk_id="doc-1:0000"),
        make_hit(
            content="订单金额以分为单位存储。",
            source="data_dictionary.md",
            chunk_id="doc-2:0000",
        ),
    ]

    context, mapping = build_evidence_context(hits)

    assert set(mapping) == {1, 2}
    assert mapping[1].metadata.source == "business_metrics.md"
    assert mapping[2].metadata.source == "data_dictionary.md"
    assert '"citation_id": 1' in context
    assert '"citation_id": 2' in context


def test_run_rag_injects_question_and_evidence_then_returns_backend_sources():
    search = FakeSearch()
    model = FakeAnswerModel(
        RAGAnswerDraft(
            answer="客单价的分母是订单数，而不是客户数。[1]",
            citation_ids=[1],
            insufficient_evidence=False,
            evidence_note="资料直接给出了客单价的计算公式。",
        )
    )

    result = run_rag(
        " 客单价的分母是客户数吗？ ",
        search_fn=search,
        answer_model=model,
        retry_policy=RetryPolicy(max_attempts=1),
    )

    assert search.calls == [(
        "客单价的分母是客户数吗？",
        {"candidate_k": 8, "top_n": 3, "rerank": True},
    )]
    assert isinstance(model.messages[0], SystemMessage)
    assert isinstance(model.messages[1], HumanMessage)
    assert "客单价的分母是客户数吗？" in model.messages[1].content
    assert "客单价等于订单总金额除以订单数。" in model.messages[1].content
    assert result.answer.endswith("[1]")
    assert result.insufficient_evidence is False
    assert result.citations[0].source == "business_metrics.md"
    assert result.citations[0].chunk_id == "doc-1:0000"


def test_empty_retrieval_returns_insufficient_evidence_without_calling_llm():
    search = FakeSearch(
        SearchResult(
            query="如何识别退款订单？",
            embedding_model="BAAI/bge-m3",
            candidates=[],
            results=[],
        )
    )
    model = FakeAnswerModel(None)

    result = run_rag(
        "如何识别退款订单？",
        search_fn=search,
        answer_model=model,
    )

    assert result.insufficient_evidence is True
    assert result.citations == []
    assert model.calls == 0
    assert "没有检索到" in result.answer


def test_model_can_report_insufficient_evidence_even_when_related_chunks_exist():
    search = FakeSearch()
    model = FakeAnswerModel(
        RAGAnswerDraft(
            answer="现有资料只介绍了订单字段，没有说明退款状态或退款判断规则。",
            citation_ids=[],
            insufficient_evidence=True,
            evidence_note="检索内容与订单有关，但没有提供退款判断依据。",
        )
    )

    result = run_rag(
        "如何识别退款订单？",
        search_fn=search,
        answer_model=model,
        retry_policy=RetryPolicy(max_attempts=1),
    )

    assert result.insufficient_evidence is True
    assert result.citations == []
    assert "没有说明退款状态" in result.answer


@pytest.mark.parametrize(
    "draft",
    [
        RAGAnswerDraft(
            answer="答案。[2]",
            citation_ids=[2],
            insufficient_evidence=False,
            evidence_note="引用不存在。",
        ),
        RAGAnswerDraft(
            answer="答案。[1]",
            citation_ids=[],
            insufficient_evidence=False,
            evidence_note="没有声明引用。",
        ),
        RAGAnswerDraft(
            answer="答案。[1]",
            citation_ids=[1],
            insufficient_evidence=True,
            evidence_note="证据不足。",
        ),
        RAGAnswerDraft(
            answer="答案。",
            citation_ids=[1],
            insufficient_evidence=False,
            evidence_note="正文没有引用标记。",
        ),
    ],
)
def test_validate_answer_draft_rejects_invalid_citations(draft):
    with pytest.raises(RAGQualityError):
        validate_answer_draft(draft, {1: make_hit()})


def test_validate_answer_draft_accepts_consistent_citations():
    draft = RAGAnswerDraft(
        answer="客单价的分母是订单数。[1]",
        citation_ids=[1],
        insufficient_evidence=False,
        evidence_note="资料直接给出了计算公式。",
    )

    assert validate_answer_draft(draft, {1: make_hit()}) == draft


def test_run_rag_rejects_blank_query_and_invalid_limits():
    with pytest.raises(ValueError, match="不能为空"):
        run_rag("  ", search_fn=FakeSearch(), answer_model=FakeAnswerModel(None))
    with pytest.raises(ValueError, match="candidate_k"):
        run_rag("问题", candidate_k=0, search_fn=FakeSearch(), answer_model=FakeAnswerModel(None))
    with pytest.raises(ValueError, match="top_n"):
        run_rag("问题", top_n=True, search_fn=FakeSearch(), answer_model=FakeAnswerModel(None))


def test_http_api_returns_rag_response_and_rejects_invalid_request(monkeypatch):
    expected = run_rag(
        "客单价怎么算？",
        search_fn=FakeSearch(),
        answer_model=FakeAnswerModel(
            RAGAnswerDraft(
                answer="客单价的分母是订单数。[1]",
                citation_ids=[1],
                insufficient_evidence=False,
                evidence_note="资料直接给出了计算公式。",
            )
        ),
        retry_policy=RetryPolicy(max_attempts=1),
    )
    monkeypatch.setattr(lesson15_api, "run_rag", lambda *args, **kwargs: expected)

    with TestClient(lesson15_api.app) as client:
        response = client.post("/rag/ask", json={
            "query": "客单价怎么算？",
            "candidate_k": 2,
            "top_n": 1,
            "rerank": False,
        })
        assert response.status_code == 200
        assert response.json()["citations"][0]["source"] == "business_metrics.md"
        assert client.post("/rag/ask", json={"query": "  "}).status_code == 422
        assert client.post("/rag/ask", json={
            "query": "问题",
            "candidate_k": 0,
        }).status_code == 422


def test_http_api_maps_quality_errors_to_bad_gateway(monkeypatch):
    def failed(*args, **kwargs):
        raise RAGQualityError("引用校验失败。")

    monkeypatch.setattr(lesson15_api, "run_rag", failed)

    with TestClient(lesson15_api.app) as client:
        response = client.post("/rag/ask", json={"query": "客单价怎么算？"})

    assert response.status_code == 502
    assert response.json() == {"detail": "引用校验失败。"}


def test_rag_preserves_rerank_fallback_warning():
    hit = make_hit().model_copy(update={"rerank_score": None})
    retrieval = SearchResult(query="订单数", embedding_model="fake",
                             rerank_warning="重排序服务暂时不可用，已使用向量召回结果。",
                             candidates=[hit], results=[hit])
    model = FakeAnswerModel(RAGAnswerDraft(
        answer="根据知识库资料回答。[1]", citation_ids=[1],
        insufficient_evidence=False, evidence_note="有证据。",
    ))
    result = run_rag("订单数", search_fn=FakeSearch(retrieval), answer_model=model,
                     retry_policy=RetryPolicy(max_attempts=1))
    assert result.rerank_warning == retrieval.rerank_warning
    assert result.rerank_model is None
    assert result.citations[0].source == hit.metadata.source
