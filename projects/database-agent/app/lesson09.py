"""S3-03: build a bounded Agent loop with LangChain Core tool calling."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import BaseTool
from pydantic import ValidationError

from app.lesson06 import ModelConfigurationError, build_chat_model
from app.lesson08 import (
    DEFAULT_TOOLS,
    SYSTEM_PROMPT,
    execute_tool_calls,
    get_tool_schemas,
    lookup_metric_definition,
    search_metric_catalog,
)


AGENT_SYSTEM_PROMPT = f"""{SYSTEM_PROMPT}

Agent 执行规则：
1. 先判断用户问题是否需要工具。
2. 需要时可以调用一个或多个已提供工具。
3. 阅读全部 ToolMessage 结果后，再判断是否需要下一轮工具调用。
4. 如果已有信息足以回答，直接用中文回答。
5. 不得声称执行了没有出现在工具结果中的操作。
6. 如果工具返回业务错误，应解释错误，不要编造成功结果。
"""


@dataclass(frozen=True)
class AgentIteration:
    """One model decision round and the tool results produced in that round."""

    index: int
    ai_message: AIMessage
    tool_messages: tuple[ToolMessage, ...]


@dataclass(frozen=True)
class AgentRunResult:
    """Observable result of one bounded Agent execution."""

    messages: tuple[BaseMessage, ...]
    iterations: tuple[AgentIteration, ...]
    final_message: AIMessage | None
    stop_reason: Literal["completed", "max_tool_iterations"]
    max_tool_iterations: int

    @property
    def tool_round_count(self) -> int:
        """Count model responses that requested at least one tool."""
        return sum(bool(step.ai_message.tool_calls) for step in self.iterations)

    @property
    def tool_call_count(self) -> int:
        """Count individual tool requests, including parallel requests in one round."""
        return sum(len(step.ai_message.tool_calls) for step in self.iterations)

    @property
    def tool_messages(self) -> tuple[ToolMessage, ...]:
        return tuple(
            tool_message
            for step in self.iterations
            for tool_message in step.tool_messages
        )

    @property
    def answer(self) -> str:
        if self.final_message is None:
            return ""
        return _message_text(self.final_message)


def _message_text(message: AIMessage) -> str:
    """Extract readable text from common LangChain message content shapes."""
    content = message.content
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "".join(parts)

    return ""


def _validate_max_tool_iterations(value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("max_tool_iterations 必须是正整数。")
    if value < 1:
        raise ValueError("max_tool_iterations 至少为 1。")


def run_agent_loop(
    model: Any,
    question: str,
    *,
    max_tool_iterations: int = 5,
    tools: Sequence[BaseTool] = DEFAULT_TOOLS,
    system_prompt: str = AGENT_SYSTEM_PROMPT,
) -> AgentRunResult:
    """Run a model -> tools -> model loop with a hard tool-round limit.

    max_tool_iterations counts rounds in which the model requests tools.
    A single AIMessage may request multiple tools; those calls belong to one
    round. If the limit is reached, one final unbound model call may summarize
    the available results, but it cannot execute another tool.
    """
    if not isinstance(question, str) or not question.strip():
        raise ValueError("用户输入不能为空。")
    if not isinstance(system_prompt, str) or not system_prompt.strip():
        raise ValueError("system_prompt 必须是非空字符串。")
    _validate_max_tool_iterations(max_tool_iterations)

    selected_tools = tuple(tools)
    if not selected_tools:
        raise ValueError("至少需要提供一个可用工具。")
    if any(not isinstance(selected_tool, BaseTool) for selected_tool in selected_tools):
        raise TypeError("tools 中的每一项都必须是 LangChain BaseTool。")

    tool_names = [selected_tool.name for selected_tool in selected_tools]
    if len(tool_names) != len(set(tool_names)):
        raise ValueError("工具名称不能重复。")

    # The model sees tool definitions; the application keeps the executable allowlist.
    tool_registry = {
        selected_tool.name: selected_tool for selected_tool in selected_tools
    }
    model_with_tools = model.bind_tools(list(selected_tools))

    messages: list[BaseMessage] = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=question.strip()),
    ]
    iterations: list[AgentIteration] = []

    for decision_index in range(1, max_tool_iterations + 1):
        ai_message = model_with_tools.invoke(messages)
        if not isinstance(ai_message, AIMessage):
            raise TypeError("模型调用没有返回 AIMessage。")

        messages.append(ai_message)

        # No tool request means the model has completed the task.
        if not ai_message.tool_calls:
            iterations.append(
                AgentIteration(
                    index=decision_index,
                    ai_message=ai_message,
                    tool_messages=(),
                )
            )
            return AgentRunResult(
                messages=tuple(messages),
                iterations=tuple(iterations),
                final_message=ai_message,
                stop_reason="completed",
                max_tool_iterations=max_tool_iterations,
            )

        # Every tool request is checked against the application-owned registry.
        # execute_tool_calls also validates args and converts tool errors to ToolMessage.
        tool_messages = tuple(
            execute_tool_calls(ai_message, tool_registry=tool_registry)
        )
        messages.extend(tool_messages)
        iterations.append(
            AgentIteration(
                index=decision_index,
                ai_message=ai_message,
                tool_messages=tool_messages,
            )
        )

    # The tool-round limit has been reached. Do not bind tools for this final
    # synthesis call, so the model can explain current results but cannot loop again.
    messages[0] = SystemMessage(
        content=(
            system_prompt
            + "\n\n当前任务已达到最大工具调用轮次。你现在不能再调用任何工具。"
            "请只根据已经获得的工具结果和已有上下文给出当前能够得出的结论，"
            "并明确说明仍然无法确认的部分。"
        )
    )
    final_message = model.invoke(messages)
    if not isinstance(final_message, AIMessage):
        raise TypeError("达到最大工具调用轮次后，模型没有返回 AIMessage。")

    # An unbound model should not return tool calls. Fail closed if a provider
    # nevertheless returns one: never execute a request outside the bounded loop.
    if final_message.tool_calls:
        final_message = None
    else:
        messages.append(final_message)

    return AgentRunResult(
        messages=tuple(messages),
        iterations=tuple(iterations),
        final_message=final_message,
        stop_reason="max_tool_iterations",
        max_tool_iterations=max_tool_iterations,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="S3-03：使用 LangChain Core 构建有最大轮次限制的 Agent"
    )
    parser.add_argument(
        "mode",
        choices=["schema", "lookup", "search", "ask"],
        help="schema 查看参数；lookup/search 离线执行工具；ask 运行 Agent",
    )
    parser.add_argument(
        "value",
        nargs="?",
        help="lookup/search 的指标或关键词；ask 的自然语言问题",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=5,
        help="最多允许模型请求工具的轮数，默认 5；每轮可包含多个工具调用",
    )
    args = parser.parse_args(argv)

    if args.mode == "schema":
        if args.value is not None:
            parser.error("schema 模式不需要第二个参数。")
        print(json.dumps(get_tool_schemas(), ensure_ascii=False, indent=2))
        return 0

    if not args.value or not args.value.strip():
        parser.error(f"{args.mode} 模式必须提供非空参数。")

    try:
        if args.mode == "lookup":
            print(lookup_metric_definition.invoke({"metric": args.value}))
            return 0

        if args.mode == "search":
            print(search_metric_catalog.invoke({"keyword": args.value}))
            return 0

        result = run_agent_loop(
            build_chat_model(),
            args.value,
            max_tool_iterations=args.max_iterations,
        )

        for step in result.iterations:
            print(f"========== Agent iteration {step.index} ==========")
            if step.ai_message.tool_calls:
                print("Model tool calls:")
                print(
                    json.dumps(
                        step.ai_message.tool_calls,
                        ensure_ascii=False,
                        indent=2,
                        default=str,
                    )
                )
                print("Tool messages:")
                for tool_message in step.tool_messages:
                    print(
                        json.dumps(
                            {
                                "name": tool_message.name,
                                "tool_call_id": tool_message.tool_call_id,
                                "content": tool_message.content,
                            },
                            ensure_ascii=False,
                            indent=2,
                        )
                    )
            else:
                print("模型没有继续请求工具。")

        if result.stop_reason == "max_tool_iterations":
            print(
                f"已达到最大工具调用轮次（{result.max_tool_iterations}），"
                "Agent 已停止继续调用工具。"
            )

        print("========== Final answer ==========")
        if result.final_message is None:
            print("模型没有生成最终回答；请检查工具结果或适当提高最大轮次。")
            return 3

        print(result.answer)
        return 0
    except ModelConfigurationError as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 1
    except ValidationError as exc:
        print(
            json.dumps(
                {
                    "error": "invalid_arguments",
                    "message": "输入未通过参数校验。",
                    "details": exc.errors(include_input=False),
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2
    except ValueError as exc:
        print(f"输入或执行参数错误：{exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(
            f"执行失败（{type(exc).__name__}），请检查模型配置、网络和服务状态。",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
