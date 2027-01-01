"""S8-02：用真实 MCP Client 调试 Server，不使用 LLM。"""

import argparse
import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters, stdio_client

from app.lesson22 import print_result
from app.lesson23_server import DEFAULT_DB_PATH


def build_server_params(db_path: Path) -> StdioServerParameters:
    """固定 Server 模块及 Python 环境，传入可信的启动配置。"""
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.lesson23_server", "--db", str(db_path.resolve())],
        cwd=Path(__file__).resolve().parents[1],
    )


async def run_demo(db_path: Path, sql: str) -> None:
    """发现并调试真实 Server 的 Tool、Resource、Prompt。"""
    params = build_server_params(db_path)
    async with Client(stdio_client(params), read_timeout_seconds=15) as client:
        print_result("tools/list", await client.list_tools())
        print_result("resources/list", await client.list_resources())
        print_result("prompts/list", await client.list_prompts())

        print_result("resources/read", await client.read_resource("database://schema"))
        print_result("prompts/get", await client.get_prompt(
            "analyze_database", {"question": "一共有多少订单？"}
        ))

        result = await client.call_tool("query_database", {"sql": sql})
        print_result("tools/call", result)
        print(f"\n[tool status] is_error={result.is_error}")


def main() -> None:
    parser = argparse.ArgumentParser(description="调试只读数据库 MCP Server")
    parser.add_argument("sql", nargs="?", default="SELECT COUNT(*) AS order_count FROM orders")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()

    asyncio.run(run_demo(args.db, args.sql))


if __name__ == "__main__":
    main()
