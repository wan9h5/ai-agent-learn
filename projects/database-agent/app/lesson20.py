"""S7-02：使用 SQLite Checkpoint 保存、查看和恢复 LangGraph 执行状态。"""

import argparse
import json
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from app.lesson08 import lookup_metric_definition


DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "checkpoints" / "lesson20.sqlite3"


class CheckpointState(TypedDict, total=False):
    metric: str
    tool_result: str
    answer: str


def lookup_metric(state: CheckpointState) -> dict[str, str]:
    print("[lookup_metric] 查询指标定义。")
    result = lookup_metric_definition.invoke({"metric": state["metric"]})
    return {"tool_result": result}


def format_answer(state: CheckpointState) -> dict[str, str]:
    print("[format_answer] 整理回答。")
    payload = json.loads(state["tool_result"])
    if payload["ok"]:
        answer = (
            f"{payload['metric']}：{payload['description']}\n"
            f"计算口径：{payload['calculation']}\n"
            f"来源表：{payload['source_table']}"
        )
    else:
        answer = payload["message"]
    return {"answer": answer}


def build_checkpoint_graph(checkpointer: SqliteSaver):
    builder = StateGraph(CheckpointState)
    builder.add_node("lookup_metric", lookup_metric)
    builder.add_node("format_answer", format_answer)

    builder.add_edge(START, "lookup_metric")
    builder.add_edge("lookup_metric", "format_answer")
    builder.add_edge("format_answer", END)

    return builder.compile(
        checkpointer=checkpointer,
        interrupt_before=["format_answer"],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S7-02：Checkpoint、持久化与恢复")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--thread-id", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start")
    start.add_argument("metric")
    commands.add_parser("inspect")
    commands.add_parser("resume")
    commands.add_parser("history")
    args = parser.parse_args(argv)

    thread_id = args.thread_id.strip()
    if not thread_id:
        parser.error("thread_id 不能为空。")
    if args.command == "start" and not args.metric.strip():
        parser.error("metric 不能为空。")

    config = {"configurable": {"thread_id": thread_id}}
    args.db.parent.mkdir(parents=True, exist_ok=True)

    with SqliteSaver.from_conn_string(str(args.db)) as checkpointer:
        graph = build_checkpoint_graph(checkpointer)
        snapshot = graph.get_state(config)

        if args.command == "start":
            if snapshot.created_at is not None:
                parser.error("该 thread_id 已存在，请使用新的 ID 或 resume。")
            graph.invoke({"metric": args.metric.strip()}, config, durability="sync")
        else:
            if snapshot.created_at is None:
                parser.error("该 thread_id 不存在，请先 start。")
            if args.command == "resume":
                if not snapshot.next:
                    parser.error("该任务已完成，没有待执行的节点。")
                graph.invoke(None, config, durability="sync")
            elif args.command == "history":
                for item in graph.get_state_history(config):
                    print(json.dumps({
                        "checkpoint_id": item.config["configurable"]["checkpoint_id"],
                        "next": item.next,
                        "values": item.values,
                    }, ensure_ascii=False))
                return 0

        snapshot = graph.get_state(config)
        print(json.dumps({
            "checkpoint_id": snapshot.config["configurable"]["checkpoint_id"],
            "next": snapshot.next,
            "values": snapshot.values,
        }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
