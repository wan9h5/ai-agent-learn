"""S8-01：CLI Host 通过真实 MCP Client 发现并访问三种能力。"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters, stdio_client


# Host 启动指定的本地 Server 子进程，固定使用当前 Python 环境。
SERVER_PARAMS = StdioServerParameters(
    command=sys.executable,
    args=["-m", "app.lesson22_server"],
    cwd=Path(__file__).resolve().parents[1],
)


def print_result(method: str, result) -> None:
    """用实际 SDK 返回值观察对应的协议结果（不是伪造的报文）。"""
    print(f"\n[{method}]")
    print(json.dumps(result.model_dump(mode="json", by_alias=True, exclude_none=True),
                     ensure_ascii=False, indent=2))


async def run_demo(metric: str) -> None:
    """连接 → 发现 → 使用三种能力 → 关闭连接，不调用模型。"""
    async with Client(stdio_client(SERVER_PARAMS), read_timeout_seconds=15) as client:
        # SDK 在进入上下文时建立连接，并处理协议版本和能力协商。
        print(f"[connect] protocol={client.protocol_version}")
        print_result("server capabilities", client.server_capabilities)

        # Discovery：先知道 Server 提供什么，再决定使用什么。
        print_result("tools/list", await client.list_tools())
        print_result("resources/list", await client.list_resources())
        print_result("prompts/list", await client.list_prompts())

        # 本课由 Host 固定选择，真实 Agent 的模型选择与工具适配留到第 24 课。
        print_result("tools/call", await client.call_tool(
            "lookup_metric", {"metric": metric}
        ))
        print_result("resources/read", await client.read_resource("metrics://catalog"))
        print_result("prompts/get", await client.get_prompt(
            "explain_metric", {"metric": metric}
        ))

    print("\n[disconnect] MCP 连接已关闭。")


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP 最小真实通信演示")
    parser.add_argument("metric", nargs="?", default="订单数", help="指标名称")
    args = parser.parse_args()
    if not args.metric.strip():
        parser.error("指标名称不能为空。")

    asyncio.run(run_demo(args.metric.strip()))


if __name__ == "__main__":
    main()
