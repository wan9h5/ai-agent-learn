"""真实 MCP/SQLite 集成；模型使用固定 AIMessage，不访问外部 API。"""

import asyncio
import json
import sqlite3

from langchain_core.messages import AIMessage, ToolMessage
from mcp import Client, stdio_client

from app.lesson11 import initialize_demo_db
from app.lesson23 import build_server_params
from app.lesson24 import execute_tool_call, run_agent


def make_call(name="query_database", args=None):
    return {"name": name, "args": args if args is not None else {"sql": "SELECT COUNT(*) AS n FROM orders"}, "id": "call_1", "type": "tool_call"}


class FixedModel:
    """只替换 LLM 外部调用；消息、MCP Server 与数据库都是真实代码。"""

    def __init__(self, call):
        self.call = call
        self.tools = None
        self.received = None

    def bind_tools(self, tools):
        self.tools = tools
        return self

    async def ainvoke(self, messages):
        if len(messages) == 2:
            return AIMessage(content="", tool_calls=[self.call])
        self.received = messages[-1]
        return AIMessage(content="已根据结果回答")


def test_real_agent_query(tmp_path):
    db = tmp_path / "demo.db"
    initialize_demo_db(db)

    async def run():
        model = FixedModel(make_call())
        approved = []

        def confirm(sql):
            approved.append(sql)
            return True

        async with Client(stdio_client(build_server_params(db)), read_timeout_seconds=15) as client:
            messages = await run_agent(client, model, "一共有多少订单？", confirm)
        assert model.tools[0]["function"]["name"] == "query_database"
        assert model.tools[0]["function"]["parameters"]["required"] == ["sql"]
        assert "orders" in messages[1].content
        assert approved == ["SELECT COUNT(*) AS n FROM orders"]
        result = model.received
        assert isinstance(result, ToolMessage)
        assert result.tool_call_id == "call_1"
        assert json.loads(result.content)["rows"] == [{"n": 5}]
        assert messages[-1].content == "已根据结果回答"

    asyncio.run(run())


def test_host_and_server_security(tmp_path):
    db = tmp_path / "demo.db"
    initialize_demo_db(db)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE private_notes (secret TEXT)")

    async def run():
        async with Client(stdio_client(build_server_params(db)), read_timeout_seconds=15) as client:
            for call, approve, expected in (
                (make_call(name="other"), lambda _: True, "tool_not_allowed"),
                (make_call(args={"sql": "SELECT 1", "approved": True}), lambda _: True, "invalid_arguments"),
                (make_call(args={"sql": 7}), lambda _: True, "invalid_arguments"),
                (make_call(args={"sql": "DELETE FROM orders"}), lambda _: True, "invalid_sql"),
                (make_call(), None, "confirmation_required"),
                (make_call(), lambda _: False, "human_rejected"),
                (make_call(args={"sql": "SELECT * FROM private_notes"}), lambda _: True, "mcp_tool_error"),
            ):
                result = await execute_tool_call(client, call, approve)
                assert result.status == "error"
                assert json.loads(result.content)["error"] == expected
                assert result.tool_call_id == "call_1"
            model = FixedModel(make_call())
            messages = await run_agent(client, model, "查询订单", lambda _: False)
            assert json.loads(messages[-2].content)["error"] == "human_rejected"
            assert len([m for m in messages if isinstance(m, ToolMessage)]) == 1

    asyncio.run(run())
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone() == (5,)
