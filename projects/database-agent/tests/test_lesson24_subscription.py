"""真实 stdio 订阅流，不使用模拟通知或轮询。"""

import asyncio

from mcp import Client, stdio_client
from mcp.client.subscriptions import ResourcesListChanged, ResourceUpdated, ToolsListChanged

from app.lesson24_subscription import (
    DemoCache, build_server_params, read_content, read_resources, read_tools, refresh_cache,
)
from app.lesson24_subscription_server import REPORT_URI, STATUS_URI


def test_real_notification_updates_cache():
    async def run():
        async with Client(stdio_client(build_server_params()), read_timeout_seconds=15) as client:
            async with client.listen(
                tools_list_changed=True, resources_list_changed=True, resource_subscriptions=[STATUS_URI]
            ) as sub:
                assert sub.honored.tools_list_changed
                assert sub.honored.resources_list_changed
                assert STATUS_URI in sub.honored.resource_subscriptions
                cache = DemoCache(await read_tools(client), await read_resources(client), await read_content(client, STATUS_URI))
                assert set(cache.tools) == {"change_demo"}
                assert cache.resources == [STATUS_URI]
                assert cache.content == "version 1"

                async def change(operation, event_type):
                    result = await client.call_tool("change_demo", {"operation": operation})
                    assert not result.is_error
                    event = await asyncio.wait_for(anext(sub), 10)
                    assert isinstance(event, event_type)
                    await refresh_cache(client, cache, event)
                    return event

                await change("enable_tool", ToolsListChanged)
                assert set(cache.tools) == {"change_demo", "report"}
                assert cache.tools["report"]["type"] == "object"
                assert not (await client.call_tool("report", {})).is_error
                await change("disable_tool", ToolsListChanged)
                assert set(cache.tools) == {"change_demo"}
                await change("add_resource", ResourcesListChanged)
                assert set(cache.resources) == {STATUS_URI, REPORT_URI}
                assert await read_content(client, REPORT_URI) == "report resource"
                before = cache.resources.copy()
                event = await change("update_content", ResourceUpdated)
                assert event.uri == STATUS_URI
                assert cache.content == "version 2"
                assert cache.resources == before
                assert cache.resources == await read_resources(client)
                assert cache.content == await read_content(client, STATUS_URI)

    asyncio.run(run())


def test_unsubscribed_resource_notification_is_not_received():
    async def run():
        async with Client(stdio_client(build_server_params()), read_timeout_seconds=15) as client:
            # No listener yet: changes must not be replayed by a later subscription.
            assert not (await client.call_tool("change_demo", {"operation": "add_resource"})).is_error
            async with client.listen(tools_list_changed=True) as sub:
                assert not (await client.call_tool("change_demo", {"operation": "update_content"})).is_error
                assert not (await client.call_tool("change_demo", {"operation": "enable_tool"})).is_error
                event = await asyncio.wait_for(anext(sub), 10)
                assert isinstance(event, ToolsListChanged)
                # The unchanged filter does not refresh resources; explicit refetch still sees them.
                assert await read_content(client, STATUS_URI) == "version 2"
                assert REPORT_URI in await read_resources(client)

    asyncio.run(run())
