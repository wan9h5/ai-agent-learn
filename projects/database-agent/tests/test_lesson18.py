"""在真实 LangGraph 图中测试混合架构，仅替换外部模型/RAG 调用。"""
import pytest

from app import lesson18
from app.lesson15 import RAGResponse, RAGQualityError


def set_decision(monkeypatch, decision):
    calls = []

    class FakeRouter:
        def invoke(self, messages):
            calls.append(messages)
            return decision

    monkeypatch.setattr(lesson18, "build_route_model", lambda: FakeRouter())
    return calls


def forbid_rag(*args, **kwargs):
    pytest.fail("这条路径不应调用 RAG")


def test_metric_lookup_uses_real_tool(monkeypatch):
    calls = set_decision(monkeypatch, {"action": "metric_lookup", "metric": "订单数量"})
    monkeypatch.setattr(lesson18, "run_adaptive_rag", forbid_rag)

    state = lesson18.run_hybrid("  订单数量是什么？  ")
    assert state["status"] == "completed"
    assert state["query"] == "订单数量是什么？"
    assert "COUNT(orders.id)" in state["answer"]
    assert "response" not in state
    assert len(calls) == 1


def test_unknown_metric_is_not_success(monkeypatch):
    set_decision(monkeypatch, {"action": "metric_lookup", "metric": "未知指标"})
    monkeypatch.setattr(lesson18, "run_adaptive_rag", forbid_rag)
    assert lesson18.run_hybrid("未知指标的定义")["status"] == "not_found"


@pytest.mark.parametrize("insufficient", [True, False])
def test_rag_branch_preserves_response_and_attempts(monkeypatch, insufficient):
    set_decision(monkeypatch, {"action": "rag", "metric": ""})
    calls = []
    response = RAGResponse(
        query="复杂问题",
        answer="当前资料不足。" if insufficient else "资料回答。",
        insufficient_evidence=insufficient,
        evidence_note="测试结果",
        citations=[],
        candidate_count=4,
        result_count=2,
        embedding_model="fake",
    )

    def fake_rag(query, **kwargs):
        calls.append((query, kwargs))
        return {"response": response, "attempts": 2, "candidate_k": 4, "top_n": 2}

    monkeypatch.setattr(lesson18, "run_adaptive_rag", fake_rag)
    state = lesson18.run_hybrid("复杂问题", candidate_k=2, top_n=1, max_attempts=3, rerank=False)
    assert state["status"] == ("insufficient_evidence" if insufficient else "completed")
    assert state["response"] == response
    assert state["answer"] == response.answer
    assert state["attempts"] == 2
    assert state["candidate_k"] == 4
    assert calls == [("复杂问题", {"candidate_k": 2, "top_n": 1, "rerank": False, "max_attempts": 3})]
    assert "tool_result" not in state


def test_clarify_without_tools(monkeypatch):
    set_decision(monkeypatch, lesson18.RouteDecision(action="clarify", metric=""))
    monkeypatch.setattr(lesson18, "run_adaptive_rag", forbid_rag)
    monkeypatch.setattr(lesson18, "lookup_metric_definition", None)
    state = lesson18.run_hybrid("帮我处理一下")
    assert state["status"] == "needs_clarification"
    assert "请补充" in state["answer"]


@pytest.mark.parametrize("bad_decision", [
    {"action": "execute_sql", "metric": ""},
    {"action": "metric_lookup", "metric": " "},
    {"action": "rag", "metric": "订单数"},
    {"action": "rag", "metric": "", "sql": "SELECT 1"},
    {"action": "clarify"},
])
def test_invalid_decision_never_executes_tool(monkeypatch, bad_decision):
    set_decision(monkeypatch, bad_decision)
    monkeypatch.setattr(lesson18, "run_adaptive_rag", forbid_rag)
    monkeypatch.setattr(lesson18, "lookup_metric_definition", None)
    with pytest.raises(lesson18.HybridQualityError):
        lesson18.run_hybrid("问题")


def test_invalid_query_before_model_call(monkeypatch):
    calls = set_decision(monkeypatch, {"action": "clarify", "metric": ""})
    with pytest.raises(ValueError, match="不能为空"):
        lesson18.run_hybrid(" ")
    assert calls == []


@pytest.mark.parametrize("raw", ["not json", "[]", '{"ok": true}', '{"ok": false}'])
def test_bad_tool_result_rejected(monkeypatch, raw):
    set_decision(monkeypatch, {"action": "metric_lookup", "metric": "订单数"})

    class FakeTool:
        def invoke(self, _):
            return raw

    monkeypatch.setattr(lesson18, "lookup_metric_definition", FakeTool())
    with pytest.raises(lesson18.HybridQualityError):
        lesson18.run_hybrid("订单数定义")


def test_rag_exception_propagates(monkeypatch):
    set_decision(monkeypatch, {"action": "rag", "metric": ""})

    def broken(*args, **kwargs):
        raise RAGQualityError("引用校验失败")

    monkeypatch.setattr(lesson18, "run_adaptive_rag", broken)
    with pytest.raises(RAGQualityError):
        lesson18.run_hybrid("问题")
