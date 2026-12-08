"""S4-03: add SQL policy, execution timeout and human approval to Database Agent."""

import argparse
import json
import math
import re
import sqlite3
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from langchain_core.tools import tool

from app.lesson06 import ModelConfigurationError, build_chat_model
from app.lesson09 import run_agent_loop
from app.lesson10 import read_schema
from app.lesson11 import SQLQueryInput, initialize_demo_db


# The demo Agent may read only these business tables.
# Add a table here deliberately when the application grants access to it.
DEFAULT_ALLOWED_TABLES = frozenset({"customers", "orders"})
DEFAULT_MAX_ROWS = 100
MAX_ALLOWED_ROWS = 1000
DEFAULT_QUERY_TIMEOUT_SECONDS = 3.0
MAX_QUERY_TIMEOUT_SECONDS = 30.0
MAX_SQL_LENGTH = 4000
PROGRESS_HANDLER_INSTRUCTIONS = 1000

# Even if an extension makes these functions available, the Agent must not use them.
BLOCKED_SQL_FUNCTIONS = frozenset({"load_extension", "readfile", "writefile"})


DATABASE_AGENT_SYSTEM_PROMPT = """你是一个严谨的数据库查询助手，负责根据用户问题生成 SQL，并解释真实查询结果。

执行规则：
1. 如果尚未了解数据库结构，必须先调用 get_database_schema。
2. 只能使用 Schema 工具实际返回的表和字段，不得猜测字段。
3. 需要查询业务数据时，调用 execute_approved_readonly_sql；不要只把 SQL 写在回答里。
4. 每次先读取 Schema，再执行 SQL；不要在同一轮同时请求这两个工具。
5. 只能提出单条 SELECT 查询，或最终执行 SELECT 的 WITH 查询。
6. 不得尝试 INSERT、UPDATE、DELETE、REPLACE、DDL、PRAGMA、ATTACH、DETACH 或访问未授权表。
7. 数据库路径、允许访问的表、行数上限和执行超时由后端控制，不得要求用户把这些值作为 SQL 参数传入。
8. SQL 工具执行前会经过后端权限校验和人工确认。工具未返回 ok=true 时，不得声称查询已经执行成功。
9. 如果用户拒绝执行，或工具返回 confirmation_required、human_rejected、query_timeout 等状态，如实说明。
10. 最终回答必须以工具实际返回的数据为依据。说明统计口径、关键结果和必要单位，不得编造数据。
11. 用中文回答；合适时展示实际执行的 SQL，方便用户核对。
"""


class QueryTimeoutError(TimeoutError):
    """Raised when SQLite exceeds the configured execution deadline."""


def _normalize_sql(sql: str) -> str:
    """Accept one SELECT/WITH statement and reject empty or oversized input."""
    if not isinstance(sql, str):
        raise ValueError("SQL 必须是字符串。")

    normalized = sql.strip()
    if not normalized:
        raise ValueError("SQL 不能为空。")
    if len(normalized) > MAX_SQL_LENGTH:
        raise ValueError(f"SQL 长度不能超过 {MAX_SQL_LENGTH} 个字符。")
    if "\x00" in normalized:
        raise ValueError("SQL 不能包含空字符。")
    if re.match(r"^(SELECT|WITH)\b", normalized, flags=re.IGNORECASE) is None:
        raise ValueError("只允许 SELECT 或 WITH 查询。")

    return normalized


def _normalize_allowed_tables(tables: Iterable[str]) -> frozenset[str]:
    """Convert the backend-owned table policy into an immutable allowlist."""
    if isinstance(tables, (str, bytes)):
        raise ValueError("allowed_tables 必须是表名集合，不能是单个字符串。")

    try:
        normalized = frozenset(tables)
    except TypeError:
        raise ValueError("allowed_tables 必须是可迭代的表名集合。") from None

    if any(not isinstance(name, str) or not name.strip() for name in normalized):
        raise ValueError("允许访问的表名必须是非空字符串。")

    return normalized


