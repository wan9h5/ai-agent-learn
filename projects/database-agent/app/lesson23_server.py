"""S8-02：把已有数据库能力封装为可独立运行的 MCP Server。"""

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from pydantic import Field

from app.lesson10 import read_schema
from app.lesson12 import (
    DEFAULT_ALLOWED_TABLES,
    DEFAULT_MAX_ROWS,
    DEFAULT_QUERY_TIMEOUT_SECONDS,
    MAX_SQL_LENGTH,
    QueryTimeoutError,
    execute_safe_readonly_query,
)


DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data/mcp/lesson23-demo.db"


def build_server(db_path: Path) -> MCPServer:
    """创建 Server，并注册三种能力；此时不会执行 SQL。"""
    # 数据库路径由启动 Server 的可信操作者提供，不是 Tool 参数。
    db_path = db_path.resolve()
    mcp = MCPServer("database-readonly")

    @mcp.tool()
    def query_database(
        sql: Annotated[str, Field(
            min_length=1,
            max_length=MAX_SQL_LENGTH,
            description="基于数据库 Schema 的单条只读 SELECT/WITH SQL。",
        )],
    ) -> dict[str, Any]:
        """查询允许访问的 customers 和 orders 表；仅允许只读查询。"""
        try:
            # 复用第 12 课已有的安全执行器，不重新实现 SQL 安全规则。
            result = execute_safe_readonly_query(
                db_path,
                sql,
                allowed_tables=DEFAULT_ALLOWED_TABLES,
                max_rows=DEFAULT_MAX_ROWS,
                timeout_seconds=DEFAULT_QUERY_TIMEOUT_SECONDS,
            )
        except QueryTimeoutError as exc:
            raise ToolError("query_timeout：查询超时，已中断。") from exc
        except ValueError as exc:
            raise ToolError("invalid_sql：只允许非空的单条 SELECT/WITH。") from exc
        except sqlite3.Error as exc:
            # 不将内部 SQL 错误、数据库路径等细节直接暴露给 Client。
            raise ToolError("query_failed：查询失败，请检查 Schema、SQL 和权限。") from exc

        return {"ok": True, **result}

    @mcp.resource("database://schema", mime_type="application/json")
    def database_schema() -> str:
        """只返回允许访问的表、字段和关联关系，不读取业务记录。"""
        try:
            tables = [
                table for table in read_schema(db_path)
                if table["table"] in DEFAULT_ALLOWED_TABLES
            ]
        except sqlite3.Error as exc:
            raise ResourceError("无法读取数据库结构。") from exc

        # 外键也可能指向未授权表，返回前一并过滤。
        for table in tables:
            table["foreign_keys"] = [
                key for key in table["foreign_keys"]
                if key["table"] in DEFAULT_ALLOWED_TABLES
            ]
        return json.dumps(tables, ensure_ascii=False, indent=2)

    @mcp.prompt()
    def analyze_database(question: str) -> str:
        """根据分析问题生成可重复使用的提示词，不执行模型或 SQL。"""
        return (
            f"请分析以下数据库问题：{question}。"
            "先读取 database://schema，基于实际字段生成单条只读查询，"
            "使用 query_database 获取数据，根据实际结果回答，不编造数据。"
        )

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="启动只读数据库 MCP Server")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()

    server = build_server(args.db)
    # stdio 的 stdout 用于协议通信；普通服务端调试日志写 stderr。
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
