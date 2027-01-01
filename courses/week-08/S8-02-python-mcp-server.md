# S8-02（第 23 课）：使用 Python MCP SDK 编写 MCP Server

## 学习目标与前置知识

第 22 课认识 MCP 的 Host、Client、Server 和三种能力。本节转向 Server 实现：把第 10～12 课已有的 SQLite 业务函数注册为 MCP 能力，让客户端真正查询示例数据库，不使用 LLM。第 24 课再将这些工具适配给 Agent。

| 术语 | 中文 | 本节含义 |
| --- | --- | --- |
| MCPServer | MCP 服务端 | 创建服务实例、管理注册和协议请求 |
| Handler | 处理函数 | 真正接收请求参数、执行业务逻辑的函数 |
| Decorator | 装饰器 | 将 Python 函数注册为协议能力 |
| Input Schema | 输入模式 | 描述工具参数名称、类型和约束的 JSON Schema |
| Structured Output | 结构化输出 | 客户端可直接读取的 structuredContent |
| Inspector | 检查器 | 独立连接、发现和调试 MCP Server 的开发工具 |

## 23.1 文件与执行顺序

- [app/lesson23_server.py](../../projects/database-agent/app/lesson23_server.py)：本节主文件，注册一个真实只读 SQL Tool、一个 Schema Resource、一个 Prompt。
- [app/lesson23.py](../../projects/database-agent/app/lesson23.py)：真实 stdio Client 调试入口，复用第 22 课 print_result。
- [app/lesson10.py](../../projects/database-agent/app/lesson10.py)：读取实际数据库结构。
- [app/lesson11.py](../../projects/database-agent/app/lesson11.py)：初始化固定教学数据（显式执行初始化命令，不在 Server 中执行）。
- [app/lesson12.py](../../projects/database-agent/app/lesson12.py)：复用只读 SQL 验证、表白名单、SQLite Authorizer、超时及最大行数控制。
- [tests/test_lesson23.py](../../projects/database-agent/tests/test_lesson23.py)：真实 stdio 集成验证；课堂只用 CLI/print 演示，不讲测试代码。

```mermaid
sequenceDiagram
    participant C as CLI / Inspector
    participant S as MCP Server
    participant B as 第10/12课业务函数
    participant D as SQLite
    C->>S: 启动、协商协议
    S->>S: build_server 注册能力
    C->>S: tools/list
    S-->>C: query_database + 参数 Schema（未执行 SQL）
    C->>S: resources/read(database://schema)
    S->>B: read_schema(db_path)
    B->>D: 读取数据库元数据
    D-->>C: 经 Server 过滤后的 Schema
    C->>S: tools/call(query_database, sql)
    S->>B: execute_safe_readonly_query(db_path, sql, ...)
    B->>D: 只读连接及授权检查
    D-->>B: 查询行
    B-->>S: dict
    S-->>C: content / structuredContent 或 isError
```

先完整展示 build_server()，再按录制大纲逐个解释 Server 初始化、Tool、参数 Schema、Resource、Prompt、返回结果、启动与调试、错误处理。最后按实际 Client 执行链路观察结果。

## 23.2 Server 初始化和注册

build_server(db_path) 创建 MCPServer("database-readonly")；db_path 是启动者提供、服务端固定的配置。将装饰器定义在函数中，是为了绑定这个 DB 路径并可在本地调试/测试使用不同的可信教学数据库；不需要全局修改运行配置，也不会在注册时连接数据库。

@mcp.tool() 注册 query_database。Python 函数名提供工具名，文档字符串提供描述，类型注解和 Pydantic Field 的约束生成输入 Schema；SDK 在请求到达处理函数前检查参数。Annotated[str, Field(...)] 依旧是字符串类型，Field 附加长度和描述信息。Client 从 tools/list 读取这些元数据，无需导入 Server 的 Python 函数。列表和调用分别是两个请求。

预期 inputSchema 的核心字段（实际以 CLI 输出为准）：

```json
{
  "type": "object",
  "properties": {
    "sql": {
      "type": "string",
      "minLength": 1,
      "maxLength": 4000,
      "description": "基于数据库 Schema 的单条只读 SELECT/WITH SQL。"
    }
  },
  "required": ["sql"]
}
```

不要把 db_path、allowed_tables、max_rows、timeout_seconds 暴露为工具参数，否则调用者就能试图修改后端控制。Schema 负责参数形状，不知道 SQL 是否有权限：DELETE FROM orders 仍是一个合法字符串。SQL 内容和权限由第 12 课执行器校验。

## 23.3 Tool：复用业务，而非重写业务

query_database() 接收 sql 后调用 execute_safe_readonly_query()。第 12 课已经实现：
- 只接受单条 SELECT 或 WITH，拒绝空白、过长语句；SQLite 单语句执行拒绝多条语句。
- SQLite mode=ro 防止写入和创建不存在的数据库；authorizer 在数据库引擎层检查操作和表名，拒绝越权读取和写操作。
- 最多返回 100 行，额外读取一行判断是否截断；SQL 执行超时 3 秒（进度回调近似限制，不是严格的全流程时限）。

Server 不调用第 12 课的 LangChain 工具和交互式确认函数，而直接复用底层执行器。本课的本地可信教学 Client 被明确允许执行受限只读查询；即使如此仍保留数据库安全策略。第 24 课再实现 Agent 侧权限与确认边界；本课不提供生产级远程认证、字段级/行级授权或并发配额。

## 23.4 Resource 和 Prompt

database_schema() 使用第 10 课 read_schema 读取实际表结构，并按同一白名单过滤表及外键目标，以 JSON 文本返回 database://schema。URI 是资源标识，不是数据库文件路径；读取 Resource 不执行用户 SQL。analyze_database(question) 生成用户消息，用于引导先查看实际 Schema、再调用查询工具。Prompt 不会真的访问 Resource、调用 Tool 或请求 LLM，Host 自行决定怎么使用消息。

