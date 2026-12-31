"""S7-02：使用 SQLite Checkpoint 保存、查看和恢复 LangGraph 执行状态。"""

import argparse
import json
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from app.lesson08 import lookup_metric_definition


# 检查点数据库独立于业务数据库，用于保存 LangGraph 的执行状态。
DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "checkpoints" / "lesson20.sqlite3"


# State 只描述业务数据；thread_id、待执行节点等执行信息由框架单独管理。
# total=False 表示键可省略，启动任务时只传 metric，之后由节点逐步补齐。
class CheckpointState(TypedDict, total=False):
    metric: str
    tool_result: str
    answer: str


# 第一个节点：复用第 8 课的指标定义工具，将结果交给 State。
def lookup_metric(state: CheckpointState) -> dict[str, str]:
    print("[lookup_metric] 查询指标定义。")
    # 这里的 invoke 是工具调用，不是 Graph 的 invoke，也不会调用 LLM。
    result = lookup_metric_definition.invoke({"metric": state["metric"]})
    # 节点只返回需要更新的字段；LangGraph 保留 State 中已有的 metric。
    return {"tool_result": result}


# 第二个节点：利用前一节点保存的查询结果，整理最终回答。
def format_answer(state: CheckpointState) -> dict[str, str]:
    print("[format_answer] 整理回答。")
    # 第 8 课工具返回 JSON 字符串，解析为字典后才能按字段访问。
    payload = json.loads(state["tool_result"])
    # 根据工具的业务结果选择正常回答或错误提示。
    if payload["ok"]:
        answer = (
            f"{payload['metric']}：{payload['description']}\n"
            f"计算口径：{payload['calculation']}\n"
            f"来源表：{payload['source_table']}"
        )
    else:
        answer = payload["message"]
    # 不需要再次返回 metric 或 tool_result，框架会合并 answer。
    return {"answer": answer}


# 构建并编译工作流；传入的 checkpointer 是 SqliteSaver 实例。
def build_checkpoint_graph(checkpointer: SqliteSaver):
    # 声明共享 State 的结构，并注册节点名与其对应的函数。
    builder = StateGraph(CheckpointState)
    builder.add_node("lookup_metric", lookup_metric)
    builder.add_node("format_answer", format_answer)

    # 固定执行顺序：START → lookup_metric → format_answer → END。
    builder.add_edge(START, "lookup_metric")
    builder.add_edge("lookup_metric", "format_answer")
    builder.add_edge("format_answer", END)

    # compile 只生成可执行 Graph，不会立即运行节点。
    # checkpointer 负责存取检查点；interrupt_before 指定静态暂停位置。
    # 即使不设置暂停，启用 Checkpointer 后也会在执行步骤边界生成检查点。
    return builder.compile(
        checkpointer=checkpointer,
        interrupt_before=["format_answer"],
    )


# CLI 入口：启动、查看、恢复和查询历史，四个命令使用同一套 Graph。
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S7-02：Checkpoint、持久化与恢复")
    # --db 指定持久化文件；--thread-id 由应用提供，用来定位执行线程。
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--thread-id", required=True)
    # start 需要额外的 metric 输入，其余命令只需定位已有执行线程。
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start")
    start.add_argument("metric")
    commands.add_parser("inspect")
    commands.add_parser("resume")
    commands.add_parser("history")
    args = parser.parse_args(argv)

    # 基础输入校验；禁止空线程 ID 和空指标名称。
    thread_id = args.thread_id.strip()
    if not thread_id:
        parser.error("thread_id 不能为空。")
    if args.command == "start" and not args.metric.strip():
        parser.error("metric 不能为空。")

    # LangGraph 的运行配置，与业务 State 分离。
    # 启动、查看和恢复同一任务时，应使用同一数据库和 thread_id。
    config = {"configurable": {"thread_id": thread_id}}
    # 确保数据库的父目录存在；这里只创建目录，不写入检查点。
    args.db.parent.mkdir(parents=True, exist_ok=True)

    # 创建 SQLite 保存器，with 结束时关闭连接。
    # 即使进程退出，数据库文件中的检查点仍可供下一次运行读取。
    with SqliteSaver.from_conn_string(str(args.db)) as checkpointer:
        graph = build_checkpoint_graph(checkpointer)
        # 未指定 checkpoint_id 时，读取当前 thread_id 的最新 StateSnapshot。
        # 快照包含 values（业务 State）、next（待执行节点）、config 等信息；不执行节点。
        snapshot = graph.get_state(config)

        # 首次启动：本示例一个 thread_id 对应一个独立任务。
        if args.command == "start":
            # 不存在历史检查点时 created_at 为 None；拒绝重复启动已有任务。
            if snapshot.created_at is not None:
                parser.error("该 thread_id 已存在，请使用新的 ID 或 resume。")
            # 第一个参数是初始业务数据，第二个是运行配置。
            # sync 表示完成检查点持久化后再进入下一执行步骤。
            # 执行 lookup_metric 后，在 format_answer 前触发静态断点。
            graph.invoke({"metric": args.metric.strip()}, config, durability="sync")
        else:
            # inspect、resume、history 均要求任务此前已经启动。
            if snapshot.created_at is None:
                parser.error("该 thread_id 不存在，请先 start。")
            if args.command == "resume":
                # next 为空元组表示没有待执行节点，本例无需再次恢复。
                if not snapshot.next:
                    parser.error("该任务已完成，没有待执行的节点。")
                # None 表示不提交新的业务输入，从已保存的状态继续执行。
                # LangGraph 自动恢复 State，并在本例正常暂停后调度 format_answer，无需手动指定节点。
                # 注意：若节点在执行中途失败，恢复可能重新执行该节点，不能把检查点当成业务幂等保证。
                graph.invoke(None, config, durability="sync")
            # 历史快照用于观察执行过程，get_state_history 按从新到旧返回迭代器。
            elif args.command == "history":
                for item in graph.get_state_history(config):
                    print(json.dumps({
                        "checkpoint_id": item.config["configurable"]["checkpoint_id"],
                        "next": item.next,
                        "values": item.values,
                    }, ensure_ascii=False))
                return 0

        # start / resume 执行后重新读取最新快照；inspect 则直接读取已有状态。
        # 输出检查点 ID、后续节点与业务 State；一个 thread_id 可对应多个 checkpoint_id。
        snapshot = graph.get_state(config)
        print(json.dumps({
            "checkpoint_id": snapshot.config["configurable"]["checkpoint_id"],
            "next": snapshot.next,
            "values": snapshot.values,
        }, ensure_ascii=False, indent=2))
    return 0


# 仅当模块作为 CLI 直接运行时执行入口；导入模块不会启动任务。
if __name__ == "__main__":
    raise SystemExit(main())
