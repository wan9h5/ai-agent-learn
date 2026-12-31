"""S8-01：暴露 Tool、Resource、Prompt 的最小 MCP Server。"""

import json
from typing import Any

from mcp.server import MCPServer

from app.lesson08 import METRIC_CATALOG, lookup_metric_definition

# 服务端仅暴露显式注册的能力，不需要 LLM 或数据库连接。
mcp = MCPServer("metric-demo")


@mcp.tool()
def lookup_metric(metric: str) -> dict[str, Any]:
    """查询已有指标的定义、计算口径和来源表，不查询实际业务数据。"""
    # 复用第 8 课的真实工具及其业务参数校验，将 JSON 字符串转换为 MCP 结构化结果。
    return json.loads(lookup_metric_definition.invoke({"metric": metric}))


@mcp.resource("metrics://catalog", mime_type="application/json")
def metric_catalog() -> str:
    """读取第 8 课已有的完整指标目录。"""
    # 资源返回给 Host 的上下文，与工具所查询的指标使用同一份数据。
    return json.dumps(METRIC_CATALOG, ensure_ascii=False, indent=2)


@mcp.prompt()
def explain_metric(metric: str) -> str:
    """生成一条可复用的指标解释提示词。"""
    return f"请解释{metric}的定义、计算口径和来源表，并区分指标定义与真实统计数据。"


if __name__ == "__main__":
    # stdio 的 stdout 用于协议消息；不要在 Server 里向 stdout 随意 print。
    mcp.run(transport="stdio")
