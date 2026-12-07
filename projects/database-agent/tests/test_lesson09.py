import pytest
from langchain_core.messages import AIMessage, ToolMessage

from app.lesson08 import DEFAULT_TOOLS
from app.lesson09 import run_agent_loop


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


class FakeBoundModel:
    def __init__(self, owner):
        self.owner = owner

    def invoke(self, messages):
        self.owner.bound_invocations.append(list(messages))
        if not self.owner.bound_responses:
            raise AssertionError("没有预设下一次模型响应。")
        return self.owner.bound_responses.pop(0)


class FakeModel:
    """Separate tool-bound decisions from the final unbound synthesis call."""

    def __init__(self, responses, finalization_response=None):
        self.bound_responses = list(responses)
        self.finalization_response = finalization_response
        self.bound_tool_names = []
        self.bound_invocations = []
        self.finalization_invocations = []

    def bind_tools(self, tools):
        self.bound_tool_names = [selected_tool.name for selected_tool in tools]
        return FakeBoundModel(self)

    def invoke(self, messages):
        self.finalization_invocations.append(list(messages))
        return self.finalization_response


def test_agent_repeats_tool_calls_until_model_returns_final_answer():
    first_response = _ai_message(
        ("lookup_metric_definition", {"metric": "订单数"}, "call_lookup_001")
    )
    second_response = _ai_message(
        ("search_metric_catalog", {"keyword": "销售"}, "call_search_002")
    )
    final_response = AIMessage(content="订单数是符合条件的订单记录数量。")
    model = FakeModel([first_response, second_response, final_response])

    result = run_agent_loop(model, "先解释订单数，再查找销售相关指标。")

    assert model.bound_tool_names == [tool.name for tool in DEFAULT_TOOLS]
    assert len(model.bound_invocations) == 3
    assert model.finalization_invocations == []
    assert result.stop_reason == "completed"
    assert result.final_message is final_response
    assert result.answer == "订单数是符合条件的订单记录数量。"
    assert result.tool_round_count == 2
    assert result.tool_call_count == 2
    assert len(result.tool_messages) == 2

    second_history = model.bound_invocations[1]
    assert second_history[-2] is first_response
    assert isinstance(second_history[-1], ToolMessage)
    assert second_history[-1].tool_call_id == "call_lookup_001"

    third_history = model.bound_invocations[2]
    assert third_history[-4] is first_response
    assert isinstance(third_history[-3], ToolMessage)
    assert third_history[-2] is second_response
    assert isinstance(third_history[-1], ToolMessage)
    assert third_history[-1].tool_call_id == "call_search_002"


def test_agent_executes_multiple_tool_calls_in_one_iteration():
    tool_response = _ai_message(
        ("lookup_metric_definition", {"metric": "订单数"}, "call_lookup_010"),
        ("search_metric_catalog", {"keyword": "销售"}, "call_search_020"),
    )
    final_response = AIMessage(content="已读取两个工具的结果。")
    model = FakeModel([tool_response, final_response])

    result = run_agent_loop(model, "查询订单数定义，并搜索销售指标。")

    assert result.stop_reason == "completed"
    assert result.tool_round_count == 1
    assert result.tool_call_count == 2
    assert [item.tool_call_id for item in result.tool_messages] == [
        "call_lookup_010",
        "call_search_020",
    ]
    assert len(model.bound_invocations) == 2


def test_agent_finishes_without_calling_a_tool_when_model_answers_directly():
    final_response = AIMessage(content="这是一个不需要查询工具的概念问题。")
    model = FakeModel([final_response])

    result = run_agent_loop(model, "什么是数据库？")

    assert result.stop_reason == "completed"
    assert result.final_message is final_response
    assert result.tool_messages == ()
    assert result.tool_call_count == 0
    assert len(model.bound_invocations) == 1
    assert model.finalization_invocations == []


