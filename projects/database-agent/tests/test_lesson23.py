"""真实 stdio 集成测试：受控 SQLite 查询与错误边界。"""

import asyncio
import json
import sqlite3

from mcp import Client, stdio_client

from app.lesson11 import initialize_demo_db
from app.lesson23 import build_server_params
from app.lesson12 import MAX_SQL_LENGTH


def test_discovery_schema_prompt_and_real_query(tmp_path):
    db_path = tmp_path / "demo.db"
    initialize_demo_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE private_notes (secret TEXT)")

    async def run():
        async with Client(stdio_client(build_server_params(db_path)), read_timeout_seconds=15) as client:
            tools = (await client.list_tools()).tools
            assert [tool.name for tool in tools] == ["query_database"]
            schema = tools[0].input_schema
            assert set(schema["properties"]) == {"sql"}
            assert schema["properties"]["sql"]["type"] == "string"
            assert schema["properties"]["sql"]["maxLength"] == MAX_SQL_LENGTH
            assert schema["required"] == ["sql"]

            resources = (await client.list_resources()).resources
            assert "database://schema" in [str(item.uri) for item in resources]
            resource = await client.read_resource("database://schema")
            tables = json.loads(resource.contents[0].text)
            assert {table["table"] for table in tables} == {"customers", "orders"}

            prompts = (await client.list_prompts()).prompts
            assert "analyze_database" in [item.name for item in prompts]
            prompt = await client.get_prompt("analyze_database", {"question": "销售额是多少？"})
            assert "销售额是多少？" in prompt.messages[0].content.text

            result = await client.call_tool(
                "query_database", {"sql": "SELECT COUNT(*) AS order_count FROM orders"}
            )
            assert not result.is_error
            data = result.structured_content
            assert data["ok"] is True
            assert data["rows"] == [{"order_count": 5}]
            assert data["max_rows"] == 100
            assert data["timeout_seconds"] == 3.0

    asyncio.run(run())


def test_invalid_arguments_and_unsafe_queries_are_rejected(tmp_path):
    db_path = tmp_path / "demo.db"
    initialize_demo_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE private_notes (secret TEXT)")

    async def run():
        async with Client(stdio_client(build_server_params(db_path)), read_timeout_seconds=15) as client:
            for arguments in (
                {},
                {"sql": 123},
                {"sql": ""},
                {"sql": " "},
                {"sql": "SELECT " + "x" * MAX_SQL_LENGTH},
                {"sql": "DELETE FROM orders"},
                {"sql": "WITH x AS (SELECT 1) DELETE FROM orders"},
                {"sql": "SELECT * FROM private_notes"},
                {"sql": "SELECT 1; DELETE FROM orders"},
            ):
                result = await client.call_tool("query_database", arguments)
                assert result.is_error, arguments

    asyncio.run(run())
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone() == (5,)


def test_discovery_does_not_create_database_and_missing_db_is_error(tmp_path):
    db_path = tmp_path / "missing.db"

    async def run():
        async with Client(stdio_client(build_server_params(db_path)), read_timeout_seconds=15) as client:
            assert (await client.list_tools()).tools[0].name == "query_database"
            assert not db_path.exists()
            result = await client.call_tool("query_database", {"sql": "SELECT * FROM orders"})
            assert result.is_error

    asyncio.run(run())
    assert not db_path.exists()
