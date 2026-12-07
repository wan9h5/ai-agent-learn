"""S4-02: turn natural-language questions into read-only SQL and explain results."""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.lesson06 import ModelConfigurationError, build_chat_model
from app.lesson09 import run_agent_loop
from app.lesson10 import create_demo_db, read_schema


DEFAULT_MAX_ROWS = 100

DEMO_CUSTOMERS = [
    (1, "Alice"),
    (2, "Bob"),
    (3, "Chen"),
]

DEMO_ORDERS = [
    (1, 1, 12900, "2026-11-01"),
    (2, 1, 25800, "2026-11-05"),
    (3, 2, 8800, "2026-11-06"),
    (4, 3, 19900, "2026-11-10"),
    (5, 2, 5600, "2026-11-12"),
]


DATABASE_AGENT_SYSTEM_PROMPT = """你是一个严谨的数据库查询助手，负责把用户的自然语言问题转换成 SQL，并解释真实查询结果。

执行规则：
1. 如果尚未了解数据库结构，必须先调用 get_database_schema。
2. 读取 Schema 后，再根据真实表名、字段名和关联关系生成 SQL；不要猜测字段。
3. 需要查询业务数据时，调用 execute_readonly_sql。不要只把 SQL 写在回答里而不执行。
4. 每次先读取 Schema，再执行 SQL；不要在同一轮同时请求这两个工具。
5. 只能生成单条 SELECT 查询，或最终执行 SELECT 的 WITH 查询。不得尝试写入、更新、删除、建表、修改结构或访问其他数据库。
6. orders.amount_cents 的单位是“分”；用户要求以元展示时，在 SQL 中除以 100.0，并给结果列起清晰的别名。
7. 如果 SQL 执行失败，可以根据工具返回的错误修正 SQL 并重新调用工具；不得把失败说成成功。
8. 最终回答必须以工具实际返回的数据为依据。说明统计口径、关键结果和必要的单位；不要编造不存在的数据。
9. 用中文回答。合适时展示实际执行的 SQL，方便用户核对。
"""


class SQLQueryInput(BaseModel):
    """Input contract for one SQL statement proposed by the model."""

    model_config = ConfigDict(extra="forbid", strict=True)

    sql: str = Field(
        min_length=1,
        max_length=4000,
        description=(
            "基于 get_database_schema 返回的真实结构生成的一条 SELECT 查询；"
            "允许最终执行 SELECT 的 WITH 查询，不允许写操作或多条语句。"
        ),
    )

    @field_validator("sql")
    @classmethod
    def sql_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("sql 不能是空字符串或纯空白字符。")
        return cleaned


