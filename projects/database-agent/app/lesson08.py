"""S3-02: tool definitions, explicit argument schemas, and tool results."""

import argparse
import json
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.lesson06 import ModelConfigurationError, build_chat_model


SYSTEM_PROMPT = """你是一个严谨的业务指标助手。
当用户询问某个指标的定义、计算口径或来源表时，使用 lookup_metric_definition。
当用户想知道有哪些指标，或需要按关键词查找指标时，使用 search_metric_catalog。
工具只读取项目内置的指标元数据，不连接数据库、不执行 SQL，也不返回真实业务统计值。
读取工具结果后，用中文解释；不要把指标定义误说成真实查询结果。
"""


class MetricLookupInput(BaseModel):
    """Explicit input contract for looking up one metric."""

    model_config = ConfigDict(extra="forbid", strict=True)

    metric: str = Field(
        min_length=1,
        description="要查询定义的指标名称，例如订单数、销售额；支持常见别名。",
    )

    @field_validator("metric")
    @classmethod
    def metric_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("metric 不能是空字符串或纯空白字符。")
        return cleaned


class MetricSearchInput(BaseModel):
    """Explicit input contract for searching the metric catalog."""

    model_config = ConfigDict(extra="forbid", strict=True)

    keyword: str = Field(
        min_length=1,
        description="用于搜索指标名称、别名或说明的关键词，例如订单、收入。",
    )

    @field_validator("keyword")
    @classmethod
    def keyword_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("keyword 不能是空字符串或纯空白字符。")
        return cleaned


METRIC_CATALOG: dict[str, dict[str, str]] = {
    "订单数": {
        "description": "符合筛选条件的订单记录数量。",
        "calculation": "COUNT(orders.id)",
        "source_table": "orders",
    },
    "销售额": {
        "description": "符合筛选条件的订单金额总和。",
        "calculation": "SUM(orders.amount)",
        "source_table": "orders",
    },
    "客单价": {
        "description": "符合筛选条件的订单平均金额。",
        "calculation": "AVG(orders.amount)",
        "source_table": "orders",
    },
}

METRIC_ALIASES: dict[str, str] = {
    "订单数量": "订单数",
    "订单总数": "订单数",
    "营收": "销售额",
    "销售收入": "销售额",
    "平均订单金额": "客单价",
}


