import json
import sqlite3

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from app.lesson11 import initialize_demo_db
from app.lesson12 import (
    DEFAULT_ALLOWED_TABLES,
    QueryTimeoutError,
    build_safe_database_tools,
    execute_safe_readonly_query,
    run_database_agent,
)


def test_safe_query_returns_rows_and_execution_metadata(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    result = execute_safe_readonly_query(
        path,
        """
        SELECT
            customers.name,
            COUNT(orders.id) AS order_count,
            ROUND(SUM(orders.amount_cents) / 100.0, 2) AS total_yuan
        FROM customers
        LEFT JOIN orders ON orders.customer_id = customers.id
        GROUP BY customers.id, customers.name
        ORDER BY customers.id
        """,
    )

    assert result["columns"] == ["name", "order_count", "total_yuan"]
    assert result["rows"] == [
        {"name": "Alice", "order_count": 2, "total_yuan": 387.0},
        {"name": "Bob", "order_count": 2, "total_yuan": 144.0},
        {"name": "Chen", "order_count": 1, "total_yuan": 199.0},
    ]
    assert result["row_count"] == 3
    assert result["truncated"] is False
    assert result["execution_time_ms"] >= 0
    assert result["timeout_seconds"] == 3.0


def test_query_limits_rows_and_reports_truncation(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    result = execute_safe_readonly_query(
        path,
        "SELECT id, amount_cents FROM orders ORDER BY id",
        max_rows=2,
    )

    assert result["row_count"] == 2
    assert len(result["rows"]) == 2
    assert result["truncated"] is True
    assert result["max_rows"] == 2


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM customers",
        "UPDATE customers SET name = 'changed'",
        "INSERT INTO customers (id, name) VALUES (99, 'new')",
        "REPLACE INTO customers (id, name) VALUES (99, 'new')",
        "DROP TABLE customers",
        "PRAGMA table_info(customers)",
        "ATTACH DATABASE ':memory:' AS other",
        "DETACH DATABASE other",
    ],
)
def test_non_select_sql_is_rejected_before_execution(tmp_path, sql):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    with pytest.raises(ValueError, match="只允许"):
        execute_safe_readonly_query(path, sql)