def initialize_demo_db(path: Path) -> None:
    """Create the lesson database and insert deterministic sample records."""
    path.parent.mkdir(parents=True, exist_ok=True)
    create_demo_db(path)

    conn = sqlite3.connect(path)
    try:
        conn.executemany(
            "INSERT OR IGNORE INTO customers (id, name) VALUES (?, ?)",
            DEMO_CUSTOMERS,
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO orders
                (id, customer_id, amount_cents, created_at)
            VALUES (?, ?, ?, ?)
            """,
            DEMO_ORDERS,
        )
        conn.commit()
    finally:
        conn.close()


def _readonly_authorizer(
    action: int,
    arg1: str | None,
    arg2: str | None,
    database_name: str | None,
    trigger_name: str | None,
) -> int:
    """Allow query-reading actions only; deny writes, PRAGMA and attachments."""
    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
    }
    recursive_action = getattr(sqlite3, "SQLITE_RECURSIVE", None)
    if recursive_action is not None:
        allowed_actions.add(recursive_action)

    return (
        sqlite3.SQLITE_OK
        if action in allowed_actions
        else sqlite3.SQLITE_DENY
    )


def _unique_column_names(description: Any) -> list[str]:
    """Keep duplicate SQL aliases distinct when converting rows to dictionaries."""
    counts: dict[str, int] = {}
    names: list[str] = []

    for column in description or ():
        base_name = column[0] or f"column_{len(names) + 1}"
        counts[base_name] = counts.get(base_name, 0) + 1
        suffix = counts[base_name]
        names.append(base_name if suffix == 1 else f"{base_name}_{suffix}")

    return names


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.hex()
    return value


def execute_readonly_query(
    db_path: Path,
    sql: str,
    *,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    """Execute one SELECT query against an existing SQLite database.

    The database is opened in SQLite read-only mode. An authorizer independently
    rejects write operations, PRAGMA, ATTACH/DETACH and other non-query actions.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("SQL 不能为空。")
    if isinstance(max_rows, bool) or not isinstance(max_rows, int) or max_rows < 1:
        raise ValueError("max_rows 必须是正整数。")

    normalized_sql = sql.strip()
    if re.match(r"^(SELECT|WITH)\b", normalized_sql, flags=re.IGNORECASE) is None:
        raise ValueError("本节只允许 SELECT 或 WITH 查询。")

    database_uri = db_path.expanduser().resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(database_uri, uri=True)

    try:
        conn.set_authorizer(_readonly_authorizer)
        cursor = conn.execute(normalized_sql)

        columns = _unique_column_names(cursor.description)
        fetched_rows = cursor.fetchmany(max_rows + 1)
        truncated = len(fetched_rows) > max_rows
        visible_rows = fetched_rows[:max_rows]

        rows = [
            {
                column_name: _json_safe(value)
                for column_name, value in zip(columns, row)
            }
            for row in visible_rows
        ]

        return {
            "sql": normalized_sql,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "truncated": truncated,
            "max_rows": max_rows,
        }
    finally:
        conn.close()


def build_database_tools(db_path: Path):
    """Build tools whose closures bind the database path and schema-read state."""
    schema_loaded = False

    @tool
    def get_database_schema() -> str:
        """读取数据库的表、字段、声明类型和外键；不读取业务记录。"""
        nonlocal schema_loaded
        schema = read_schema(db_path)
        schema_loaded = True
        return json.dumps(
            {"ok": True, "tables": schema},
            ensure_ascii=False,
        )

    @tool(args_schema=SQLQueryInput)
    def execute_readonly_sql(sql: str) -> str:
        """执行一条只读 SELECT 查询，并返回列名、记录和行数信息。"""
        if not schema_loaded:
            return json.dumps(
                {
                    "ok": False,
                    "error": {
                        "type": "schema_required",
                        "message": "请先调用 get_database_schema，再生成 SQL。",
                    },
                },
                ensure_ascii=False,
            )

        try:
            result = execute_readonly_query(db_path, sql)
        except (ValueError, sqlite3.Error) as exc:
            return json.dumps(
                {
                    "ok": False,
                    "error": {
                        "type": type(exc).__name__,
                        "message": str(exc),
                    },
                },
                ensure_ascii=False,
            )

        return json.dumps(
            {"ok": True, **result},
            ensure_ascii=False,
            default=str,
        )

    return get_database_schema, execute_readonly_sql


def run_database_agent(
    model: Any,
    question: str,
    db_path: Path,
    *,
    max_tool_iterations: int = 5,
):
    """Run the existing Agent loop with database-specific tools and instructions."""
    return run_agent_loop(
        model,
        question,
        max_tool_iterations=max_tool_iterations,
        tools=build_database_tools(db_path),
        system_prompt=DATABASE_AGENT_SYSTEM_PROMPT,
    )


def _print_agent_trace(result: Any) -> None:
    for step in result.iterations:
        print(f"========== Agent iteration {step.index} ==========")
        if not step.ai_message.tool_calls:
            print("模型没有继续请求工具。")
            continue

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

    if result.stop_reason == "max_tool_iterations":
        print(
            f"已达到最大工具调用轮次（{result.max_tool_iterations}），"
            "Agent 已停止继续调用工具。"
        )

    print("========== Final answer ==========")
    if result.final_message is None:
        print("模型没有生成最终回答；请检查工具结果或适当提高最大轮次。")
    else:
        print(result.answer)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="S4-02：自然语言转 SQL 与查询结果处理"
    )
    parser.add_argument(
        "mode",
        choices=["init", "schema", "sql", "ask"],
        help="init 初始化示例库；schema 查看结构；sql 执行手写查询；ask 运行 Agent",
    )
    parser.add_argument(
        "value",
        nargs="?",
        help="sql 模式传入 SQL；ask 模式传入自然语言问题",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=Path("lesson11-demo.db"),
        help="SQLite 数据库路径，默认 lesson11-demo.db",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=5,
        help="最多允许模型请求工具的轮数，默认 5",
    )
    args = parser.parse_args(argv)

    try:
        if args.mode == "init":
            if args.value is not None:
                parser.error("init 模式不需要第二个参数。")
            initialize_demo_db(args.db)
            print(f"示例数据库已初始化：{args.db}")
            return 0

        if args.mode == "schema":
            if args.value is not None:
                parser.error("schema 模式不需要第二个参数。")
            print(
                json.dumps(
                    read_schema(args.db),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

        if not args.value or not args.value.strip():
            parser.error(f"{args.mode} 模式必须提供非空参数。")

        if args.mode == "sql":
            result = execute_readonly_query(args.db, args.value)
            print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
            return 0

        result = run_database_agent(
            build_chat_model(),
            args.value,
            args.db,
            max_tool_iterations=args.max_iterations,
        )
        _print_agent_trace(result)
        return 0 if result.final_message is not None else 3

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
        print(f"输入或查询错误：{exc}", file=sys.stderr)
        return 2
    except (sqlite3.Error, OSError) as exc:
        print(
            f"数据库操作失败（{type(exc).__name__}）：{exc}",
            file=sys.stderr,
        )
        return 2
    except Exception as exc:
        print(
            f"执行失败（{type(exc).__name__}），请检查模型配置、网络和服务状态。",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
