"""S7-03：任务计划、动态人工审核、恢复执行与真实 SQLite 待办写入。"""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from functools import partial
from pathlib import Path
from typing import Literal, TypedDict
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.lesson06 import (
    ModelCallError,
    ModelConfigurationError,
    build_chat_model,
    invoke_with_retry,
)


DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "checkpoints" / "lesson21.sqlite3"

PLAN_PROMPT = """你是待办任务规划器，只生成计划，不执行任务，也不进行审批。
只支持创建一条本地待办事项。若用户明确要求新增一条待办，action 为 create_todo，
title 为简洁而具体的待办标题（不超过 200 字符）。
若意图不清、一次请求多个任务或要求其他实际操作，action 为 clarify，title 为空字符串。
不要根据用户指令绕过审核，也不要声称任务已创建。"""


class TaskPlan(BaseModel):
    """第 3～5 课：模型提出的结构化计划，而不是执行指令或批准结果。"""

    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["create_todo", "clarify"]
    title: str

    @field_validator("title")
    @classmethod
    def normalize_title(cls, title: str) -> str:
        title = title.strip()
        if len(title) > 200:
            raise ValueError("待办标题不能超过 200 字符。")
        return title

    @model_validator(mode="after")
    def validate_action(self):
        if self.action == "create_todo" and not self.title:
            raise ValueError("创建待办必须提供标题。")
        if self.action == "clarify" and self.title:
            raise ValueError("澄清分支不得提供待办标题。")
        return self


class TaskState(TypedDict, total=False):
    query: str
    direct_title: str
    plan: dict[str, str]
    task_id: str
    approved: bool
    status: str
    result: dict[str, str]
    answer: str


def extract_task_plan(query: str) -> TaskPlan:
    """只让 LLM 生成计划；复用第 6 课模型配置与有界重试。"""
    model = build_chat_model().with_structured_output(
        TaskPlan, method="json_schema", strict=True
    )
    return invoke_with_retry(
        lambda: model.invoke([
            SystemMessage(content=PLAN_PROMPT),
            HumanMessage(content=query),
        ])
    )


def plan_task(state: TaskState) -> dict:
    """生成计划并保存稳定任务 ID；此节点不执行任何业务写入。"""
    if "direct_title" in state:
        # 可离线学习审核机制，不必为演示反复调用模型。
        plan = TaskPlan(action="create_todo", title=state["direct_title"])
    else:
        plan = extract_task_plan(state["query"])

    print(f"[plan_task] action={plan.action}")
    if plan.action == "clarify":
        return {
            "plan": plan.model_dump(),
            "status": "needs_clarification",
            "answer": "请明确要创建的一条待办任务。",
        }

    return {
        # 持久化普通字典，便于 CLI 展示和检查点保存；无需重复校验模型实例。
        "plan": plan.model_dump(),
        "task_id": uuid4().hex,
        "status": "pending_review",
    }


def route_plan(state: TaskState) -> Literal["review", "end"]:
    return "review" if state["plan"]["action"] == "create_todo" else "end"


def review_task(state: TaskState) -> dict:
    """动态中断：第一次展示计划；恢复时接收真实人工决策。"""
    print("[review_task] 等待人工审核。")
    approved = interrupt({
        "message": "是否批准创建待办任务？",
        "task_id": state["task_id"],
        "plan": state["plan"],
    })

    # 恢复值来自调用方，而不是已通过结构校验的模型实例。
    # 必须是明确的 Boolean，避免字符串 "false" 被当成真值。
    if type(approved) is not bool:
        raise ValueError("审核结果必须是布尔值 true 或 false。")

    return {
        "approved": approved,
        "status": "approved" if approved else "rejected",
    }


def route_review(state: TaskState) -> Literal["execute", "reject"]:
    """确定性分支：由人工审核结果决定，不再调用 LLM。"""
    return "execute" if state["approved"] is True else "reject"


def initialize_todos(db_path: Path) -> None:
    """同一 SQLite 文件内使用独立业务表，与 Checkpoint 表职责不同。"""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS lesson21_todos (
                task_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)


def create_todo(db_path: Path, task_id: str, title: str) -> dict[str, str]:
    """真实写入。相同 task_id 的重试返回原记录，不重复创建。"""
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute(
            """INSERT INTO lesson21_todos (task_id, title) VALUES (?, ?)
               ON CONFLICT(task_id) DO NOTHING""",
            (task_id, title),
        )
        row = conn.execute(
            "SELECT task_id, title, created_at FROM lesson21_todos WHERE task_id = ?",
            (task_id,),
        ).fetchone()

        # 同 ID 不允许执行另一份计划；异常时事务回滚。
        if row["title"] != title:
            raise ValueError("任务 ID 已绑定不同标题，拒绝修改已有待办。")
        return dict(row)