def test_authorizer_blocks_write_inside_with_statement(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    with pytest.raises(sqlite3.DatabaseError):
        execute_safe_readonly_query(
            path,
            "WITH candidate AS (SELECT 1) DELETE FROM customers",
        )

    result = execute_safe_readonly_query(
        path,
        "WITH candidate AS (SELECT 1 AS value) SELECT value FROM candidate",
    )
    assert result["rows"] == [{"value": 1}]


def test_authorizer_blocks_tables_outside_backend_allowlist(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE secrets (value TEXT)")
        conn.execute("INSERT INTO secrets (value) VALUES ('private')")
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(sqlite3.DatabaseError):
        execute_safe_readonly_query(path, "SELECT value FROM secrets")

    with pytest.raises(sqlite3.DatabaseError):
        execute_safe_readonly_query(path, "SELECT name FROM sqlite_schema")


def test_authorizer_blocks_dangerous_sql_functions(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    with pytest.raises(sqlite3.DatabaseError):
        execute_safe_readonly_query(
            path,
            "SELECT load_extension('not-a-real-extension')",
        )


def test_sqlite_execute_rejects_multiple_statements(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    with pytest.raises(sqlite3.ProgrammingError):
        execute_safe_readonly_query(path, "SELECT 1; SELECT 2")


def test_missing_database_is_not_created_by_read_only_query(tmp_path):
    path = tmp_path / "missing.db"

    with pytest.raises(sqlite3.OperationalError):
        execute_safe_readonly_query(path, "SELECT 1")

    assert not path.exists()


def test_query_timeout_interrupts_expensive_query(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    conn = sqlite3.connect(path)
    try:
        # Add enough approved rows to make the three-way cross join expensive.
        conn.executemany(
            """
            INSERT INTO orders (id, customer_id, amount_cents, created_at)
            VALUES (?, 1, 100, '2026-12-01')
            """,
            (
                (order_id,)
                for order_id in range(100, 2100)
            ),
        )
        conn.commit()
    finally:
        conn.close()

    expensive_sql = """
        SELECT COUNT(*)
        FROM orders AS first_order
        CROSS JOIN orders AS second_order
        CROSS JOIN orders AS third_order
    """

    with pytest.raises(QueryTimeoutError, match="执行时限"):
        execute_safe_readonly_query(
            path,
            expensive_sql,
            timeout_seconds=0.001,
        )


def test_query_limits_reject_invalid_values(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    with pytest.raises(ValueError, match="max_rows"):
        execute_safe_readonly_query(path, "SELECT 1", max_rows=0)

    with pytest.raises(ValueError, match="max_rows"):
        execute_safe_readonly_query(path, "SELECT 1", max_rows=1001)

    with pytest.raises(ValueError, match="timeout_seconds"):
        execute_safe_readonly_query(path, "SELECT 1", timeout_seconds=0)

    with pytest.raises(ValueError, match="timeout_seconds"):
        execute_safe_readonly_query(path, "SELECT 1", timeout_seconds=31)


def test_schema_tool_exposes_only_backend_allowed_tables(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE secrets (value TEXT)")
        conn.commit()
    finally:
        conn.close()

    schema_tool, _ = build_safe_database_tools(path)
    result = json.loads(schema_tool.invoke({}))

    assert result["ok"] is True
    assert {table["table"] for table in result["tables"]} == set(
        DEFAULT_ALLOWED_TABLES
    )
    assert "secrets" not in {
        table["table"] for table in result["tables"]
    }


def test_sql_tool_requires_schema_before_requesting_approval(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)
    confirmation_calls = []

    _, sql_tool = build_safe_database_tools(
        path,
        confirm_query=lambda sql: confirmation_calls.append(sql) or True,
    )

    result = json.loads(sql_tool.invoke({"sql": "SELECT 1"}))

    assert result["ok"] is False
    assert result["error"]["type"] == "schema_required"
    assert confirmation_calls == []


def test_sql_tool_fails_closed_when_no_confirmation_callback_is_configured(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)
    schema_tool, sql_tool = build_safe_database_tools(path)
    schema_tool.invoke({})

    result = json.loads(sql_tool.invoke({"sql": "SELECT COUNT(*) AS total FROM orders"}))

    assert result["ok"] is False
    assert result["error"]["type"] == "confirmation_required"


def test_sql_tool_returns_human_rejection_without_executing_query(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)
    confirmation_calls = []
    schema_tool, sql_tool = build_safe_database_tools(
        path,
        confirm_query=lambda sql: confirmation_calls.append(sql) or False,
    )
    schema_tool.invoke({})

    result = json.loads(
        sql_tool.invoke({"sql": "SELECT COUNT(*) AS total FROM orders"})
    )

    assert result["ok"] is False
    assert result["error"]["type"] == "human_rejected"
    assert confirmation_calls == ["SELECT COUNT(*) AS total FROM orders"]


def test_sql_tool_executes_only_after_positive_human_confirmation(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)
    confirmation_calls = []
    schema_tool, sql_tool = build_safe_database_tools(
        path,
        confirm_query=lambda sql: confirmation_calls.append(sql) or True,
    )
    schema_tool.invoke({})

    result = json.loads(
        sql_tool.invoke({"sql": "SELECT COUNT(*) AS total FROM orders"})
    )

    assert result["ok"] is True
    assert result["rows"] == [{"total": 5}]
    assert len(confirmation_calls) == 1


def test_sql_tool_returns_timeout_as_structured_tool_result(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    conn = sqlite3.connect(path)
    try:
        conn.executemany(
            """
            INSERT INTO orders (id, customer_id, amount_cents, created_at)
            VALUES (?, 1, 100, '2026-12-01')
            """,
            ((order_id,) for order_id in range(100, 2100)),
        )
        conn.commit()
    finally:
        conn.close()

    schema_tool, sql_tool = build_safe_database_tools(
        path,
        confirm_query=lambda sql: True,
        timeout_seconds=0.001,
    )
    schema_tool.invoke({})

    result = json.loads(
        sql_tool.invoke(
            {
                "sql": (
                    "SELECT COUNT(*) FROM orders AS a "
                    "CROSS JOIN orders AS b CROSS JOIN orders AS c"
                )
            }
        )
    )

    assert result["ok"] is False
    assert result["error"]["type"] == "query_timeout"


def _tool_call(name, args, call_id):
    return {
        "name": name,
        "args": args,
        "id": call_id,
        "type": "tool_call",
    }


class FakeBoundModel:
    def __init__(self, owner):
        self.owner = owner

    def invoke(self, messages):
        self.owner.invocations.append(list(messages))
        if not self.owner.responses:
            raise AssertionError("没有预设下一次模型响应。")
        return self.owner.responses.pop(0)


class FakeModel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.invocations = []
        self.bound_tool_names = []

    def bind_tools(self, tools):
        self.bound_tool_names = [selected_tool.name for selected_tool in tools]
        return FakeBoundModel(self)


def test_agent_reads_schema_requests_approval_executes_sql_and_answers(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    schema_call = AIMessage(
        content="",
        tool_calls=[
            _tool_call("get_database_schema", {}, "call_schema_001"),
        ],
    )
    sql_call = AIMessage(
        content="",
        tool_calls=[
            _tool_call(
                "execute_approved_readonly_sql",
                {"sql": "SELECT COUNT(*) AS order_count FROM orders"},
                "call_sql_002",
            ),
        ],
    )
    final_answer = AIMessage(content="数据库中共有 5 笔订单。")
    model = FakeModel([schema_call, sql_call, final_answer])
    approved_sql = []

    result = run_database_agent(
        model,
        "统计数据库中的订单数量。",
        path,
        confirm_query=lambda sql: approved_sql.append(sql) or True,
    )

    assert model.bound_tool_names == [
        "get_database_schema",
        "execute_approved_readonly_sql",
    ]
    assert result.stop_reason == "completed"
    assert result.tool_round_count == 2
    assert result.tool_call_count == 2
    assert result.answer == "数据库中共有 5 笔订单。"
    assert approved_sql == ["SELECT COUNT(*) AS order_count FROM orders"]

    second_invocation = model.invocations[1]
    assert isinstance(second_invocation[-1], ToolMessage)
    assert second_invocation[-1].tool_call_id == "call_schema_001"

    third_invocation = model.invocations[2]
    assert isinstance(third_invocation[-1], ToolMessage)
    assert third_invocation[-1].tool_call_id == "call_sql_002"
    sql_result = json.loads(third_invocation[-1].content)
    assert sql_result["ok"] is True
    assert sql_result["rows"] == [{"order_count": 5}]


def test_agent_receives_human_rejection_as_tool_message(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    schema_call = AIMessage(
        content="",
        tool_calls=[
            _tool_call("get_database_schema", {}, "call_schema_010"),
        ],
    )
    sql_call = AIMessage(
        content="",
        tool_calls=[
            _tool_call(
                "execute_approved_readonly_sql",
                {"sql": "SELECT COUNT(*) AS order_count FROM orders"},
                "call_sql_020",
            ),
        ],
    )
    final_answer = AIMessage(content="你拒绝了本次查询，因此没有读取订单数据。")
    model = FakeModel([schema_call, sql_call, final_answer])

    result = run_database_agent(
        model,
        "统计数据库中的订单数量。",
        path,
        confirm_query=lambda sql: False,
    )

    assert result.answer == "你拒绝了本次查询，因此没有读取订单数据。"
    rejection = result.iterations[1].tool_messages[0]
    rejection_payload = json.loads(rejection.content)
    assert rejection_payload["error"]["type"] == "human_rejected"
