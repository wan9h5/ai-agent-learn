"""独立的本地通知实验 Server：不连接数据库，不提供真实业务写入。"""

from typing import Literal

from mcp.server.mcpserver import Context, MCPServer


STATUS_URI = "demo://status"
REPORT_URI = "demo://report"


def build_server() -> MCPServer:
    mcp = MCPServer("subscription-demo")
    status = "version 1"
    report_tool_enabled = False
    report_resource_added = False

    @mcp.resource(STATUS_URI)
    def read_status() -> str:
        return status

    def report() -> str:
        """读取演示报告。"""
        return "report ready"

    @mcp.tool()
    async def change_demo(
        operation: Literal["enable_tool", "disable_tool", "add_resource", "update_content"],
        ctx: Context,
    ) -> str:
        """仅允许演示预设变更，先改变真实注册状态或正文，再发布通知。"""
        nonlocal status, report_tool_enabled, report_resource_added
        if operation == "enable_tool" and not report_tool_enabled:
            mcp.add_tool(report)
            report_tool_enabled = True
            await ctx.notify_tools_changed()
        elif operation == "disable_tool" and report_tool_enabled:
            mcp.remove_tool("report")
            report_tool_enabled = False
            await ctx.notify_tools_changed()
        elif operation == "add_resource" and not report_resource_added:
            # 装饰器在调用时进行注册，因此 list_resources 会真的多出一个 URI。
            @mcp.resource(REPORT_URI)
            def read_report() -> str:
                return "report resource"

            report_resource_added = True
            await ctx.notify_resources_changed()
        elif operation == "update_content" and status != "version 2":
            status = "version 2"
            # URI、名称和描述不变，因此只通知正文变化。
            await ctx.notify_resource_updated(STATUS_URI)
        else:
            return "no change"
        return "changed"

    return mcp


if __name__ == "__main__":
    build_server().run(transport="stdio")
