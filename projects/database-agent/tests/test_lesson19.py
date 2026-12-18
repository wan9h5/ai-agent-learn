"""使用真实 SQLite 和会话容器；仅替换外部模型及混合图入口。"""
import json

import pytest

from app import lesson19


@pytest.fixture
def stores(tmp_path):
    return lesson19.SessionHistory(keep_turns=2), lesson19.PreferenceStore(tmp_path / "memory.db")


def test_session_isolation_and_keep_turns(stores):
    history, _ = stores
    for i in range(3):
        history.append("alice", "a", lesson19.ConversationTurn(str(i), "回答"))
    assert [turn.question for turn in history.get("alice", "a")] == ["1", "2"]
    assert history.get("alice", "b") == ()
    assert history.get("bob", "a") == ()
    history.clear("alice", "a")
    assert history.get("alice", "a") == ()


def test_preferences_persist_update_and_forget(stores):
    _, store = stores
    assert store.recall("alice") is None
    assert store.remember("alice", "营收") == "销售额"
    other_process = lesson19.PreferenceStore(store.db_path)
    assert other_process.recall("alice") == "销售额"
    assert other_process.recall("bob") is None
    other_process.remember("alice", "订单数")
    assert store.recall("alice") == "订单数"
    store.forget("alice")
    assert other_process.recall("alice") is None


def test_invalid_preference_does_not_replace(stores):
    _, store = stores
    store.remember("alice", "订单数")
    with pytest.raises(ValueError):
        store.remember("alice", "未知指标")
    assert store.recall("alice") == "订单数"


def test_first_turn_passes_through_without_resolve(stores, monkeypatch):
    history, preferences = stores
    monkeypatch.setattr(lesson19, "build_resolve_model", lambda: pytest.fail("不应改写"))
    monkeypatch.setattr(lesson19, "run_hybrid", lambda query, **kw: {"answer": query})
    result = lesson19.run_memory_turn(
        "  订单数是什么？  ", user_id="alice", session_id="a",
        history_store=history, preference_store=preferences,
    )
    assert result.resolved_query == "订单数是什么？"
    assert result.history_count == 0
    assert history.get("alice", "a")[0].question == "订单数是什么？"


def test_followup_and_preference_injected(stores, monkeypatch):
    history, preferences = stores
    history.append("alice", "a", lesson19.ConversationTurn("订单数是什么？", "订单数量"))
    preferences.remember("alice", "销售额")
    received = []

    class FakeResolver:
        def invoke(self, messages):
            received.append(json.loads(messages[-1].content))
            return lesson19.ResolvedQuery(query="订单数的计算口径是什么？")

    monkeypatch.setattr(lesson19, "build_resolve_model", lambda: FakeResolver())
    monkeypatch.setattr(lesson19, "run_hybrid",
                        lambda query, **kw: {"answer": query, "status": "completed"})
    result = lesson19.run_memory_turn(
        "它的计算口径呢？", user_id="alice", session_id="a",
        history_store=history, preference_store=preferences,
    )
    assert received == [{
        "history": [{"question": "订单数是什么？", "answer": "订单数量"}],
        "preferred_metric": "销售额", "current_query": "它的计算口径呢？",
    }]
    assert result.task_state["status"] == "completed"
    assert result.answer == "订单数的计算口径是什么？"
    assert history.get("alice", "a")[-1].question == "它的计算口径呢？"
    # 新会话没有原会话历史，但仍能读取同一用户偏好。
    lesson19.run_memory_turn(
        "我关注的指标是什么？", user_id="alice", session_id="new",
        history_store=history, preference_store=preferences,
    )
    assert received[-1]["history"] == []
    assert received[-1]["preferred_metric"] == "销售额"


def test_failed_turn_does_not_write_history(stores, monkeypatch):
    history, preferences = stores

    def fail(*args, **kwargs):
        raise RuntimeError("graph failed")

    monkeypatch.setattr(lesson19, "run_hybrid", fail)
    with pytest.raises(RuntimeError):
        lesson19.run_memory_turn("问题", user_id="alice", session_id="a",
                                 history_store=history, preference_store=preferences)
    assert history.get("alice", "a") == ()


@pytest.mark.parametrize("raw", [{"query": " "}, {"query": 123}, {"query": "问题", "action": "sql"}])
def test_invalid_resolve_rejected(stores, monkeypatch, raw):
    history, preferences = stores
    preferences.remember("alice", "订单数")

    class FakeResolver:
        def invoke(self, messages):
            return raw

    monkeypatch.setattr(lesson19, "build_resolve_model", lambda: FakeResolver())
    monkeypatch.setattr(lesson19, "run_hybrid", lambda *a, **kw: pytest.fail("不得执行图"))
    with pytest.raises(ValueError):
        lesson19.run_memory_turn("问题", user_id="alice", session_id="a",
                                 history_store=history, preference_store=preferences)
    assert history.get("alice", "a") == ()


def test_blank_input_rejected(stores):
    history, preferences = stores
    with pytest.raises(ValueError, match="不能为空"):
        lesson19.run_memory_turn(" ", user_id="alice", session_id="a",
                                 history_store=history, preference_store=preferences)


@pytest.mark.parametrize("value", [0, 21, True])
def test_keep_turns_validation(value):
    with pytest.raises(ValueError):
        lesson19.SessionHistory(value)

def test_memory_turn_enters_real_hybrid_graph(stores, monkeypatch):
    from app import lesson18

    history, preferences = stores
    preferences.remember("alice", "订单数")

    class FakeResolver:
        def invoke(self, _):
            return lesson19.ResolvedQuery(query="订单数的计算口径是什么？")

    class FakeRouter:
        def invoke(self, _):
            return lesson18.RouteDecision(action="metric_lookup", metric="订单数")

    monkeypatch.setattr(lesson19, "build_resolve_model", lambda: FakeResolver())
    monkeypatch.setattr(lesson18, "build_route_model", lambda: FakeRouter())
    result = lesson19.run_memory_turn(
        "我关注的指标怎么算？", user_id="alice", session_id="a",
        history_store=history, preference_store=preferences,
    )
    assert result.task_state["status"] == "completed"
    assert "COUNT(orders.id)" in result.answer
    assert len(history.get("alice", "a")) == 1
