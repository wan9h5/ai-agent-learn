"""Mock model calls; exercise the real memory store and orchestration."""
import json

import pytest

from app import lesson19_advanced as lesson
from app.lesson06 import OutputContractError
from app.lesson19 import ResolvedQuery, SessionHistory
from app.lesson19_memory_store import SemanticMemoryStore


# 提供符合 MemoryEmbeddings 协议的确定性假服务，文档和查询均生成相同方向向量，以便隔离外部依赖。
class FakeEmbeddings:
    model = "fake"

    # 对每条文档生成 [1, 0]，模拟真实接口返回与输入文本数量对应的向量列表。
    def embed_documents(self, texts):
        return [[1.0, 0.0] for _ in texts]

    # 生成固定查询向量 [1, 0]，与假文档向量的相似度恒为 1。
    def embed_query(self, text):
        return [1.0, 0.0]


# 模拟 LLM 结构化调用：保存预设输出及调用记录，既能返回合法结构，也能模拟异常数据。
class FakeModel:
    # 接收预设的模型输出，创建空的调用记录列表。
    def __init__(self, output):
        self.output = output
        self.calls = []

    # 记录收到的消息列表以检查提示词数据来源，然后返回预设结果，不调用真实模型。
    def invoke(self, messages):
        self.calls.append(messages)
        return self.output


# 构造一份可复用的模型候选响应：用户原文“我关注营收”提供文本证据，预期指标别名被转换为“销售额”。
def candidate():
    return lesson.ExtractedMemories(memories=[
        lesson.MemoryCandidate(key="preference.metric", content="营收",
                               evidence="我关注营收", replace_existing=False)
    ])


# 验证抽取模型收到的确实是用户原文，且后端校验原文证据后规范化指标别名。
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
# 参数化传入不支持的槽位、内容不在证据、证据不在原文及内容类型非法的响应，均应拒绝。
def test_reject_bad_extraction(monkeypatch, payload):
    # Valid schema instances exercise business checks; a bad type is rejected at the model boundary.
    for item in payload["memories"]:
        item["replace_existing"] = False
    if isinstance(payload["memories"][0]["content"], str):
        payload = lesson.ExtractedMemories.model_validate(payload)
    monkeypatch.setattr(lesson, "build_extract_model", lambda: FakeModel(payload))
    with pytest.raises(ValueError):
        lesson.extract_memory_candidates("我关注营收")


# 验证没有候选时学习函数返回空列表，且真实 SQLite 中没有插入记忆。
def test_empty_extraction_does_not_write(monkeypatch, tmp_path):
    monkeypatch.setattr(lesson, "build_extract_model", lambda: FakeModel(lesson.ExtractedMemories(memories=[])))
    store = SemanticMemoryStore(tmp_path / "memory.db")
    assert lesson.learn_from_text("订单数是什么？", user_id="alice", store=store,
                                  embeddings=FakeEmbeddings()) == []
    assert store.list("alice") == []


# 验证精确槽位和语义召回命中同一条记忆时仅注入一次，且不注入其他用户的记忆。
# 同时检查改写查询交给业务图，原问题保存为历史，默认关闭自动提取。
def test_exact_and_semantic_memory_injected_once(monkeypatch, tmp_path):
    store = SemanticMemoryStore(tmp_path / "memory.db")
    embeddings = FakeEmbeddings()
    store.put("alice", "preference.metric", "销售额", embeddings)
    store.put("bob", "preference.metric", "订单数", embeddings)
    resolver = FakeModel(ResolvedQuery(query="销售额的计算口径是什么？"))
    monkeypatch.setattr(lesson, "build_resolve_model", lambda: resolver)
    monkeypatch.setattr(lesson, "build_extract_model", lambda: pytest.fail("默认不提取"))
    calls = []

    # 模拟业务图入口，记录收到的改写问题；返回带 answer/status 的最小 state。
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