def _validate_query_limits(max_rows: int, timeout_seconds: float) -> None:
    """Validate limits before opening a database connection."""
    if isinstance(max_rows, bool) or not isinstance(max_rows, int):
        raise ValueError("max_rows 必须是整数。")
    if not 1 <= max_rows <= MAX_ALLOWED_ROWS:
        raise ValueError(f"max_rows 必须在 1 到 {MAX_ALLOWED_ROWS} 之间。")

    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)):
        raise ValueError("timeout_seconds 必须是数字。")
    if not math.isfinite(timeout_seconds) or not 0 < timeout_seconds <= MAX_QUERY_TIMEOUT_SECONDS:
        raise ValueError(
            f"timeout_seconds 必须大于 0 且不超过 {MAX_QUERY_TIMEOUT_SECONDS} 秒。"
        )


def _build_readonly_authorizer(allowed_tables: frozenset[str]):
    """Create a SQLite authorizer that permits reads from approved main tables only."""

    def authorize(
        action: int,
        arg1: str | None,
        arg2: str | None,
        database_name: str | None,
        trigger_name: str | None,
    ) -> int:
        # SELECT itself is safe; the underlying table reads are checked separately.
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK

        # SQLITE_READ carries the physical table name in arg1.
        if action == sqlite3.SQLITE_READ:
            # Some SQLite/Python builds report None for the main database
            # in the authorizer callback; attached databases still carry their
            # explicit name and are rejected.
            is_approved_table = (
                database_name in {None, "main"} and arg1 in allowed_tables
            )
            return sqlite3.SQLITE_OK if is_approved_table else sqlite3.SQLITE_DENY

        # Keep normal aggregation/date functions, but block file/extension functions.
        if action == sqlite3.SQLITE_FUNCTION:
            function_name = (arg2 or "").lower()
            return (
                sqlite3.SQLITE_DENY
                if function_name in BLOCKED_SQL_FUNCTIONS
                else sqlite3.SQLITE_OK
            )

        # Recursive CTEs are still read-only; the query timeout bounds their work.
        recursive_action = getattr(sqlite3, "SQLITE_RECURSIVE", None)
        if recursive_action is not None and action == recursive_action:
            return sqlite3.SQLITE_OK

        # Fail closed: writes, schema changes, PRAGMA, ATTACH/DETACH and unknown
        # SQLite actions are rejected unless explicitly allowed above.
        return sqlite3.SQLITE_DENY

    return authorize


def _unique_column_names(description: Any) -> list[str]:
    """Make duplicate SQL aliases unique before building row dictionaries."""
    counts: dict[str, int] = {}
    names: list[str] = []

    for index, column in enumerate(description or (), start=1):
        base_name = column[0] or f"column_{index}"
        counts[base_name] = counts.get(base_name, 0) + 1
        suffix = counts[base_name]
        names.append(base_name if suffix == 1 else f"{base_name}_{suffix}")

    return names


def _json_safe(value: Any) -> Any:
    """Convert SQLite BLOB values into JSON-compatible hexadecimal strings."""
    if isinstance(value, bytes):
        return value.hex()
    return value