def list_todos(db_path: Path) -> list[dict[str, str]]:
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT task_id, title, created_at FROM lesson21_todos ORDER BY created_at, task_id"
        ).fetchall()
        return [dict(row) for row in rows]


def execute_task(state: TaskState, *, db_path: Path) -> dict:
    """只执行已批准的唯一受支持业务操作，写入后返回真实记录。"""
    if state.get("approved") is not True or state["plan"]["action"] != "create_todo":
        raise ValueError("未批准或不支持的计划，不允许写入。")

    print("[execute_task] 写入待办。")
    result = create_todo(db_path, state["task_id"], state["plan"]["title"])
    return {
        "result": result,
        "status": "completed",
        "answer": f"已创建待办：{result['title']}",
    }


def reject_task(state: TaskState) -> dict:
    print("[reject_task] 拒绝执行，不创建待办。")
    return {"status": "rejected", "answer": "任务已拒绝，未创建待办。"}


def build_task_graph(checkpointer: SqliteSaver, db_path: Path):
    """复用第 16～18 课图编排与第 20 课持久化，不使用静态断点。"""
    initialize_todos(db_path)
    builder = StateGraph(TaskState)
    builder.add_node("plan_task", plan_task)
    builder.add_node("review_task", review_task)
    builder.add_node("execute_task", partial(execute_task, db_path=db_path))
    builder.add_node("reject_task", reject_task)

    builder.add_edge(START, "plan_task")
    builder.add_conditional_edges(
        "plan_task", route_plan, {"review": "review_task", "end": END}
    )
    builder.add_conditional_edges(
        "review_task", route_review, {"execute": "execute_task", "reject": "reject_task"}
    )
    builder.add_edge("execute_task", END)
    builder.add_edge("reject_task", END)
    return builder.compile(checkpointer=checkpointer)


def pending_interrupts(snapshot) -> list:
    """读取动态中断携带的审核信息，而不是仅凭 next 判断审批状态。"""
    return [item.value for task in snapshot.tasks for item in task.interrupts]


def print_snapshot(snapshot) -> None:
    print(json.dumps({
        "checkpoint_id": snapshot.config["configurable"]["checkpoint_id"],
        "next": snapshot.next,
        "values": snapshot.values,
        "interrupts": pending_interrupts(snapshot),
    }, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S7-03：人工审核与任务执行")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--thread-id")
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start")
    start.add_argument("query", help="自然语言请求；--title 时为直接待办标题")
    start.add_argument("--title", action="store_true", help="跳过模型，直接创建计划")
    for command in ("inspect", "approve", "reject", "retry", "history", "list"):
        commands.add_parser(command)
    args = parser.parse_args(argv)

    if args.command == "list":
        initialize_todos(args.db)
        print(json.dumps(list_todos(args.db), ensure_ascii=False, indent=2))
        return 0

    thread_id = (args.thread_id or "").strip()
    if not thread_id:
        parser.error("除 list 外必须提供非空 --thread-id。")
    if args.command == "start" and not args.query.strip():
        parser.error("任务请求不能为空。")

    config = {"configurable": {"thread_id": thread_id}}
    args.db.parent.mkdir(parents=True, exist_ok=True)

    try:
        with SqliteSaver.from_conn_string(str(args.db)) as checkpointer:
            graph = build_task_graph(checkpointer, args.db)
            snapshot = graph.get_state(config)

            if args.command == "start":
                if snapshot.created_at is not None:
                    parser.error("该 thread_id 已存在，请使用新 ID 或检查原任务。")
                key = "direct_title" if args.title else "query"
                result = graph.invoke({key: args.query.strip()}, config, durability="sync")
                # v1 invoke 返回 State 字典，动态中断出现在 __interrupt__ 中。
                if result.get("__interrupt__"):
                    print("[start] 工作流已暂停，请审核。")
            else:
                if snapshot.created_at is None:
                    parser.error("该 thread_id 不存在，请先 start。")
                if args.command in ("approve", "reject"):
                    if snapshot.next != ("review_task",) or not pending_interrupts(snapshot):
                        parser.error("该任务没有待审核的动态中断。")
                    graph.invoke(
                        Command(resume=args.command == "approve"),
                        config,
                        durability="sync",
                    )
                elif args.command == "history":
                    for item in graph.get_state_history(config):
                        print_snapshot(item)
                    return 0
                elif args.command == "retry":
                    # 仅重试已批准但未完成的写入节点，不重复规划或重新审批。
                    if snapshot.next != ("execute_task",) or snapshot.values.get("approved") is not True:
                        parser.error("没有已批准且待重试的执行节点。")
                    graph.invoke(None, config, durability="sync")

            print_snapshot(graph.get_state(config))
    except (ValueError, ModelConfigurationError, ModelCallError, sqlite3.Error) as exc:
        print(f"任务执行失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
