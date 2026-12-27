import json

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

from app import lesson14, lesson14_api
from app.lesson13 import (
    EmbeddingConfigurationError,
    embed_chunks,
    save_embedding_records,
    split_documents,
)
from app.lesson14 import (
    IndexLoadError,
    RerankItem,
    RetrievalServiceError,
    SiliconFlowReranker,
    load_index,
    search_knowledge,
)


class FakeEmbeddings:
    model = "BAAI/bge-m3"

    def __init__(self, query_vector=None):
        self.query_vector = [1.0, 0.0] if query_vector is None else query_vector
        self.queries = []

    def embed_documents(self, texts):
        return [[10.0, 0.0], [0.8, 0.6], [0.0, 1.0]]

    def embed_query(self, text):
        self.queries.append(text)
        return self.query_vector


@pytest.fixture
def index_path(tmp_path):
    documents = [
        Document(
            page_content=text,
            metadata={"source": source, "document_id": f"doc-{number}", "file_type": "md"},
        )
        for number, (text, source) in enumerate(
            [
                ("订单金额总额使用 SUM。", "data_dictionary.md"),
                ("客单价等于订单总金额除以订单数。", "business_metrics.md"),
                ("客户名称使用 customers.name。", "customers.md"),
            ]
        )
    ]
    chunks = split_documents(documents)
    embeddings = FakeEmbeddings()
    index_path = tmp_path / "lesson13.jsonl"
    records = embed_chunks(chunks, embeddings, embedding_model=embeddings.model)
    save_embedding_records(records, index_path)
    return index_path


def test_vector_only_reads_the_index_and_returns_cosine_scores(index_path):
    query_client = FakeEmbeddings()
    result = search_knowledge(
        "  客单价怎么算？  ", load_index(index_path), query_client,
        candidate_k=8, top_n=2,
    )

    assert query_client.queries == ["客单价怎么算？"]
    assert [hit.vector_score for hit in result.candidates] == pytest.approx([1.0, 0.8, 0.0])
    assert result.results == result.candidates[:2]
    assert result.results[1].metadata.source == "business_metrics.md"
    assert result.results[1].metadata.chunk_index == 0
    assert result.results[1].metadata.model_extra["start_index"] == 0
    assert result.rerank_model is None


def test_rerank_sends_only_recalled_candidates_and_maps_indices_back(index_path):
    def respond(request):
        assert request.method == "POST"
        assert request.url.path == "/v1/rerank"
        assert request.headers["Authorization"] == "Bearer example-test-key"
        assert json.loads(request.content) == {
            "model": "BAAI/bge-reranker-v2-m3",
            "query": "客单价怎么算？",
            "documents": ["订单金额总额使用 SUM。", "客单价等于订单总金额除以订单数。"],
            "top_n": 2,
            "return_documents": False,
        }
        return httpx.Response(200, json={
            "results": [
                {"index": 1, "relevance_score": 0.92},
                {"index": 0, "relevance_score": 0.35},
            ],
        })

    with httpx.Client(
        base_url="https://api.siliconflow.cn/v1",
        headers={"Authorization": "Bearer example-test-key"},
        transport=httpx.MockTransport(respond),
    ) as client:
        reranker = SiliconFlowReranker(client, "BAAI/bge-reranker-v2-m3")
        result = search_knowledge(
            "客单价怎么算？", load_index(index_path), FakeEmbeddings(),
            candidate_k=2, top_n=8, reranker=reranker,
        )

    assert [hit.id for hit in result.candidates] == ["doc-0:0000", "doc-1:0000"]
    assert [hit.id for hit in result.results] == ["doc-1:0000", "doc-0:0000"]
    assert result.results[0].vector_rank == 2
    assert result.results[0].vector_score == pytest.approx(0.8)
    assert result.results[0].rerank_score == 0.92
    assert result.results[0].metadata.source == "business_metrics.md"
    assert result.candidates[1].rerank_score is None


@pytest.mark.parametrize("indexes", [[2], [1, 1], []])
def test_invalid_reranker_indices_or_empty_response(index_path, indexes):
    class BadReranker:
        model = "bad-model"

        def rerank(self, query, documents, top_n):
            return [RerankItem(index=index, relevance_score=0.9) for index in indexes]

    with pytest.raises(RetrievalServiceError):
        search_knowledge(
            "客单价怎么算？", load_index(index_path), FakeEmbeddings(),
            candidate_k=2, top_n=2, reranker=BadReranker(),
        )


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(429, json={"error": "provider details"}), "HTTP 429"),
        (httpx.Response(200, json={"results": [{"index": "0", "relevance_score": 0.9}]}),
         "无效的 results"),
    ],
)
def test_rerank_provider_errors(response, message):
    with httpx.Client(
        base_url="https://api.siliconflow.cn/v1",
        transport=httpx.MockTransport(lambda request: response),
    ) as client:
        with pytest.raises(RetrievalServiceError, match=message):
            SiliconFlowReranker(client, "test-model").rerank("查询", ["候选"], 1)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("embedding_dimensions", 3, "维度"),
        ("embedding_model", "another-model", "混用"),
        ("embedding", [1.0, "0.5"], "格式"),
    ],
)
def test_load_index_detects_inconsistent_records(index_path, field, value, message):
    lines = index_path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[1])
    record[field] = value
    lines[1] = json.dumps(record)
    index_path.write_text("\n".join(lines), encoding="utf-8")

    with pytest.raises(IndexLoadError, match=message):
        load_index(index_path)


