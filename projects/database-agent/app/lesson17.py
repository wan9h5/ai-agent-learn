"""S6-02：使用条件边、循环和终止条件组织 RAG 工作流。"""

import argparse
import sys
from typing import Any, Literal

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from app.lesson06 import ModelCallError, ModelConfigurationError
from app.lesson13 import EmbeddingConfigurationError
from app.lesson14 import (
    DEFAULT_CANDIDATE_K,
    DEFAULT_TOP_N,
    IndexLoadError,
    RetrievalServiceError,
)
from app.lesson15 import RAGQualityError, run_rag
from app.lesson16 import RAGGraphState, validate_request, collect_result


DEFAULT_MAX_ATTEMPTS = 3
MAX_ALLOWED_ATTEMPTS = 5
GRAPH_RECURSION_LIMIT = 20


class AdaptiveRAGState(RAGGraphState, total=False):
    """复用第 16 课的状态字段，新增循环计数和业务上限。"""

    attempts: int
    max_attempts: int


def initialize_request(state: AdaptiveRAGState) -> dict[str, Any]:
    """复用第 16 课的参数校验，并初始化循环计数。"""
    normalized = validate_request(state)
    max_attempts = state.get("max_attempts", DEFAULT_MAX_ATTEMPTS)

    if type(max_attempts) is not int or not 1 <= max_attempts <= MAX_ALLOWED_ATTEMPTS:
        raise ValueError(f"max_attempts 必须是 1 至 {MAX_ALLOWED_ATTEMPTS} 的整数。")

    return {
        **normalized,
        "attempts": 0,
        "max_attempts": max_attempts,
    }


def execute_rag_attempt(state: AdaptiveRAGState) -> dict[str, Any]:
    """使用当前检索范围执行一次完整的 RAG，并记录已完成轮数。"""
    attempts = state["attempts"] + 1
    print(
        f"[execute_rag_attempt] 第 {attempts} 次："
        f"candidate_k={state['candidate_k']}, top_n={state['top_n']}"
    )
    response = run_rag(
        state["query"],
        candidate_k=state["candidate_k"],
        top_n=state["top_n"],
        rerank=state["rerank"],
    )

    return {
        "response": response,
        "attempts": attempts,
        "status": "rag_completed",
    }


def route_after_rag(state: AdaptiveRAGState) -> Literal["finish", "expand"]:
    """读取更新后的状态，决定结束还是扩大检索范围。"""
    if not state["response"].insufficient_evidence:
        print("[route_after_rag] 当前证据充分，结束检索。")
        return "finish"

    if state["attempts"] >= state["max_attempts"]:
        print("[route_after_rag] 证据不足，但已达到尝试次数上限。")
        return "finish"

    print("[route_after_rag] 证据不足，扩大检索范围。")
    return "expand"


def expand_retrieval(state: AdaptiveRAGState) -> dict[str, Any]:
    """扩大候选与最终证据数量，下一轮由 execute_rag_attempt 读取。"""
    return {
        "candidate_k": state["candidate_k"] * 2,
        "top_n": state["top_n"] * 2,
        "status": "retrieval_expanded",
    }


def finalize_result(state: AdaptiveRAGState) -> dict[str, Any]:
    """保留最后一轮 RAG 的回答和引用，区分充分与不足。"""
    result = collect_result(state)
    if result["insufficient_evidence"]:
        result["status"] = "insufficient_evidence"
    return result


def build_adaptive_rag_graph():
    builder = StateGraph(AdaptiveRAGState)

    builder.add_node("initialize_request", initialize_request)
    builder.add_node("execute_rag_attempt", execute_rag_attempt)
    builder.add_node("expand_retrieval", expand_retrieval)
    builder.add_node("finalize_result", finalize_result)

    builder.add_edge(START, "initialize_request")
    builder.add_edge("initialize_request", "execute_rag_attempt")
    builder.add_conditional_edges(
        "execute_rag_attempt",
        route_after_rag,
        {
            "finish": "finalize_result",
            "expand": "expand_retrieval",
        },
    )
    builder.add_edge("expand_retrieval", "execute_rag_attempt")
    builder.add_edge("finalize_result", END)

    return builder.compile()


ADAPTIVE_RAG_GRAPH = build_adaptive_rag_graph()


def run_adaptive_rag(
    query: str,
    *,
    candidate_k: int = DEFAULT_CANDIDATE_K,
    top_n: int = DEFAULT_TOP_N,
    rerank: bool = True,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> dict[str, Any]:
    return ADAPTIVE_RAG_GRAPH.invoke(
        {
            "query": query,
            "candidate_k": candidate_k,
            "top_n": top_n,
            "rerank": rerank,
            "max_attempts": max_attempts,
            "status": "started",
        },
        config={"recursion_limit": GRAPH_RECURSION_LIMIT},
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S6-02：条件路由与循环")
    parser.add_argument("query", help="需要向知识库提问的问题")
    parser.add_argument("--candidate-k", type=int, default=DEFAULT_CANDIDATE_K)
    parser.add_argument("--top-n", type=int, default=DEFAULT_TOP_N)
    parser.add_argument("--max-attempts", type=int, default=DEFAULT_MAX_ATTEMPTS)
    parser.add_argument("--vector-only", action="store_true")
    args = parser.parse_args(argv)

    try:
        final_state = run_adaptive_rag(
            args.query,
            candidate_k=args.candidate_k,
            top_n=args.top_n,
            rerank=not args.vector_only,
            max_attempts=args.max_attempts,
        )
    except (
        ValueError,
        IndexLoadError,
        EmbeddingConfigurationError,
        ModelConfigurationError,
        RetrievalServiceError,
        ModelCallError,
        RAGQualityError,
        GraphRecursionError,
    ) as exc:
        message = exc.public_message if isinstance(exc, ModelCallError) else str(exc)
        print(f"LangGraph 执行失败：{message}", file=sys.stderr)
        return 1

    print("\nLangGraph 最终 State：")
    print(f"status={final_state['status']}")
    print(f"attempts={final_state['attempts']}/{final_state['max_attempts']}")
    print(f"candidate_k={final_state['candidate_k']}")
    print(f"top_n={final_state['top_n']}")
    print(final_state["response"].model_dump_json(indent=2, exclude_none=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
