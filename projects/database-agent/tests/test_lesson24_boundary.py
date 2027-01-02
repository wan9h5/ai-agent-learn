"""验证不应越过 Host 的请求绝不会到达 MCP。"""

import asyncio
import json

from app.lesson24 import execute_tool_call


def call(sql="SELECT 1"):
    return {"name": "query_database", "args": {"sql": sql}, "id": "test"}


def test_rejection_and_failed_approval_never_send_mcp_request():
    class NeverCall:
        async def call_tool(self, *_):
            raise AssertionError("不应发送 MCP 请求")

    def approval_error(_):
        raise RuntimeError("approval failed")

    async def run():
        for confirm, expected in ((None, "confirmation_required"), (lambda _: False, "human_rejected"), (approval_error, "confirmation_error"), (lambda _: "yes", "human_rejected")):
            result = await execute_tool_call(NeverCall(), call(), confirm)
            assert json.loads(result.content)["error"] == expected
    asyncio.run(run())


def test_transport_failure_converted_to_safe_tool_message():
    class OfflineClient:
        async def call_tool(self, *_):
            raise TimeoutError("internal details")

    async def run():
        result = await execute_tool_call(OfflineClient(), call(), lambda _: True)
        assert result.status == "error"
        assert json.loads(result.content)["error"] == "mcp_request_failed"
        assert "internal details" not in result.content
    asyncio.run(run())
