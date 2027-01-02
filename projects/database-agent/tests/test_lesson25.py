"""Router/Supervisor 测试：只替换外部 LLM；指标工具与 MCP/SQLite 真实执行。"""
import asyncio

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from pydantic import ValidationError

from app import lesson25
from app.lesson11 import initialize_demo_db


class FixedRouter:
    def __init__(self, target):
        self.target = target

    async def ainvoke(self, messages):
        return lesson25.RouteDecision(agent=self.target)


class FixedModel:
    def __init__(self, target):
        self.target = target
        self.bound_tools = []
        self.routed = 0
        self.queries = []

    def with_structured_output(self, schema, **kwargs):
        assert schema is lesson25.RouteDecision
        assert kwargs == {"method": "json_schema", "strict": True}
        self.routed += 1
        return FixedRouter(self.target)

    def bind_tools(self, tools):
        self.bound_tools.append(tools)
        return self

    def invoke(self, messages):
        if len(messages) == 2:
            self.queries.append(messages[-1].content)
            return AIMessage(content="", tool_calls=[{
                "name": "lookup_metric_definition", "args": {"metric": "订单数"},
                "id": "metric_1", "type": "tool_call",
            }])
        assert isinstance(messages[-1], ToolMessage)
        return AIMessage(content="订单数是订单记录数量。")

    async def ainvoke(self, messages):
        if len(messages) == 2:
            self.queries.append(messages[-1].content)
            return AIMessage(content="", tool_calls=[{
                "name": "query_database", "args": {"sql": "SELECT COUNT(*) AS n FROM orders"},
                "id": "db_1", "type": "tool_call",
            }])
        assert isinstance(messages[-1], ToolMessage)
        return AIMessage(content="已根据工具结果处理。")


def test_metric_route_real_catalog(tmp_path):
    model = FixedModel("metric")
    result = asyncio.run(lesson25.run_supervisor(model, "订单数是什么意思？", tmp_path / "absent.db"))
    assert result.agent == "metric" and result.status == "completed"
    assert result.tool_results[0]["metric"] == "订单数"
    assert {tool.name for tool in model.bound_tools[0]} == {"lookup_metric_definition", "search_metric_catalog"}
    assert model.routed == 1 and model.queries == ["订单数是什么意思？"]
    assert len(model.bound_tools) == 1


@pytest.mark.parametrize("approved, status", [(True, "completed"), (False, "failed")])
def test_database_route_real_mcp(tmp_path, approved, status):
    db = tmp_path / "demo.db"
    initialize_demo_db(db)
    sqls = []

    def confirm(sql):
        sqls.append(sql)
        return approved

    model = FixedModel("database")
    result = asyncio.run(lesson25.run_supervisor(model, "一共有多少订单？", db, confirm))
    assert result.agent == "database" and result.status == status
    assert len(model.bound_tools) == 1
    assert model.bound_tools[0][0]["function"]["name"] == "query_database"
    assert sqls == ["SELECT COUNT(*) AS n FROM orders"]
    if approved:
        assert result.tool_results[0]["rows"] == [{"n": 5}]
    else:
        assert result.tool_results[0]["error"] == "human_rejected"


def test_clarify_does_not_delegate():
    model = FixedModel("clarify")
    result = asyncio.run(lesson25.run_supervisor(model, "删除所有订单"))
    assert result.status == "needs_clarification"
    assert result.agent == "clarify" and result.tool_results == []
    assert model.bound_tools == []


def test_invalid_route_and_empty_request_do_not_delegate():
    model = FixedModel("unlisted")
    with pytest.raises(ValidationError):
        asyncio.run(lesson25.run_supervisor(model, "查询"))
    assert model.bound_tools == []
    with pytest.raises(ValueError):
        asyncio.run(lesson25.run_supervisor(model, "   "))
    assert model.routed == 1


def test_subagent_failure_does_not_switch(monkeypatch):
    def fail(*args):
        raise RuntimeError("private detail")

    monkeypatch.setattr(lesson25, "run_metric_agent", fail)
    model = FixedModel("metric")
    result = asyncio.run(lesson25.run_supervisor(model, "订单数定义"))
    assert result.agent == "metric" and result.status == "failed"
    assert "private detail" not in result.answer
    assert model.bound_tools == []


def test_metric_requires_tool_evidence():
    class NoToolModel(FixedModel):
        def invoke(self, messages):
            return AIMessage(content="看似正确的回答，但没有查询。")

    result = asyncio.run(lesson25.run_supervisor(NoToolModel("metric"), "订单数定义"))
    assert result.status == "failed" and result.tool_results == []
