"""S5-02：读取第 13 节的向量索引，执行召回和重排序。"""

import argparse
import math
import os
import sys
from pathlib import Path
from typing import Annotated, Protocol

import httpx
from openai import OpenAIError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    TypeAdapter,
    ValidationError,
)

from app.lesson13 import DEFAULT_OUTPUT_PATH, EmbeddingConfigurationError, build_embeddings


DEFAULT_CANDIDATE_K = 8
DEFAULT_TOP_N = 3
DEFAULT_RERANK_MODEL = "BAAI/bge-reranker-v2-m3"
DEFAULT_RERANK_BASE_URL = "https://api.siliconflow.cn/v1"
Vector = Annotated[list[FiniteFloat], Field(min_length=1)]
VECTOR_ADAPTER = TypeAdapter(Vector, config=ConfigDict(strict=True))


class IndexLoadError(ValueError):
    """索引文件缺失、损坏，或包含不一致的向量。"""


class RetrievalServiceError(RuntimeError):
    """外部模型调用失败或返回了无效结果。"""


class RerankUnavailableError(RetrievalServiceError):
    """重排服务暂时不可用；有效的向量召回可作为降级结果。"""


class QueryEmbeddings(Protocol):
    model: str

    def embed_query(self, text: str) -> list[float]:
        ...


class ChunkMetadata(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)

    source: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    chunk_index: int = Field(ge=0)
    chunk_id: str = Field(min_length=1)


class IndexedChunk(BaseModel):
    model_config = ConfigDict(strict=True)

    id: str = Field(min_length=1)
    content: str = Field(min_length=1)
    metadata: ChunkMetadata
    embedding_model: str = Field(min_length=1)
    embedding_dimensions: int = Field(gt=0)
    embedding: Vector


class SearchHit(BaseModel):
    id: str
    content: str
    metadata: ChunkMetadata
    vector_rank: int
    vector_score: float
    rerank_score: float | None = None


class SearchResult(BaseModel):
    query: str
    embedding_model: str
    rerank_model: str | None = None
    rerank_warning: str | None = None
    candidates: list[SearchHit]
    results: list[SearchHit]


class RerankItem(BaseModel):
    index: int = Field(ge=0)
    relevance_score: FiniteFloat


RERANK_ITEMS_ADAPTER = TypeAdapter(list[RerankItem])


class Reranker(Protocol):
    model: str

    def rerank(
        self, query: str, documents: list[str], top_n: int,
    ) -> list[RerankItem]:
        ...


