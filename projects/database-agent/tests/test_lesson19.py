"""使用真实 SQLite 和会话容器；仅替换外部模型及混合图入口。"""
import json

import pytest

from app import lesson19


@pytest.fixture
# pytest fixture：每个测试创建独立的短期容器及临时 SQLite 文件；保留 2 轮便于验证裁剪，不污染实际学习数据库。
def stores(tmp_path):
    return lesson19.SessionHistory(keep_turns=2), lesson19.PreferenceStore(tmp_path / "memory.db")


# 验证追加 3 轮后只保留最近 2 轮，同时检查不同会话、不同用户互相隔离，清理只作用于当前会话。
def test_session_isolation_and_keep_turns(stores):
    history, _ = stores
    for i in range(3):
        history.append("alice", "a", lesson19.ConversationTurn(str(i), "回答"))
    assert [turn.question for turn in history.get("alice", "a")] == ["1", "2"]
    assert history.get("alice", "b") == ()
    assert history.get("bob", "a") == ()
    history.clear("alice", "a")
    assert history.get("alice", "a") == ()


# 验证别名转换、SQLite 持久化、新实例读取、用户隔离、同用户更新及删除。另建 store 实例模拟重新打开数据库。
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


# 验证非法指标在写入前被拒绝，原有合法长期偏好不被覆盖。
def test_invalid_preference_does_not_replace(stores):
    _, store = stores
    store.remember("alice", "订单数")
    with pytest.raises(ValueError):
        store.remember("alice", "未知指标")
    assert store.recall("alice") == "订单数"


# 验证首轮既没有历史也没有偏好时跳过改写模型，原问题去空白后直接进入业务入口并保存本轮。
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


# 验证追问时系统将历史、长期偏好和原问题传给改写模型，后端执行改写后的问题，而历史保留原话。
# 同时验证新会话没有旧会话历史但仍能读取相同用户的长期偏好。
def test_followup_and_preference_injected(stores, monkeypatch):
    history, preferences = stores
    history.append("alice", "a", lesson19.ConversationTurn("订单数是什么？", "订单数量"))
    preferences.remember("alice", "销售额")
    received = []

    class FakeResolver:
        # 记录模型所收到的用户 JSON 数据，并返回预设的结构化改写结果。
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


# 模拟业务图抛异常：应向上传播，短期历史保持空，不把失败请求伪装成成功问答。
def test_failed_turn_does_not_write_history(stores, monkeypatch):
    history, preferences = stores

    # 模拟第 18 课业务图执行异常，检查上层不会将失败轮次写入历史。
    def fail(*args, **kwargs):
        raise RuntimeError("graph failed")

    monkeypatch.setattr(lesson19, "run_hybrid", fail)
    with pytest.raises(RuntimeError):
        lesson19.run_memory_turn("问题", user_id="alice", session_id="a",
                                 history_store=history, preference_store=preferences)
    assert history.get("alice", "a") == ()


@pytest.mark.parametrize("raw", [{"query": " "}, {"query": 123}, {"query": "问题", "action": "sql"}])
# 参数化验证改写结果为空白、错误字段类型或额外 action 时会被拒绝，不进入业务图也不写历史。
def test_invalid_resolve_rejected(stores, monkeypatch, raw):
    history, preferences = stores
    preferences.remember("alice", "订单数")

    class FakeResolver:
        # 原样返回参数化的异常数据，用于验证编排层的结果校验。
        def invoke(self, messages):
            return raw

    monkeypatch.setattr(lesson19, "build_resolve_model", lambda: FakeResolver())
    monkeypatch.setattr(lesson19, "run_hybrid", lambda *a, **kw: pytest.fail("不得执行图"))
    with pytest.raises(ValueError):
        lesson19.run_memory_turn("问题", user_id="alice", session_id="a",
                                 history_store=history, preference_store=preferences)
    assert history.get("alice", "a") == ()


# 验证仅有空白的用户问题在编排入口被拒绝，避免无效模型请求。
def test_blank_input_rejected(stores):
    history, preferences = stores
    with pytest.raises(ValueError, match="不能为空"):
        lesson19.run_memory_turn(" ", user_id="alice", session_id="a",
                                 history_store=history, preference_store=preferences)


@pytest.mark.parametrize("value", [0, 21, True])
# 验证保留轮数的边界与类型校验：0、21、True 均不合法（bool 不应被当作整数轮数）。
def test_keep_turns_validation(value):
    with pytest.raises(ValueError):
        lesson19.SessionHistory(value)

# 集成场景：保留真实第 18 课 graph，仅替换改写和路由模型，验证记忆改写后进入指标查找分支、产生真实业务结果并追加历史。
def test_memory_turn_enters_real_hybrid_graph(stores, monkeypatch):
    from app import lesson18

    history, preferences = stores
    preferences.remember("alice", "订单数")

    class FakeResolver:
        # 模拟改写模型返回独立问题；下划线表示忽略输入参数。
        def invoke(self, _):
            return lesson19.ResolvedQuery(query="订单数的计算口径是什么？")

    # 模拟路由模型，固定选择第 18 课的 metric_lookup 分支，避免真实 LLM 调用。
    class FakeRouter:
        # 固定返回指标查询路由决策，使测试进入真实图的对应节点。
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
