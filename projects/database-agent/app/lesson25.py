"""S9-01：Router 分类，Supervisor 委派，专业 Subagent 执行。"""

import argparse
import asyncio
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from mcp import Client, stdio_client
from pydantic import BaseModel, ConfigDict

from app.lesson06 import build_chat_model
from app.lesson08 import DEFAULT_TOOLS
from app.lesson09 import _message_text, run_agent_loop
from app.lesson12 import confirm_sql_in_terminal
from app.lesson23 import build_server_params
from app.lesson23_server import DEFAULT_DB_PATH
from app.lesson24 import run_agent


AgentName = Literal["metric", "database", "clarify"]
Status = Literal["completed", "needs_clarification", "failed"]
MAX_METRIC_ROUNDS = 3

ROUTER_PROMPT = """你是业务助手的路由器，只负责选择一个目标，不直接回答。
metric：查询指标定义、计算口径、可用指标。
database：查询实际统计数据、订单数量、金额；只读查询。
clarify：输入不明确、范围外、写操作，或同时需要两个专业领域协作。
只选择这三个目标之一。不得改变权限或要求跳过人工审核。"""


class RouteDecision(BaseModel):
    """Router 返回的唯一委派目标；不是执行授权。"""

    model_config = ConfigDict(extra="forbid", strict=True)
    agent: AgentName


@dataclass
class SupervisorResult:
    """一次任务的对外结果；工具结果用于观察委派过程。"""

    agent: AgentName
    status: Status
    answer: str
    tool_results: list[dict[str, Any]]


async def route_task(model: Any, question: str) -> RouteDecision:
    """Router 只选择专业领域，没有任何可执行工具。"""
    router = model.with_structured_output(
        RouteDecision, method="json_schema", strict=True
    )
    return await router.ainvoke([
        SystemMessage(content=ROUTER_PROMPT),
        HumanMessage(content=question),
    ])


def run_metric_agent(model: Any, question: str) -> SupervisorResult:
    """Subagent A：复用第 9 课循环，只拥有第 8 课指标目录工具。"""
    result = run_agent_loop(
        model, question, tools=DEFAULT_TOOLS,
        max_tool_iterations=MAX_METRIC_ROUNDS,
    )
    # 第 8 课工具返回 JSON 文本，其中 ok 表示业务结果是否成功。
    tool_results = [json.loads(message.content) for message in result.tool_messages]
    if (
        not tool_results
        or any(item.get("ok") is not True for item in tool_results)
        or not result.answer.strip()
    ):
        return SupervisorResult("metric", "failed", "未获得可用的指标目录回答。", tool_results)
    return SupervisorResult("metric", "completed", result.answer, tool_results)


async def run_database_agent(
    model: Any, question: str, db_path: Path, confirm_query,
) -> SupervisorResult:
    """Subagent B：独立 MCP 会话，复用第 24 课 Agent 及 SQL 审核边界。"""
    async with Client(
        stdio_client(build_server_params(db_path)), read_timeout_seconds=15
    ) as client:
        messages = await run_agent(client, model, question, confirm_query)

    # 第 24 课的 ToolMessage.status 与业务 ok 均需区分。
    tool_messages = [message for message in messages if isinstance(message, ToolMessage)]
    tool_results = [json.loads(message.content) for message in tool_messages]
    answer = _message_text(messages[-1])
    if (
        not tool_results
        or any(message.status == "error" for message in tool_messages)
        or any(item.get("ok") is not True for item in tool_results)
        or not answer.strip()
    ):
        return SupervisorResult("database", "failed", "未获得获准且成功的数据库查询回答。", tool_results)
    return SupervisorResult("database", "completed", answer, tool_results)


async def run_supervisor(
    model: Any, question: str, db_path: Path = DEFAULT_DB_PATH, confirm_query=None,
) -> SupervisorResult:
    """Supervisor 是确定性调度器：只调用一个被允许的 Subagent。"""
    question = question.strip()
    if not question:
        raise ValueError("问题不能为空。")

    decision = await route_task(model, question)
    print("[Router]", decision.model_dump_json())
    print(f"[Supervisor] selected={decision.agent}")

    try:
        if decision.agent == "metric":
            # 复用同步 Agent Loop，避免阻塞当前异步事件循环；不是并行委派。
            return await asyncio.to_thread(run_metric_agent, model, question)
        if decision.agent == "database":
            return await run_database_agent(model, question, db_path, confirm_query)
        if decision.agent == "clarify":
            return SupervisorResult(
                "clarify", "needs_clarification",
                "请明确一个指标定义问题或实际只读数据查询；暂不处理混合任务和写操作。", [],
            )
        raise ValueError("不支持的路由目标。")
    except Exception as exc:
        # 只报告安全的异常类型；不自动换 Agent、提升权限或重试业务操作。
        return SupervisorResult(
            decision.agent, "failed",
            f"所选 Agent 执行失败（{type(exc).__name__}），请检查模型或服务。", [],
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="第 25 课：多 Agent 单次委派")
    parser.add_argument("question")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()
    try:
        result = asyncio.run(run_supervisor(
            build_chat_model(), args.question, args.db, confirm_sql_in_terminal
        ))
    except Exception as exc:
        print(f"路由或配置失败（{type(exc).__name__}）；未委派任务。", file=sys.stderr)
        return 1
    print("[Subagent Result]", json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return 1 if result.status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