class SiliconFlowReranker:
    def __init__(self, client: httpx.Client, model: str) -> None:
        self.client = client
        self.model = model

    def rerank(
        self, query: str, documents: list[str], top_n: int,
    ) -> list[RerankItem]:
        try:
            response = self.client.post(
                "rerank",
                json={
                    "model": self.model,
                    "query": query,
                    "documents": documents,
                    "top_n": top_n,
                    # 本地已保留候选原文和来源，只需接口返回下标和分数。
                    "return_documents": False,
                },
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 429 or status >= 500:
                raise RerankUnavailableError(f"重排序服务返回 HTTP {status}。") from None
            raise RetrievalServiceError(f"重排序服务返回 HTTP {status}。") from None
        except httpx.RequestError as exc:
            raise RerankUnavailableError(
                f"重排序请求失败（{type(exc).__name__}）。"
            ) from None

        try:
            payload = response.json()
            return RERANK_ITEMS_ADAPTER.validate_python(payload["results"], strict=True)
        except (ValueError, KeyError, TypeError):
            raise RetrievalServiceError("重排序服务返回了无效的 results。") from None


def load_index(path: Path = DEFAULT_OUTPUT_PATH) -> list[IndexedChunk]:
    records: list[IndexedChunk] = []
    seen_ids: set[str] = set()
    try:
        with path.expanduser().open(encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                if not line.strip():
                    continue
                try:
                    record = IndexedChunk.model_validate_json(line)
                except ValidationError:
                    raise IndexLoadError(f"索引第 {line_number} 行格式无效。") from None
                if record.id != record.metadata.chunk_id or record.id in seen_ids:
                    raise IndexLoadError(f"索引第 {line_number} 行的文本块 ID 不一致或重复。")
                if len(record.embedding) != record.embedding_dimensions:
                    raise IndexLoadError(f"索引第 {line_number} 行的向量维度与记录不符。")
                if records and (
                    record.embedding_model != records[0].embedding_model
                    or record.embedding_dimensions != records[0].embedding_dimensions
                ):
                    raise IndexLoadError("索引混用了不同的 Embedding 模型或维度。")
                seen_ids.add(record.id)
                records.append(record)
    except FileNotFoundError:
        raise IndexLoadError("索引文件不存在。请先运行 python -m app.lesson13 ingest。") from None
    except (OSError, UnicodeError):
        raise IndexLoadError("无法读取索引文件，请检查路径、权限和 UTF-8 编码。") from None

    if not records:
        raise IndexLoadError("索引为空。请先添加非空文档，再运行 python -m app.lesson13 ingest。")
    return records


def _unit_vector(vector: list[float]) -> list[float]:
    length = math.hypot(*vector)
    if length == 0 or not math.isfinite(length):
        raise ValueError("余弦相似度要求向量长度为有限正数。")
    return [component / length for component in vector]


def search_knowledge(
    query: str,
    records: list[IndexedChunk],
    embeddings: QueryEmbeddings,
    *,
    candidate_k: int = DEFAULT_CANDIDATE_K,
    top_n: int = DEFAULT_TOP_N,
    reranker: Reranker | None = None,
) -> SearchResult:
    """接受 load_index 校验过的记录，同时返回召回顺序与最终顺序。"""
    query = query.strip()
    if not query:
        raise ValueError("查询不能为空。")
    if candidate_k < 1 or top_n < 1:
        raise ValueError("candidate_k 和 top_n 必须为正整数。")
    if not records:
        raise IndexLoadError("索引为空。")

    index_model = records[0].embedding_model
    dimension = records[0].embedding_dimensions
    if embeddings.model != index_model:
        raise EmbeddingConfigurationError(
            f"查询模型 {embeddings.model} 与索引模型 {index_model} 不同。"
            "请切换到索引使用的模型，或重新生成索引。"
        )

    try:
        raw_vector = embeddings.embed_query(query)
        vector = VECTOR_ADAPTER.validate_python(raw_vector)
        if len(vector) != dimension:
            raise ValueError("查询向量维度与索引不一致。")
        query_vector = _unit_vector(vector)
    except OpenAIError as exc:
        raise RetrievalServiceError(
            f"查询 Embedding 请求失败（{type(exc).__name__}）。"
        ) from None
    except ValueError:
        raise RetrievalServiceError(
            "查询 Embedding 向量无效，请检查向量维度和数值。"
        ) from None

    scored: list[tuple[IndexedChunk, float]] = []
    for record in records:
        try:
            document_vector = _unit_vector(record.embedding)
        except ValueError:
            raise IndexLoadError(f"文本块 {record.id} 的索引向量无效。") from None
        # 两个单位向量的点积就是余弦相似度。夹住浮点舍入造成的微小越界。
        score = math.fsum(
            query_value * document_value
            for query_value, document_value in zip(query_vector, document_vector, strict=True)
        )
        scored.append((record, max(-1.0, min(1.0, score))))
    scored.sort(key=lambda item: (-item[1], item[0].id))

    candidates = [
        SearchHit(
            id=record.id,
            content=record.content,
            metadata=record.metadata,
            vector_rank=rank,
            vector_score=score,
        )
        for rank, (record, score) in enumerate(scored[:candidate_k], start=1)
    ]
    limit = min(top_n, len(candidates))
    results = candidates[:limit]
    rerank_model = None
    rerank_warning = None
    if reranker is not None:
        try:
            ranking = reranker.rerank(query, [hit.content for hit in candidates], limit)
        except RerankUnavailableError:
            # 复用已完成的召回，不再次请求 Embedding，也不把降级伪装成重排成功。
            rerank_warning = "重排序服务暂时不可用，已使用向量召回结果。"
        else:
            if not ranking or len(ranking) > limit:
                raise RetrievalServiceError("重排序服务返回的结果数量无效。")
            results = []
            seen_indexes: set[int] = set()
            for item in ranking:
                # index 是 documents 数组的下标。按它找回本地文本、来源和召回分数。
                if not 0 <= item.index < len(candidates) or item.index in seen_indexes:
                    raise RetrievalServiceError("重排序服务返回了越界或重复的候选下标。")
                hit = candidates[item.index]
                results.append(hit.model_copy(update={"rerank_score": item.relevance_score}))
                seen_indexes.add(item.index)
            rerank_model = reranker.model
    return SearchResult(
        query=query,
        embedding_model=index_model,
        rerank_model=rerank_model,
        rerank_warning=rerank_warning,
        candidates=candidates,
        results=results,
    )


def run_search(
    query: str,
    *,
    index_path: Path = DEFAULT_OUTPUT_PATH,
    candidate_k: int = DEFAULT_CANDIDATE_K,
    top_n: int = DEFAULT_TOP_N,
    rerank: bool = True,
) -> SearchResult:
    """CLI 和 FastAPI 都通过此入口运行相同的检索流程。"""
    records = load_index(index_path)
    # 复用上一节的 Embedding 客户端，由它加载项目 .env 并验证密钥。
    embeddings = build_embeddings()
    if not rerank:
        return search_knowledge(
            query, records, embeddings, candidate_k=candidate_k, top_n=top_n,
        )

    timeout_text = os.getenv("RERANK_TIMEOUT_SECONDS", "60")
    try:
        timeout = float(timeout_text)
    except ValueError:
        raise EmbeddingConfigurationError("RERANK_TIMEOUT_SECONDS 必须是有限正数。") from None
    if not math.isfinite(timeout) or timeout <= 0:
        raise EmbeddingConfigurationError("RERANK_TIMEOUT_SECONDS 必须是有限正数。")

    base_url = os.getenv("RERANK_BASE_URL", "").strip() or DEFAULT_RERANK_BASE_URL
    model = os.getenv("RERANK_MODEL", "").strip() or DEFAULT_RERANK_MODEL
    api_key = os.environ["SILICONFLOW_API_KEY"].strip()
    try:
        with httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        ) as client:
            return search_knowledge(
                query, records, embeddings,
                candidate_k=candidate_k,
                top_n=top_n,
                reranker=SiliconFlowReranker(client, model),
            )
    except httpx.InvalidURL:
        raise EmbeddingConfigurationError("请检查 RERANK_BASE_URL 的配置。") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S5-02：向量召回与重排序")
    parser.add_argument("query", help="需要在知识库中检索的问题")
    parser.add_argument("--index", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--candidate-k", type=int, default=DEFAULT_CANDIDATE_K)
    parser.add_argument("--top-n", type=int, default=DEFAULT_TOP_N)
    parser.add_argument("--vector-only", action="store_true", help="只执行向量召回")
    args = parser.parse_args(argv)
    if not args.query.strip() or args.candidate_k < 1 or args.top_n < 1:
        parser.error("查询不能为空，且 --candidate-k 和 --top-n 必须为正整数。")

    try:
        result = run_search(
            args.query,
            index_path=args.index,
            candidate_k=args.candidate_k,
            top_n=args.top_n,
            rerank=not args.vector_only,
        )
    except (IndexLoadError, EmbeddingConfigurationError, RetrievalServiceError) as exc:
        print(f"检索失败：{exc}", file=sys.stderr)
        return 1

    print(result.model_dump_json(indent=2, exclude_none=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
