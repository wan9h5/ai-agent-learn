"""S8-03 补充实验：真实订阅、通知和应用层缓存更新。"""

import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters, stdio_client
from mcp.client.subscriptions import ResourcesListChanged, ResourceUpdated, ToolsListChanged

from app.lesson24_subscription_server import STATUS_URI


@dataclass
class DemoCache:
    tools: dict[str, dict[str, Any]]
    resources: list[str]
    content: str


def build_server_params() -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.lesson24_subscription_server"],
        cwd=Path(__file__).resolve().parents[1],
    )


async def read_tools(client: Client) -> dict[str, dict[str, Any]]:
    result = await client.list_tools(cache_mode="refresh")
    return {tool.name: tool.input_schema for tool in result.tools}


async def read_resources(client: Client) -> list[str]:
    result = await client.list_resources(cache_mode="refresh")
    return [str(resource.uri) for resource in result.resources]


async def read_content(client: Client, uri: str) -> str:
    result = await client.read_resource(uri, cache_mode="refresh")
    return result.contents[0].text


async def refresh_cache(client: Client, cache: DemoCache, event: Any) -> None:
    """通知只表示哪里变了；重新请求才得到新的目录或正文。"""
    if isinstance(event, ToolsListChanged):
        cache.tools = await read_tools(client)
    elif isinstance(event, ResourcesListChanged):
        cache.resources = await read_resources(client)
    elif isinstance(event, ResourceUpdated) and event.uri == STATUS_URI:
        cache.content = await read_content(client, event.uri)


async def run_demo(client: Client) -> DemoCache:
    # 先建立订阅、等待 ack，再读取初始快照，避免快照与监听之间的空窗。
    async with client.listen(
        tools_list_changed=True,
        resources_list_changed=True,
        resource_subscriptions=[STATUS_URI],
    ) as sub:
        print("[订阅确认]", sub.honored)
        print("[订阅 ID]", sub.subscription_id)
        cache = DemoCache(await read_tools(client), await read_resources(client), await read_content(client, STATUS_URI))
        print("[初始缓存]", cache)

        # 每次只做一个受控变更，等待对应的协议事件，再从 Server 重新读取。
        # 常驻应用可以将 async for event in sub 放到独立后台任务；本课按顺序演示。
        for operation, expected in (
            ("enable_tool", ToolsListChanged),
            ("disable_tool", ToolsListChanged),
            ("add_resource", ResourcesListChanged),
            ("update_content", ResourceUpdated),
        ):
            result = await client.call_tool("change_demo", {"operation": operation})
            if result.is_error:
                raise RuntimeError(f"演示变更失败：{operation}")
            event = await asyncio.wait_for(anext(sub), timeout=10)
            if not isinstance(event, expected):
                raise RuntimeError(f"没有收到预期事件：{expected.__name__}")
            print(f"\n[{operation}] 收到真实通知：{event!r}")
            print("[刷新前]", cache)
            await refresh_cache(client, cache, event)
            print("[刷新后]", cache)

    # 退出 listen 关闭订阅；外层 Client 退出时关闭连接和子进程。
    return cache


async def main() -> None:
    async with Client(stdio_client(build_server_params()), read_timeout_seconds=15) as client:
        await run_demo(client)


if __name__ == "__main__":
    asyncio.run(main())
