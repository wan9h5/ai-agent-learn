import json
import sqlite3

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from pydantic import ValidationError

from app.lesson11 import (
    build_database_tools,
    execute_readonly_query,
    initialize_demo_db,
    run_database_agent,
)


def test_query_returns_structured_rows_and_converts_cents_to_yuan(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    result = execute_readonly_query(
        path,
        """
        SELECT
            customers.name,
            COUNT(orders.id) AS order_count,
            ROUND(SUM(orders.amount_cents) / 100.0, 2) AS total_amount_yuan
        FROM customers
        LEFT JOIN orders ON orders.customer_id = customers.id
        GROUP BY customers.id, customers.name
        ORDER BY customers.id
        """,
    )

    assert result["columns"] == [
        "name",
        "order_count",
        "total_amount_yuan",
    ]
    assert result["rows"] == [
        {"name": "Alice", "order_count": 2, "total_amount_yuan": 387.0},
        {"name": "Bob", "order_count": 2, "total_amount_yuan": 144.0},
        {"name": "Chen", "order_count": 1, "total_amount_yuan": 199.0},
    ]
    assert result["row_count"] == 3
    assert result["truncated"] is False


def test_query_returns_column_names_when_no_rows_match(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    result = execute_readonly_query(
        path,
        "SELECT id, name FROM customers WHERE id = 999",
    )

    assert result["columns"] == ["id", "name"]
    assert result["rows"] == []
    assert result["row_count"] == 0
    assert result["truncated"] is False


def test_query_limits_rows_and_reports_truncation(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    result = execute_readonly_query(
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
        "DROP TABLE customers",
        "PRAGMA table_info(customers)",
        "ATTACH DATABASE ':memory:' AS other",
    ],
)
def test_query_rejects_non_select_statements(tmp_path, sql):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    with pytest.raises(ValueError, match="只允许"):
        execute_readonly_query(path, sql)


def test_authorizer_blocks_write_inside_with_statement(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    with pytest.raises(sqlite3.DatabaseError):
        execute_readonly_query(
            path,
            "WITH candidate AS (SELECT 1) DELETE FROM customers",
        )

    result = execute_readonly_query(
        path,
        "WITH candidate AS (SELECT 1 AS value) SELECT value FROM candidate",
    )
    assert result["rows"] == [{"value": 1}]


def test_sqlite_execute_rejects_multiple_statements(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)

    with pytest.raises(sqlite3.ProgrammingError):
        execute_readonly_query(
            path,
            "SELECT 1; DELETE FROM customers",
        )


def test_missing_database_is_not_created_by_read_only_query(tmp_path):
    path = tmp_path / "missing.db"

    with pytest.raises(sqlite3.OperationalError):
        execute_readonly_query(path, "SELECT 1")

    assert not path.exists()


def test_database_tools_require_schema_before_sql(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)
    schema_tool, sql_tool = build_database_tools(path)

    blocked = json.loads(sql_tool.invoke({"sql": "SELECT 1"}))
    assert blocked["ok"] is False
    assert blocked["error"]["type"] == "schema_required"

    schema_result = json.loads(schema_tool.invoke({}))
    assert schema_result["ok"] is True
    assert [table["table"] for table in schema_result["tables"]] == [
        "customers",
        "orders",
    ]

    query_result = json.loads(
        sql_tool.invoke({"sql": "SELECT COUNT(*) AS order_count FROM orders"})
    )
    assert query_result["ok"] is True
    assert query_result["rows"] == [{"order_count": 5}]


def test_database_tool_returns_sql_error_as_structured_result(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)
    schema_tool, sql_tool = build_database_tools(path)
    schema_tool.invoke({})

    result = json.loads(
        sql_tool.invoke({"sql": "SELECT missing_column FROM orders"})
    )

    assert result["ok"] is False
    assert result["error"]["type"] == "OperationalError"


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


def test_agent_reads_schema_executes_sql_and_returns_final_answer(tmp_path):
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
                "execute_readonly_sql",
                {
                    "sql": (
                        "SELECT COUNT(*) AS order_count, "
                        "ROUND(SUM(amount_cents) / 100.0, 2) AS total_yuan "
                        "FROM orders"
                    )
                },
                "call_sql_002",
            ),
        ],
    )
    final_answer = AIMessage(content="数据库中共有 5 笔订单，总金额为 730 元。")
    model = FakeModel([schema_call, sql_call, final_answer])

    result = run_database_agent(
        model,
        "统计订单总数和订单总金额，金额请按元展示。",
        path,
    )

    assert model.bound_tool_names == [
        "get_database_schema",
        "execute_readonly_sql",
    ]
    assert result.stop_reason == "completed"
    assert result.tool_round_count == 2
    assert result.tool_call_count == 2
    assert result.answer == "数据库中共有 5 笔订单，总金额为 730 元。"

    second_invocation = model.invocations[1]
    assert isinstance(second_invocation[-1], ToolMessage)
    assert second_invocation[-1].tool_call_id == "call_schema_001"

    third_invocation = model.invocations[2]
    assert isinstance(third_invocation[-1], ToolMessage)
    assert third_invocation[-1].tool_call_id == "call_sql_002"
    sql_result = json.loads(third_invocation[-1].content)
    assert sql_result["ok"] is True
    assert sql_result["rows"] == [
        {"order_count": 5, "total_yuan": 730.0}
    ]


def test_sql_input_schema_rejects_extra_fields(tmp_path):
    path = tmp_path / "demo.db"
    initialize_demo_db(path)
    _, sql_tool = build_database_tools(path)

    with pytest.raises(ValidationError):
        sql_tool.invoke(
            {
                "sql": "SELECT 1",
                "db_path": str(path),
            }
        )
