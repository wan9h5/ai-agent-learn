"""真实 MCP stdio 集成测试，不调用 LLM 或外部服务。"""

import asyncio

from mcp import Client, stdio_client

from app.lesson22 import SERVER_PARAMS


def test_discover_and_use_all_three_primitives():
    async def run():
        async with Client(stdio_client(SERVER_PARAMS), read_timeout_seconds=15) as client:
            assert client.protocol_version
            assert client.server_capabilities.tools is not None
            assert client.server_capabilities.resources is not None
            assert client.server_capabilities.prompts is not None

            tools = (await client.list_tools()).tools
            tool = next(item for item in tools if item.name == "lookup_metric")
            assert "metric" in tool.input_schema["properties"]

            resources = (await client.list_resources()).resources
            assert "metrics://catalog" in [str(item.uri) for item in resources]

            prompts = (await client.list_prompts()).prompts
            assert "explain_metric" in [item.name for item in prompts]

            result = await client.call_tool("lookup_metric", {"metric": "订单数"})
            assert not result.is_error
            assert result.structured_content["ok"] is True
            assert result.structured_content["calculation"] == "COUNT(orders.id)"

            resource = await client.read_resource("metrics://catalog")
            assert "订单数" in resource.contents[0].text

            prompt = await client.get_prompt("explain_metric", {"metric": "订单数"})
            assert prompt.messages[0].role == "user"
            assert "订单数" in prompt.messages[0].content.text

    asyncio.run(run())


def test_unsupported_metric_is_a_business_result():
    async def run():
        async with Client(stdio_client(SERVER_PARAMS), read_timeout_seconds=15) as client:
            result = await client.call_tool("lookup_metric", {"metric": "不存在的指标"})
            # 通信与工具执行成功，业务层返回不支持该指标；不是协议故障。
            assert not result.is_error
            assert result.structured_content["ok"] is False
            assert result.structured_content["error"] == "unsupported_metric"

    asyncio.run(run())