def execute_safe_readonly_query(
    db_path: Path,
    sql: str,
    *,
    allowed_tables: Iterable[str] = DEFAULT_ALLOWED_TABLES,
    max_rows: int = DEFAULT_MAX_ROWS,
    timeout_seconds: float = DEFAULT_QUERY_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Execute one approved SELECT query with layered SQLite safeguards.

    Layers:
    1. mode=ro prevents database writes at the connection level.
    2. SQL shape validation accepts only one SELECT/WITH statement.
    3. SQLite authorizer restricts reads to the backend table allowlist.
    4. set_progress_handler interrupts expensive SQL after the deadline.
    5. fetchmany returns at most max_rows plus one row to detect truncation.
    """
    normalized_sql = _normalize_sql(sql)
    table_allowlist = _normalize_allowed_tables(allowed_tables)
    _validate_query_limits(max_rows, timeout_seconds)

    # mode=ro also prevents SQLite from creating a missing database file.
    database_uri = db_path.expanduser().resolve().as_uri() + "?mode=ro"
    started_at = time.monotonic()
    deadline = started_at + timeout_seconds
    conn = sqlite3.connect(database_uri, uri=True, timeout=0.0)

    try:
        # Enforce the table/function policy inside SQLite, not in the LLM prompt.
        conn.set_authorizer(_build_readonly_authorizer(table_allowlist))

        # SQLite calls this handler every N virtual-machine instructions.
        # Returning 1 interrupts the running statement.
        conn.set_progress_handler(
            lambda: int(time.monotonic() >= deadline),
            PROGRESS_HANDLER_INSTRUCTIONS,
        )

        cursor = conn.execute(normalized_sql)
        if cursor.description is None:
            raise ValueError("查询没有返回结果列；只允许读取型 SELECT 查询。")

        # Read one extra row so we can tell whether the visible result was truncated.
        fetched_rows = cursor.fetchmany(max_rows + 1)
        truncated = len(fetched_rows) > max_rows
        visible_rows = fetched_rows[:max_rows]
        columns = _unique_column_names(cursor.description)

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
            "execution_time_ms": round((time.monotonic() - started_at) * 1000, 2),
            "timeout_seconds": timeout_seconds,
        }
    except sqlite3.OperationalError as exc:
        # SQLite reports progress-handler interruption as OperationalError.
        if "interrupted" in str(exc).lower():
            raise QueryTimeoutError(
                f"查询超过 {timeout_seconds} 秒的执行时限，已由后端中断。"
            ) from exc
        raise
    finally:
        conn.close()


def _error_result(error_type: str, message: str) -> str:
    """Return a stable JSON error contract for ToolMessage."""
    return json.dumps(
        {
            "ok": False,
            "error": {
                "type": error_type,
                "message": message,
            },
        },
        ensure_ascii=False,
    )


def build_safe_database_tools(
    db_path: Path,
    *,
    confirm_query: Callable[[str], bool] | None = None,
    allowed_tables: Iterable[str] = DEFAULT_ALLOWED_TABLES,
    max_rows: int = DEFAULT_MAX_ROWS,
    timeout_seconds: float = DEFAULT_QUERY_TIMEOUT_SECONDS,
):
    """Create database tools with backend-owned policy and approval callback.

    If no confirmation callback is configured, SQL execution fails closed.
    The model never receives db_path, allowed_tables or execution-limit arguments.
    """
    table_allowlist = _normalize_allowed_tables(allowed_tables)
    _validate_query_limits(max_rows, timeout_seconds)
    schema_loaded = False

    @tool
    def get_database_schema() -> str:
        """读取后端允许访问的表、字段、声明类型和外键，不读取业务记录。"""
        nonlocal schema_loaded
        try:
            # Do not expose metadata for tables outside the backend allowlist.
            tables = [
                table
                for table in read_schema(db_path)
                if table["table"] in table_allowlist
            ]
        except (sqlite3.Error, OSError) as exc:
            return _error_result(
                "schema_read_error",
                f"数据库结构读取失败：{type(exc).__name__}",
            )

        schema_loaded = True
        return json.dumps(
            {"ok": True, "tables": tables},
            ensure_ascii=False,
        )

    @tool(args_schema=SQLQueryInput)
    def execute_approved_readonly_sql(sql: str) -> str:
        """请求执行一条只读 SQL；后端必须先完成权限校验和人工确认。"""
        if not schema_loaded:
            return _error_result(
                "schema_required",
                "请先调用 get_database_schema，再生成 SQL。",
            )

        try:
            normalized_sql = _normalize_sql(sql)
        except ValueError as exc:
            return _error_result("sql_validation_error", str(exc))

        # Never execute silently when the host application has no approval UI.
        if confirm_query is None:
            return _error_result(
                "confirmation_required",
                "当前应用没有配置人工确认回调，因此查询未执行。",
            )

        try:
            approved = confirm_query(normalized_sql)
        except Exception:
            return _error_result(
                "confirmation_error",
                "人工确认流程发生错误，查询未执行。",
            )

        if not isinstance(approved, bool):
            return _error_result(
                "confirmation_error",
                "人工确认回调必须返回 bool，查询未执行。",
            )
        if not approved:
            return _error_result(
                "human_rejected",
                "用户拒绝执行该 SQL，数据库没有执行查询。",
            )

        try:
            result = execute_safe_readonly_query(
                db_path,
                normalized_sql,
                allowed_tables=table_allowlist,
                max_rows=max_rows,
                timeout_seconds=timeout_seconds,
            )
        except QueryTimeoutError as exc:
            return _error_result("query_timeout", str(exc))
        except (ValueError, sqlite3.Error) as exc:
            return _error_result(
                type(exc).__name__,
                str(exc),
            )

        return json.dumps(
            {"ok": True, **result},
            ensure_ascii=False,
            default=str,
        )

    return get_database_schema, execute_approved_readonly_sql


def run_database_agent(
    model: Any,
    question: str,
    db_path: Path,
    *,
    confirm_query: Callable[[str], bool] | None = None,
    allowed_tables: Iterable[str] = DEFAULT_ALLOWED_TABLES,
    max_rows: int = DEFAULT_MAX_ROWS,
    timeout_seconds: float = DEFAULT_QUERY_TIMEOUT_SECONDS,
    max_tool_iterations: int = 5,
):
    """Run the existing Agent loop with guarded database tools."""
    return run_agent_loop(
        model,
        question,
        max_tool_iterations=max_tool_iterations,
        tools=build_safe_database_tools(
            db_path,
            confirm_query=confirm_query,
            allowed_tables=allowed_tables,
            max_rows=max_rows,
            timeout_seconds=timeout_seconds,
        ),
        system_prompt=DATABASE_AGENT_SYSTEM_PROMPT,
    )


def confirm_sql_in_terminal(sql: str) -> bool:
    """Display the exact SQL and require an explicit y/yes from the operator."""
    print("\n即将执行以下只读 SQL：")
    print("-" * 60)
    print(sql)
    print("-" * 60)
    try:
        answer = input("确认执行？输入 y 执行，其他输入均视为拒绝：")
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def _print_agent_trace(result: Any) -> None:
    """Print model tool requests and backend ToolMessage results for learning."""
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
        description="S4-03：Database Agent 安全控制、超时和人工确认"
    )
    parser.add_argument(
        "mode",
        choices=["init", "schema", "sql", "ask"],
        help="init 初始化数据库；schema 查看结构；sql 手动查询；ask 运行 Agent",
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
        "--max-rows",
        type=int,
        default=DEFAULT_MAX_ROWS,
        help=f"最多返回行数，默认 {DEFAULT_MAX_ROWS}，最大 {MAX_ALLOWED_ROWS}",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=DEFAULT_QUERY_TIMEOUT_SECONDS,
        help=f"单条 SQL 执行时限，默认 {DEFAULT_QUERY_TIMEOUT_SECONDS} 秒",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=5,
        help="Agent 最多请求工具的轮数，默认 5",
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
            tables = [
                table
                for table in read_schema(args.db)
                if table["table"] in DEFAULT_ALLOWED_TABLES
            ]
            print(json.dumps(tables, ensure_ascii=False, indent=2))
            return 0

        if not args.value or not args.value.strip():
            parser.error(f"{args.mode} 模式必须提供非空参数。")

        if args.mode == "sql":
            if not confirm_sql_in_terminal(args.value):
                print("已取消查询；数据库没有执行 SQL。")
                return 0
            result = execute_safe_readonly_query(
                args.db,
                args.value,
                max_rows=args.max_rows,
                timeout_seconds=args.timeout_seconds,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
            return 0

        result = run_database_agent(
            build_chat_model(),
            args.value,
            args.db,
            confirm_query=confirm_sql_in_terminal,
            max_rows=args.max_rows,
            timeout_seconds=args.timeout_seconds,
            max_tool_iterations=args.max_iterations,
        )
        _print_agent_trace(result)
        return 0 if result.final_message is not None else 3

    except ModelConfigurationError as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 1
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(
            f"输入或数据库操作失败（{type(exc).__name__}）：{exc}",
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
