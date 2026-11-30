import json

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from pydantic import ValidationError

from app.lesson08 import (
    DEFAULT_TOOLS,
    MetricLookupInput,
    execute_tool_calls,
    get_tool_schemas,
    lookup_metric_definition,
    run_tool_definition_demo,
    search_metric_catalog,
)


def test_tools_use_explicit_pydantic_argument_schemas():
    assert lookup_metric_definition.args_schema is MetricLookupInput
    schemas = get_tool_schemas()

    lookup_schema = schemas["lookup_metric_definition"]
    assert "metric" in lookup_schema["required"]
    assert lookup_schema["properties"]["metric"]["type"] == "string"
    assert "订单数" in lookup_schema["properties"]["metric"]["description"]

    search_schema = schemas["search_metric_catalog"]
    assert "keyword" in search_schema["required"]


def test_lookup_metric_definition_returns_metric_metadata():
    raw_result = lookup_metric_definition.invoke({"metric": "订单数"})
    result = json.loads(raw_result)

    assert result["ok"] is True
    assert result["metric"] == "订单数"
    assert result["calculation"] == "COUNT(orders.id)"
    assert result["source_table"] == "orders"


def test_lookup_metric_definition_normalizes_alias():
    result = json.loads(
        lookup_metric_definition.invoke({"metric": "订单数量"})
    )

    assert result["ok"] is True
    assert result["metric"] == "订单数"


def test_lookup_metric_definition_returns_business_error_for_unknown_metric():
    result = json.loads(
        lookup_metric_definition.invoke({"metric": "用户满意度"})
    )

    assert result["ok"] is False
    assert result["error"] == "unsupported_metric"
    assert "订单数" in result["available_metrics"]


def test_search_metric_catalog_returns_matching_metrics():
    result = json.loads(search_metric_catalog.invoke({"keyword": "订单"}))

    assert result["ok"] is True
    assert result["count"] == 1
    assert result["items"][0]["metric"] == "订单数"


def test_search_metric_catalog_returns_empty_items_when_no_match():
    result = json.loads(search_metric_catalog.invoke({"keyword": "不存在的指标"}))

    assert result["ok"] is True
    assert result["count"] == 0
    assert result["items"] == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"metric": 123},
        {"metric": "   "},
        {"metric": "订单数", "unexpected": "extra"},
    ],
)
def test_lookup_tool_rejects_missing_wrong_blank_or_extra_arguments(payload):
    with pytest.raises(ValidationError):
        lookup_metric_definition.invoke(payload)


def _ai_message(*tool_calls):
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": name,
                "args": args,
                "id": call_id,
                "type": "tool_call",
            }
            for name, args, call_id in tool_calls
        ],
    )


def test_execute_tool_calls_returns_tool_messages_with_matching_call_ids():
    ai_message = _ai_message(
        ("lookup_metric_definition", {"metric": "订单数"}, "call_lookup_001"),
        ("search_metric_catalog", {"keyword": "销售"}, "call_search_002"),
    )

    tool_messages = execute_tool_calls(ai_message)

    assert len(tool_messages) == 2
    assert all(isinstance(message, ToolMessage) for message in tool_messages)
    assert [message.tool_call_id for message in tool_messages] == [
        "call_lookup_001",
        "call_search_002",
    ]
    assert [message.name for message in tool_messages] == [
        "lookup_metric_definition",
        "search_metric_catalog",
    ]


def test_execute_tool_calls_converts_invalid_arguments_to_tool_message():
    ai_message = _ai_message(
        ("lookup_metric_definition", {"metric": 123}, "call_invalid_001")
    )

    tool_message = execute_tool_calls(ai_message)[0]
    result = json.loads(tool_message.content)

    assert result["ok"] is False
    assert result["error"] == "invalid_arguments"
    assert tool_message.tool_call_id == "call_invalid_001"


def test_execute_tool_calls_rejects_unknown_tool_name():
    ai_message = _ai_message(("delete_all_orders", {}, "call_unknown_001"))

    tool_message = execute_tool_calls(ai_message)[0]
    result = json.loads(tool_message.content)

    assert result["error"] == "unknown_tool"
    assert tool_message.tool_call_id == "call_unknown_001"


@tool
def failing_metric_tool(metric: str) -> str:
    """用于测试工具执行异常的故障工具。"""
    raise RuntimeError("internal-db-secret-must-not-leak")


def test_execute_tool_calls_sanitizes_tool_execution_failure():
    ai_message = _ai_message(
        ("failing_metric_tool", {"metric": "订单数"}, "call_failure_001")
    )

    tool_messages = execute_tool_calls(
        ai_message,
        {"failing_metric_tool": failing_metric_tool},
    )
    result = json.loads(tool_messages[0].content)

    assert result["ok"] is False
    assert result["error"] == "tool_execution_failed"
    assert "internal-db-secret" not in tool_messages[0].content
    assert tool_messages[0].tool_call_id == "call_failure_001"


class FakeModel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.bound_tool_names = []
        self.invocations = []

    def bind_tools(self, tools):
        self.bound_tool_names = [selected_tool.name for selected_tool in tools]
        return self

    def invoke(self, messages):
        self.invocations.append(list(messages))
        return self.responses.pop(0)


def test_run_tool_definition_demo_binds_two_tools_and_returns_tool_results_to_model():
    first_response = _ai_message(
        ("lookup_metric_definition", {"metric": "订单数"}, "call_demo_001"),
        ("search_metric_catalog", {"keyword": "销售"}, "call_demo_002"),
    )
    final_response = AIMessage(content="订单数是符合条件的订单记录数量。")
    model = FakeModel([first_response, final_response])

    result = run_tool_definition_demo(model, "订单数是什么？")

    assert model.bound_tool_names == [selected_tool.name for selected_tool in DEFAULT_TOOLS]
    assert len(model.bound_tool_names) == 2
    assert len(model.invocations) == 2
    assert result.initial_message is first_response
    assert len(result.tool_messages) == 2
    assert all(isinstance(message, ToolMessage) for message in model.invocations[1][-2:])
    assert result.answer == "订单数是符合条件的订单记录数量。"


def test_run_tool_definition_demo_accepts_direct_model_answer_without_tool_call():
    direct_response = AIMessage(content="这是一个无需工具的概念问题。")
    model = FakeModel([direct_response])

    result = run_tool_definition_demo(model, "什么是数据库？")

    assert len(model.invocations) == 1
    assert result.tool_messages == ()
    assert result.final_message is direct_response
    assert result.answer == "这是一个无需工具的概念问题。"


def test_run_tool_definition_demo_rejects_empty_question():
    model = FakeModel([])

    with pytest.raises(ValueError, match="用户输入不能为空"):
        run_tool_definition_demo(model, "   ")

    assert model.invocations == []