def test_agent_stops_after_max_tool_iterations_and_summarizes_without_tools():
    first_response = _ai_message(
        ("lookup_metric_definition", {"metric": "订单数"}, "call_limit_001")
    )
    second_response = _ai_message(
        ("search_metric_catalog", {"keyword": "销售"}, "call_limit_002")
    )
    final_response = AIMessage(content="已根据当前两轮工具结果整理结论。")
    model = FakeModel(
        [first_response, second_response],
        finalization_response=final_response,
    )

    result = run_agent_loop(
        model,
        "查找订单数和销售相关指标。",
        max_tool_iterations=2,
    )

    assert result.stop_reason == "max_tool_iterations"
    assert result.final_message is final_response
    assert result.answer == "已根据当前两轮工具结果整理结论。"
    assert result.tool_round_count == 2
    assert len(model.bound_invocations) == 2
    assert len(model.finalization_invocations) == 1

    finalization_history = model.finalization_invocations[0]
    assert "不能再调用任何工具" in finalization_history[0].content
    assert isinstance(finalization_history[-1], ToolMessage)
    assert finalization_history[-1].tool_call_id == "call_limit_002"


def test_agent_does_not_execute_tool_calls_from_unbound_finalization_response():
    tool_response = _ai_message(
        ("lookup_metric_definition", {"metric": "订单数"}, "call_limit_010")
    )
    unexpected_tool_request = _ai_message(
        ("search_metric_catalog", {"keyword": "销售"}, "call_unbound_020")
    )
    model = FakeModel(
        [tool_response],
        finalization_response=unexpected_tool_request,
    )

    result = run_agent_loop(model, "查询订单数。", max_tool_iterations=1)

    assert result.stop_reason == "max_tool_iterations"
    assert result.final_message is None
    assert len(model.bound_invocations) == 1
    assert len(model.finalization_invocations) == 1
    assert len(result.tool_messages) == 1


def test_agent_returns_tool_error_to_model_and_can_still_finish():
    unknown_tool_request = _ai_message(
        ("unregistered_tool", {}, "call_unknown_001")
    )
    final_response = AIMessage(content="该工具不在应用程序授权列表中。")
    model = FakeModel([unknown_tool_request, final_response])

    result = run_agent_loop(model, "尝试一个未知工具。")

    assert result.stop_reason == "completed"
    assert "unknown_tool" in result.tool_messages[0].content
    assert result.answer == "该工具不在应用程序授权列表中。"
    assert len(model.bound_invocations) == 2


@pytest.mark.parametrize("max_iterations", [0, -1, True, 1.5, "2"])
def test_agent_rejects_invalid_max_tool_iterations(max_iterations):
    model = FakeModel([])

    with pytest.raises(ValueError, match="max_tool_iterations"):
        run_agent_loop(
            model,
            "查询订单数。",
            max_tool_iterations=max_iterations,
        )

    assert model.bound_invocations == []
    assert model.finalization_invocations == []


def test_agent_rejects_empty_question_before_calling_model():
    model = FakeModel([])

    with pytest.raises(ValueError, match="用户输入不能为空"):
        run_agent_loop(model, "   ")

    assert model.bound_invocations == []


def test_agent_requires_at_least_one_tool():
    model = FakeModel([])

    with pytest.raises(ValueError, match="至少需要提供一个可用工具"):
        run_agent_loop(model, "查询订单数。", tools=())

    assert model.bound_invocations == []


def test_agent_rejects_non_ai_model_response():
    model = FakeModel([{"unexpected": "payload"}])

    with pytest.raises(TypeError, match="AIMessage"):
        run_agent_loop(model, "查询订单数。")


def test_agent_uses_custom_system_prompt_for_tool_decisions():
    tool_response = _ai_message(
        ("lookup_metric_definition", {"metric": "订单数"}, "call_custom_prompt_001")
    )
    final_response = AIMessage(content="已根据工具结果回答。")
    model = FakeModel([tool_response, final_response])
    custom_prompt = "你是数据库结构助手，只能根据工具结果回答。"

    result = run_agent_loop(
        model,
        "查询数据库结构。",
        system_prompt=custom_prompt,
    )

    assert result.answer == "已根据工具结果回答。"
    assert model.bound_invocations[0][0].content == custom_prompt
    assert model.bound_invocations[1][0].content == custom_prompt


def test_agent_rejects_empty_system_prompt():
    model = FakeModel([])

    with pytest.raises(ValueError, match="system_prompt"):
        run_agent_loop(model, "查询订单数。", system_prompt="   ")

    assert model.bound_invocations == []