def test_missing_index_suggests_ingest(tmp_path):
    with pytest.raises(IndexLoadError, match="lesson13 ingest"):
        load_index(tmp_path / "missing.jsonl")


@pytest.mark.parametrize("vector", [[1.0], [0.0, 0.0], [float("nan"), 1.0]])
def test_query_vector_must_be_comparable(index_path, vector):
    with pytest.raises(RetrievalServiceError, match="查询 Embedding 向量无效"):
        search_knowledge("客单价怎么算？", load_index(index_path), FakeEmbeddings(vector))


def test_query_embedding_must_use_the_same_model(index_path):
    embeddings = FakeEmbeddings()
    embeddings.model = "another-model"
    with pytest.raises(EmbeddingConfigurationError, match="索引模型"):
        search_knowledge("客单价怎么算？", load_index(index_path), embeddings)
    assert embeddings.queries == []


def test_cli_vector_only_returns_json(index_path, monkeypatch, capsys):
    monkeypatch.setattr(lesson14, "build_embeddings", FakeEmbeddings)
    monkeypatch.setenv("RERANK_TIMEOUT_SECONDS", "unused-in-vector-only-mode")

    status = lesson14.main([
        "客单价怎么算？", "--index", str(index_path), "--vector-only", "--top-n", "1",
    ])

    assert status == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["results"][0]["id"] == "doc-0:0000"
    assert "rerank_model" not in payload
    assert "rerank_score" not in payload["results"][0]


def test_cli_default_mode_calls_rerank_and_returns_final_order(index_path, monkeypatch, capsys):
    real_httpx_client = httpx.Client

    def respond(request):
        assert request.url.path == "/v1/rerank"
        assert request.headers["Authorization"] == "Bearer example-test-key"
        assert json.loads(request.content)["model"] == "BAAI/bge-reranker-v2-m3"
        return httpx.Response(200, json={
            "results": [{"index": 1, "relevance_score": 0.92}],
        })

    def make_client(**kwargs):
        return real_httpx_client(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(lesson14, "build_embeddings", FakeEmbeddings)
    monkeypatch.setattr(lesson14.httpx, "Client", make_client)
    monkeypatch.setenv("SILICONFLOW_API_KEY", "example-test-key")
    monkeypatch.setenv("RERANK_BASE_URL", "")
    monkeypatch.setenv("RERANK_MODEL", "")
    monkeypatch.setenv("RERANK_TIMEOUT_SECONDS", "60")

    status = lesson14.main(["客单价怎么算？", "--index", str(index_path), "--top-n", "1"])

    assert status == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["results"][0]["vector_rank"] == 2
    assert payload["results"][0]["rerank_score"] == 0.92
    assert payload["results"][0]["metadata"]["source"] == "business_metrics.md"


def test_http_search_uses_shared_search_and_rejects_blank_query(index_path, monkeypatch):
    def search_in_test_index(query, **options):
        return lesson14.run_search(query, index_path=index_path, **options)

    monkeypatch.setattr(lesson14, "build_embeddings", FakeEmbeddings)
    monkeypatch.setattr(lesson14_api, "run_search", search_in_test_index)
    with TestClient(lesson14_api.app) as client:
        response = client.post("/retrieval/search", json={
            "query": " 客单价怎么算？ ", "candidate_k": 2, "top_n": 1, "rerank": False,
        })
        assert response.status_code == 200
        assert len(response.json()["candidates"]) == 2
        assert response.json()["results"][0]["metadata"]["source"] == "data_dictionary.md"
        assert client.post("/retrieval/search", json={"query": "  "}).status_code == 422


@pytest.mark.parametrize(
    ("error", "code"),
    [(IndexLoadError("索引文件不存在"), 503), (RetrievalServiceError("服务失败"), 502)],
)
def test_http_search_maps_index_and_provider_failures(monkeypatch, error, code):
    def failed_search(*args, **kwargs):
        raise error

    monkeypatch.setattr(lesson14_api, "run_search", failed_search)
    with TestClient(lesson14_api.app) as client:
        response = client.post("/retrieval/search", json={"query": "客单价怎么算？"})
    assert response.status_code == code
    assert response.json() == {"detail": str(error)}


@pytest.mark.parametrize("status", [429, 503])
def test_rerank_unavailable_falls_back_to_existing_candidates(index_path, status):
    embeddings = FakeEmbeddings()
    with httpx.Client(
        base_url="https://api.siliconflow.cn/v1",
        transport=httpx.MockTransport(lambda request: httpx.Response(status)),
    ) as client:
        reranker = SiliconFlowReranker(client, "test-model")
        result = search_knowledge("订单数", load_index(index_path), embeddings,
                                  top_n=2, reranker=reranker)
    assert len(embeddings.queries) == 1
    assert result.results == result.candidates[:2]
    assert result.rerank_model is None
    assert result.rerank_warning
    assert all(hit.rerank_score is None for hit in result.results)