def _json_text(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


@tool(args_schema=MetricLookupInput)
def lookup_metric_definition(metric: str) -> str:
    """查询一个业务指标的定义、计算口径和来源表。适用于用户询问某个指标是什么意思。"""
    normalized_metric = METRIC_ALIASES.get(metric, metric)
    definition = METRIC_CATALOG.get(normalized_metric)

    if definition is None:
        return _json_text(
            {
                "ok": False,
                "error": "unsupported_metric",
                "message": "当前指标目录中没有该指标。",
                "available_metrics": list(METRIC_CATALOG),
            }
        )

    return _json_text(
        {
            "ok": True,
            "metric": normalized_metric,
            **definition,
        }
    )


@tool(args_schema=MetricSearchInput)
def search_metric_catalog(keyword: str) -> str:
    """按关键词搜索可用业务指标。适用于用户询问有哪些指标或想查找某类指标。"""
    normalized_keyword = keyword.casefold()
    matches: list[dict[str, str]] = []

    # Prefer a direct metric-name match. Otherwise, search aliases and
    # descriptions so broad descriptive terms can still discover metrics.
    name_matches = [
        metric
        for metric in METRIC_CATALOG
        if normalized_keyword in metric.casefold()
    ]

    if name_matches:
        selected_metrics = name_matches
    else:
        selected_metrics = []
        for metric, definition in METRIC_CATALOG.items():
            aliases = [
                alias
                for alias, canonical_name in METRIC_ALIASES.items()
                if canonical_name == metric
            ]
            searchable_text = " ".join(
                [definition["description"], *aliases]
            ).casefold()

            if normalized_keyword in searchable_text:
                selected_metrics.append(metric)

    for metric in selected_metrics:
        matches.append(
            {
                "metric": metric,
                "description": METRIC_CATALOG[metric]["description"],
            }
        )

    return _json_text(
        {
            "ok": True,
            "keyword": keyword,
            "count": len(matches),
            "items": matches,
        }
    )


DEFAULT_TOOLS: tuple[BaseTool, ...] = (
    lookup_metric_definition,
    search_metric_catalog,
)

DEFAULT_TOOL_REGISTRY: dict[str, BaseTool] = {
    selected_tool.name: selected_tool for selected_tool in DEFAULT_TOOLS
}


@dataclass(frozen=True)
class ToolDemoResult:
    """One tool-calling round; the repeated Agent loop belongs to S3-03."""

    initial_message: AIMessage
    tool_messages: tuple[ToolMessage, ...]
    final_message: AIMessage

    @property
    def answer(self) -> str:
        content = self.final_message.content
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(
                block.get("text", "")
                for block in content
                if isinstance(block, dict) and isinstance(block.get("text"), str)
            )
        return ""


def get_tool_schemas() -> dict[str, dict[str, Any]]:
    """Return the JSON Schema exposed by each tool's Pydantic args_schema."""
    schemas: dict[str, dict[str, Any]] = {}
    for selected_tool in DEFAULT_TOOLS:
        schema_model = selected_tool.args_schema
        if schema_model is None or not hasattr(schema_model, "model_json_schema"):
            raise TypeError(f"工具 {selected_tool.name} 没有可读取的 Pydantic 参数 Schema。")
        schemas[selected_tool.name] = schema_model.model_json_schema()
    return schemas


def _validation_error_payload(exc: ValidationError) -> dict[str, Any]:
    """Expose safe field-level validation details without echoing raw input."""
    details = [
        {
            "field": ".".join(str(part) for part in item.get("loc", ())),
            "message": item.get("msg", "参数不符合要求。"),
            "type": item.get("type", "validation_error"),
        }
        for item in exc.errors(include_input=False)
    ]
    return {
        "ok": False,
        "error": "invalid_arguments",
        "message": "工具参数未通过 Schema 校验。",
        "details": details,
    }


def execute_tool_calls(
    ai_message: AIMessage,
    tool_registry: Mapping[str, BaseTool] | None = None,
) -> list[ToolMessage]:
    """Validate and execute requested tools, returning one ToolMessage per call."""
    if not isinstance(ai_message, AIMessage):
        raise TypeError("ai_message 必须是 AIMessage。")

    registry = DEFAULT_TOOL_REGISTRY if tool_registry is None else tool_registry
    tool_messages: list[ToolMessage] = []

    for tool_call in ai_message.tool_calls:
        tool_name = tool_call.get("name", "")
        tool_call_id = tool_call.get("id")
        tool_args = tool_call.get("args", {})

        if not isinstance(tool_call_id, str) or not tool_call_id:
            raise ValueError("工具调用缺少有效的 tool_call_id。")

        selected_tool = registry.get(tool_name)
        if selected_tool is None:
            result: Any = {
                "ok": False,
                "error": "unknown_tool",
                "message": "应用程序未授权执行该工具。",
            }
        elif not isinstance(tool_args, dict):
            result = {
                "ok": False,
                "error": "invalid_arguments",
                "message": "工具参数必须是 JSON 对象。",
            }
        else:
            try:
                result = selected_tool.invoke(tool_args)
            except ValidationError as exc:
                result = _validation_error_payload(exc)
            except Exception:
                # Do not expose stack traces, credentials, SQL, or provider details.
                result = {
                    "ok": False,
                    "error": "tool_execution_failed",
                    "message": "工具执行失败，请检查工具依赖或服务状态。",
                }

        tool_messages.append(
            ToolMessage(
                content=result if isinstance(result, str) else _json_text(result),
                tool_call_id=tool_call_id,
                name=tool_name or None,
            )
        )

    return tool_messages


def run_tool_definition_demo(model: Any, question: str) -> ToolDemoResult:
    """Run one model -> tools -> model round without an Agent loop."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("用户输入不能为空。")

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=question.strip()),
    ]

    model_with_tools = model.bind_tools(list(DEFAULT_TOOLS))
    initial_message = model_with_tools.invoke(messages)

    if not isinstance(initial_message, AIMessage):
        raise TypeError("模型第一次调用没有返回 AIMessage。")

    if not initial_message.tool_calls:
        return ToolDemoResult(
            initial_message=initial_message,
            tool_messages=(),
            final_message=initial_message,
        )

    tool_messages = execute_tool_calls(initial_message)
    follow_up_messages = [
        *messages,
        initial_message,
        *tool_messages,
    ]

    # ToolMessage is context for the model; it is not itself the final user answer.
    final_message = model.invoke(follow_up_messages)
    if not isinstance(final_message, AIMessage):
        raise TypeError("模型处理工具结果后没有返回 AIMessage。")

    return ToolDemoResult(
        initial_message=initial_message,
        tool_messages=tuple(tool_messages),
        final_message=final_message,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="S3-02：工具定义、参数 Schema 与结果返回"
    )
    parser.add_argument(
        "mode",
        choices=["schema", "lookup", "search", "ask"],
        help="schema 查看工具参数；lookup 查询定义；search 搜索指标；ask 调用真实模型",
    )
    parser.add_argument(
        "value",
        nargs="?",
        help="lookup/search 的指标或关键词；ask 的自然语言问题",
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

        result = run_tool_definition_demo(build_chat_model(), args.value)

        print("========== Model tool calls ==========")
        print(
            json.dumps(
                result.initial_message.tool_calls,
                ensure_ascii=False,
                indent=2,
                default=str,
            )
        )

        print("========== Tool messages ==========")
        for tool_message in result.tool_messages:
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

        print("========== Final answer ==========")
        print(result.answer)
        return 0
    except ModelConfigurationError as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 1
    except ValidationError as exc:
        print(
            json.dumps(
                _validation_error_payload(exc),
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2
    except ValueError as exc:
        print(f"输入错误：{exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(
            f"执行失败（{type(exc).__name__}），请检查模型配置、网络和服务状态。",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