## 23.5 结果内容与错误

query_database() 返回 dict，SDK 生成结构化输出；成功时读取 result.structured_content，其中包含 ok、sql、columns、rows、row_count、truncated、max_rows、execution_time_ms、timeout_seconds。content 是内容块；structuredContent 是协议中的结构化结果字段（Python 属性 structured_content）。isError / is_error 标记工具错误。不应将所有失败都当成成功的业务结果。

预期核心结果（执行耗时依机器变化）：

```json
{
  "ok": true,
  "columns": ["order_count"],
  "rows": [{"order_count": 5}],
  "row_count": 1,
  "truncated": false,
  "max_rows": 100,
  "timeout_seconds": 3.0
}
```

第 22 课的未知指标是业务状态 ok=false；本节查询失败直接抛出 SDK ToolError，使真实 MCP 调用结果 is_error=True，错误内容中包含可理解的原因，不暴露底层数据库异常详情。参数不符合 Schema 时由 SDK 拒绝。连接、协议错误由 Host 处理；Resource 读取失败使用 ResourceError。不要依靠 Prompt 保证安全，也不要在工具内部吞异常后假造结果。

## 23.6 启动和调试

在 projects/database-agent 目录使用已安装第 22 课依赖的虚拟环境（固定 mcp==2.0.0，无新依赖）：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.in
.\.venv\Scripts\python.exe -m app.lesson12 init --db data/mcp/lesson23-demo.db
.\.venv\Scripts\python.exe -m app.lesson23
.\.venv\Scripts\python.exe -m app.lesson23 "SELECT SUM(amount_cents) / 100.0 AS sales_yuan FROM orders"
.\.venv\Scripts\python.exe -m app.lesson23 "DELETE FROM orders"
```

默认查询结果为 5 笔订单，销售额为 730 元（第 11 课固定示例数据）。DELETE 请求应出现 is_error=True 且没有执行删除。CLI 自动启动并清理 Server。Server 可独立启动：`\.venv\Scripts\python.exe -m app.lesson23_server`，此时在 stdio 等待协议消息，终端不出现业务输出是正常的，Ctrl+C 可退出。不要往 Server 的 stdout 加普通 print。

由 Node.js 提供的可选 Inspector 调试方式（版本要求见官方文档）：

```powershell
npx @modelcontextprotocol/inspector .\.venv\Scripts\python.exe -m app.lesson23_server
```

打开它打印的本地页面，连接 STDIO，依次列出 Tools / Resources / Prompts，读取 database://schema，填写 query_database 的 sql 并运行；对照 CLI 返回。不要公开 Inspector 的访问令牌或把调试代理暴露到公网。Inspector 不是 Python 服务的运行依赖；没有 Node.js 时直接使用项目 CLI。上述 Inspector 步骤是可选操作，需学习者实际运行验证。

## 23.7 测试和排查

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson23.py
```

真实 stdio 测试覆盖 Schema 发现、Resource 白名单、Prompt 获取、读取五行示例订单的聚合结果、缺参/错误类型/空白/超长 SQL、写操作、越权表、多语句、数据库缺失和发现不创建数据库。无需 API Key。课堂只展示功能及终端实际结果。若启动失败，检查虚拟环境 MCP v2 与 DB 初始化、Server stderr；若结果是 isError，区分 Schema/SQL 失败与连接错误。另一个时限 read_timeout_seconds=15 是 Client 等待协议回复的时限，不是 SQL 执行时限。

## Summary

本节把已有数据库业务函数包装成 MCP Server。Server 一侧定义函数、注册能力、建立参数契约、执行权限检查、组织输出与错误；SDK 负责协议层的发现和调用。用独立 Client 调试工具时不需要 LLM。下一节将 MCP 工具适配到 Agent，由 Host 管理工具选择、连接和权限。

## 面试题与参考答案

1. **MCP Tool 如何生成参数 Schema？** SDK 根据函数签名、类型注解以及 Field 等元数据生成 Schema。函数名和文档字符串还提供工具名和描述；调用时 SDK 根据契约校验参数。
2. **为什么已有普通 Python 函数仍需要 Server？** 函数是业务实现，MCP Server 将它作为统一协议能力暴露给独立的应用，客户端可跨进程发现和调用，不需要导入该函数源码。
3. **为什么 Schema 不能代替权限检查？** Schema 只能证明 SQL 参数是符合长度和类型规则的字符串，不能证明 SQL 只读或访问授权表；必须在可信后端执行 SQL 验证与数据库授权。
4. **isError 与 structuredContent 分别是什么？** isError 是工具失败的标志，而 structuredContent 是结构化结果数据；成功的数据与可纠正的工具错误必须区分，不要误报执行成功。
5. **为什么 stdio Server 不能随意 print？** stdout 传输协议消息，普通打印会污染消息，使客户端无法正确解析；调试日志应写 stderr，实际调用用 Client 或 Inspector 观察。

## 动手练习与验收

分别运行默认订单数、销售额和 DELETE 查询，观察 tools/list 不执行 SQL、tools/call 才触发查询，以及失败时 is_error。能解释如何把另一个业务函数包装成 MCP Tool，并明确后端仍掌握哪些参数和权限。完成后进入第 24 课。

参考：[MCP Python SDK v2](https://py.sdk.modelcontextprotocol.io/v2/servers/)、[Structured Output](https://py.sdk.modelcontextprotocol.io/v2/servers/structured-output/)、[Handling errors](https://py.sdk.modelcontextprotocol.io/v2/servers/handling-errors/)、[MCP Inspector](https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector)。