# 验证开启 auto_remember 后，在业务图返回有效回答时提取用户原文并写入长期记忆，返回 created 状态。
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


# 业务图抛出异常时不应自动提取或写入短期历史；验证长期记忆和历史均为空。
def test_graph_failure_does_not_extract_or_append(monkeypatch, tmp_path):
    store = SemanticMemoryStore(tmp_path / "memory.db")
    history = SessionHistory()
    monkeypatch.setattr(lesson, "build_extract_model", lambda: pytest.fail("不得提取"))

    # 模拟业务图在产生有效回答前失败，以检查记忆副作用不会发生。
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


# 验证回答成功但自动提取结果非法时，保留回答、短期历史和警告，不生成错误的长期记忆。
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


def test_extraction_model_error_shows_public_message(monkeypatch, tmp_path):
    def fail_model(messages):
        raise OutputContractError("供应商返回的原始错误")

    model = FakeModel(None)
    monkeypatch.setattr(model, "invoke", fail_model)
    monkeypatch.setattr(lesson, "build_extract_model", lambda: model)
    monkeypatch.setattr(lesson, "run_hybrid", lambda *a, **k: {"answer": "回答"})
    store = SemanticMemoryStore(tmp_path / "memory.db")

    result = lesson.run_advanced_memory_turn(
        "我关注营收", user_id="alice", session_id="a", history_store=SessionHistory(),
        memory_store=store, embeddings=FakeEmbeddings(), auto_remember=True,
    )

    assert result.answer == "回答"
    assert result.learning_warning == "本轮回答成功，长期记忆提取失败。模型返回的数据未通过结构化输出校验。"
    assert store.list("alice") == []


def test_natural_correction_updates_existing_memory(monkeypatch, tmp_path):
    store = SemanticMemoryStore(tmp_path / "memory.db")
    embeddings = FakeEmbeddings()
    store.put("alice", "profile.occupation", "前端工程师", embeddings)
    original = "我之前是前端工程师，现在转做AI工程师了"
    candidate = lesson.MemoryCandidate(key="profile.occupation", content="AI工程师",
                                     evidence=original, replace_existing=True)
    monkeypatch.setattr(lesson, "build_extract_model",
                        lambda: FakeModel(lesson.ExtractedMemories(memories=[candidate])))
    monkeypatch.setattr(lesson, "build_resolve_model",
                        lambda: FakeModel(ResolvedQuery(query=original)))
    monkeypatch.setattr(lesson, "run_hybrid", lambda *a, **k: {"answer": "已了解"})
    turn = lesson.run_advanced_memory_turn(
        original, user_id="alice", session_id="test", history_store=SessionHistory(),
        memory_store=store, embeddings=embeddings, auto_remember=True,
    )
    assert turn.learned[0].status == "updated"
    assert store.get("alice", "profile.occupation").content == "AI工程师"


def test_plain_conflicting_statement_does_not_overwrite(monkeypatch, tmp_path):
    store = SemanticMemoryStore(tmp_path / "memory.db")
    embeddings = FakeEmbeddings()
    store.put("alice", "preference.metric", "订单数", embeddings)
    monkeypatch.setattr(lesson, "build_extract_model", lambda: FakeModel(candidate()))
    outcomes = lesson.learn_from_text("我关注营收", user_id="alice", store=store,
                                     embeddings=embeddings)
    assert outcomes[0].status == "conflict"
    assert store.get("alice", "preference.metric").content == "订单数"


def test_memory_accepts_metric_outside_tool_catalog(monkeypatch):
    item = lesson.MemoryCandidate(key="preference.metric", content="复购率",
                                  evidence="我关注复购率", replace_existing=False)
    monkeypatch.setattr(lesson, "build_extract_model",
                        lambda: FakeModel(lesson.ExtractedMemories(memories=[item])))
    assert lesson.extract_memory_candidates("我关注复购率")[0].content == "复购率"
