"""S6-01：使用 LangGraph 的 State、Node、Edge 组织 RAG 流程。"""

import argparse
import sys
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.lesson06 import ModelCallError, ModelConfigurationError
from app.lesson13 import EmbeddingConfigurationError
from app.lesson14 import (
    DEFAULT_CANDIDATE_K,
    DEFAULT_TOP_N,
    IndexLoadError,
    RetrievalServiceError,
)
from app.lesson15 import RAGQualityError, RAGResponse, run_rag


class RAGGraphState(TypedDict, total=False):
    """LangGraph 在节点之间共享的流程状态。"""

    query: str
    candidate_k: int
    top_n: int
    rerank: bool
    status: str
    response: RAGResponse
    answer: str
    insufficient_evidence: bool
    citation_count: int


def validate_request(state: RAGGraphState) -> dict[str, Any]:
    """第一个节点：读取初始 State，规范化并校验请求参数。"""
    query = state.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("用户问题不能为空。")

    candidate_k = state.get("candidate_k", DEFAULT_CANDIDATE_K)
    top_n = state.get("top_n", DEFAULT_TOP_N)
    rerank = state.get("rerank", True)

    if type(candidate_k) is not int or candidate_k < 1:
        raise ValueError("candidate_k 必须是正整数。")
    if type(top_n) is not int or top_n < 1:
        raise ValueError("top_n 必须是正整数。")
    if type(rerank) is not bool:
        raise ValueError("rerank 必须是布尔值。")

    print("[validate_request] 请求已校验，向 State 写入规范化参数。")
    return {
        "query": query.strip(),
        "candidate_k": candidate_k,
        "top_n": top_n,
        "rerank": rerank,
        "status": "validated",
    }


def execute_rag(state: RAGGraphState) -> dict[str, Any]:
    """第二个节点：复用第 15 课的 RAG 流程，不重复实现检索和回答逻辑。"""
    print("[execute_rag] 开始执行第 15 课的 run_rag()。")
    response = run_rag(
        state["query"],
        candidate_k=state["candidate_k"],
        top_n=state["top_n"],
        rerank=state["rerank"],
    )
    print("[execute_rag] RAG 流程完成，将 RAGResponse 写入 State。")
    return {
        "response": response,
        "status": "rag_completed",
    }


def collect_result(state: RAGGraphState) -> dict[str, Any]:
    """第三个节点：从 RAGResponse 提取流程摘要，写回 State。"""
    response = state["response"]
    print("[collect_result] 正在整理最终结果。")
    return {
        "answer": response.answer,
        "insufficient_evidence": response.insufficient_evidence,
        "citation_count": len(response.citations),
        "status": "completed",
    }


def build_rag_graph():
    """声明 StateGraph，注册节点和边，最后编译成可执行图。"""
    builder = StateGraph(RAGGraphState)

    builder.add_node("validate_request", validate_request)
    builder.add_node("execute_rag", execute_rag)
    builder.add_node("collect_result", collect_result)

    builder.add_edge(START, "validate_request")
    builder.add_edge("validate_request", "execute_rag")
    builder.add_edge("execute_rag", "collect_result")
    builder.add_edge("collect_result", END)

    return builder.compile()


# compile() 只构建可执行图，不会执行节点，也不会发起模型请求。
RAG_GRAPH = build_rag_graph()


def run_rag_graph(
    query: str,
    *,
    candidate_k: int = DEFAULT_CANDIDATE_K,
    top_n: int = DEFAULT_TOP_N,
    rerank: bool = True,
) -> dict[str, Any]:
    """向编译后的图传入初始 State，并通过 invoke() 启动整个流程。"""
    return RAG_GRAPH.invoke(
        {
            "query": query,
            "candidate_k": candidate_k,
            "top_n": top_n,
            "rerank": rerank,
            "status": "started",
        }
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="S6-01：LangGraph State、Node、Edge"
    )
    parser.add_argument("query", help="需要向知识库提问的问题")
    parser.add_argument("--candidate-k", type=int, default=DEFAULT_CANDIDATE_K)
    parser.add_argument("--top-n", type=int, default=DEFAULT_TOP_N)
    parser.add_argument(
        "--vector-only",
        action="store_true",
        help="只执行向量召回，不调用重排序模型",
    )
    args = parser.parse_args(argv)

    try:
        final_state = run_rag_graph(
            args.query,
            candidate_k=args.candidate_k,
            top_n=args.top_n,
            rerank=not args.vector_only,
        )
    except (
        ValueError,
        IndexLoadError,
        EmbeddingConfigurationError,
        ModelConfigurationError,
        RetrievalServiceError,
        ModelCallError,
        RAGQualityError,
    ) as exc:
        message = exc.public_message if isinstance(exc, ModelCallError) else str(exc)
        print(f"LangGraph 执行失败：{message}", file=sys.stderr)
        return 1

    print("\nLangGraph 最终 State：")
    print(f"status={final_state['status']}")
    print(f"query={final_state['query']}")
    print(f"citation_count={final_state['citation_count']}")

    print("\nRAG 最终响应：")
    print(final_state["response"].model_dump_json(indent=2, exclude_none=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
