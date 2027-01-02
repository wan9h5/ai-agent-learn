# S8-03（第 24 课）：MCP Client 接入 Agent 与安全边界

## 24.1 学习目标和前置知识

第 22 课建立 MCP Client/Server 的真实连接；第 23 课将已有 SQLite 查询封装成一个 `query_database` Tool、一个 Schema Resource 和一个分析 Prompt。前两节由我们手写 `client.call_tool()` 参数。本节改成用户提出自然语言问题、模型提出调用请求、Host 校验和审核、MCP Server 执行、模型解释真实结果。

仍然使用第 6 课模型配置、第 9 课 Agent Loop 的机制、第 12 课 SQL 安全执行器与人工确认、第 23 课 Server。因为 MCP Client 是异步的，本课用一个独立的最小异步循环；不修改之前的同步 Agent，并且不引入额外适配器依赖。后半段的订阅实验独立运行，不把动态目录复杂性提前塞进 Agent 主线。

| 术语 | 中文 | 本节含义 |
| --- | --- | --- |
| Transport | 传输层 | stdio 将请求交给本地 Server 子进程 |
| Client Session | 客户端会话 | 管理连接、协议协商、请求和响应 |
| Tool Adapter | 工具适配 | 将 MCP Tool 的描述与 JSON Schema 转为模型工具定义 |
| Allowlist | 白名单 | Host 允许的工具名称；发现不等于授权 |
| Authentication / Authorization | 认证 / 授权 | 确认调用者是谁 / 判断其允许做什么 |
| Subscription | 订阅 | Client 选择需要接收的变化通知 |
| Notification | 通知 | 告知变化种类与（资源更新时）URI，不包含完整新目录或正文 |
| Cache Invalidation | 缓存失效 | 收到变化信号后重新获取当前数据 |

## 24.2 主线：为什么还需要 Agent 适配

```mermaid
sequenceDiagram
    participant U as 用户
    participant H as Host / LangChain
    participant L as LLM
    participant C as MCP Client
    participant S as 第23课 MCP Server
    U->>H: 一共有多少订单？
    H->>C: list_tools / read_resource
    C->>S: 发现工具、读取 Schema
    S-->>C: Tool 定义与 Schema
    C-->>H: SDK 返回对象
    H->>L: bind_tools + ainvoke(messages)
    L-->>H: AIMessage.tool_calls
    H->>U: 显示精确 SQL，请求审批
    U-->>H: 明确批准 / 拒绝
    alt 通过 Host 校验和审核
        H->>C: call_tool(name, arguments)
        C->>S: tools/call
        S-->>C: SQLite 查询结果
        C-->>H: CallToolResult
    else 拒绝
        Note over H,S: 不发送 SQL 请求
    end
    H->>L: ToolMessage（含原调用 ID）
    L-->>H: 自然语言回答
    H-->>U: 回答
```

MCP SDK 不自动告诉模型有哪些工具，也不自动执行 LLM 的 Tool Call。Host 需要将 MCP 工具的 `name`、`description`、`input_schema` 适配成模型接口使用的工具定义。这里用 LangChain Core `model.bind_tools` 接受的 OpenAI 风格字典，突出转换本质，不引入另一层包装。Resource 不等于 Tool：Host 主动 `read_resource()`，将真实 Schema 作为数据附加到消息；本节不调用 Server Prompt，也不让模型任意选择 URI。

## 24.3 文件和运行方式

- `app/lesson24.py`：Agent Host；直接复用 `app/lesson23.py` 的 `build_server_params()` 和 `app/lesson23_server.py`。
- `app/lesson24_subscription_server.py`、`app/lesson24_subscription.py`：独立真实订阅实验。
- `tests/test_lesson24.py`、`tests/test_lesson24_boundary.py`、`tests/test_lesson24_subscription.py`：离线模型替身和真实 MCP/SQLite 验证。课堂不逐行讲解测试脚本。

依赖仍为 `requirements.in`，MCP SDK 固定 `mcp==2.0.0`。使用既有 `.env` 配置兼容模型 API Key、Base URL 和模型名称，不将密钥写入代码。进入 `projects/database-agent` 后运行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.in
.\.venv\Scripts\python.exe -m app.lesson12 init --db data/mcp/lesson23-demo.db
.\.venv\Scripts\python.exe -m app.lesson24 "一共有多少笔订单？"
```

如果模型选择查询，终端显示实际 SQL，输入 `y` 才执行。再次运行选择拒绝，观察错误结果而不是数据。SQL 文本、模型生成的 ID、自然语言回答和耗时会因运行变化；可核对的示例数据库结果为 5 笔订单、730 元销售额。

## 24.4 按执行顺序阅读代码

1. `main()` → `main_async()`：解析问题和可信操作者指定的数据库路径，启动固定的本地 Server；`async with Client(...)` 管理连接生命周期。
2. `run_agent()` → `discover_tool()`：通过 `list_tools(cache_mode="refresh")` 取得 `ListToolsResult`；`result.tools` 是工具定义列表，`next_cursor` 为分页字段（固定 Server 单页）。只选择白名单工具，而不是直接信任发现列表。
3. `discover_tool()` 返回的完整模型工具定义采用如下形状（实际描述和 Schema 来自 Server）：

```json
{
  "type": "function",
  "function": {
    "name": "query_database",
    "description": "只读查询允许访问的表",
    "parameters": {
      "type": "object",
      "properties": {"sql": {"type": "string", "minLength": 1, "maxLength": 4000}},
      "required": ["sql"],
      "additionalProperties": false
    }
  }
}
```

上例省略 SDK 生成的 title、description 等字段；`maxLength` 以第 12 课 `MAX_SQL_LENGTH` 和实际 list 工具输出为准。`parameters` 不是调用参数，而是描述参数的 JSON Schema。`additionalProperties` 约束模型接口，不取代 Host 的校验。`bind_tools()` 只绑定工具定义，`ainvoke()` 才发模型请求。

4. `read_resource()` 返回 `ReadResourceResult`，其 `contents[0].text` 是第 23 课的真实 JSON Schema 文本；这里是数据库表/字段元数据，而不是工具参数 JSON Schema。Host 将问题和数据一起放进 HumanMessage。
5. 模型返回 `AIMessage`。没有 `tool_calls` 表示模型这轮没有要求工具；否则模型会提供调用请求，例如：

```json
{"name":"query_database","args":{"sql":"SELECT COUNT(*) AS order_count FROM orders"},"id":"call_example","type":"tool_call"}
```

6. `execute_tool_call()` 验证工具名称、参数仅包含 `sql`、类型长度和基础 SQL 形态，再确认用户实际看到的 SQL。`asyncio.to_thread` 避免阻塞 MCP 所在事件循环。确认回调必须返回真正的 `True`，无回调、拒绝或异常时不会发请求。`SELECT`/`WITH` 前缀不是完整 SQL 安全检查，因此即使用户批准仍需要数据库服务端的 authorizer。
7. `client.call_tool("query_database", {"sql": sql})` 发送实际 MCP 请求，返回 `CallToolResult`；`is_error` 为工具错误标识，`structured_content` 是返回的结构化字典，`content` 为内容块。连接、超时等请求异常与工具业务错误分开处理。不把异常解释为零笔订单。
8. 成功 `ToolMessage` 的 `content` 为结构化数据 JSON 字符串；`name` 和 `tool_call_id` 对应模型请求。失败也构造 ToolMessage（`status="error"`），例如 `{"ok":false,"error":"human_rejected","message":"人工未批准此 SQL。"}`。这里的 JSON 内容由 Host 构造，不是 MCP 协议本身。
9. 把 AIMessage、ToolMessage 加回 `messages` 后进行下一轮模型请求；每轮至多一项查询，最多三轮；遇到失败结束执行阶段，最终用没有绑定工具的模型整理已有结果，不再执行任何请求。退出 `async with` 释放 Client 连接。

## 24.5 信任边界和真实场景

发现工具只表示 Server 宣告能力，不表示当前用户拥有权限。用户、LLM 和 MCP Server 的权限不能混为一谈。此处 stdio 由可信本地操作者和固定进程配置建立连接，没有实现独立的业务账号登录或远程认证。生产远程 Streamable HTTP 应通过可信授权流程建立身份，并由 Server 依据经验证的身份实施逐次授权（团队、资源、范围、审计）；Host 仍需限制工具、隔离凭证与审批高风险操作。不能把用户文本中的“我是管理员”或模型参数 `approved: true` 当成身份凭证。

Host 的人工审核不替代 Server 的保护，也不是全局权限。第 23 课 Server 仍然应用 SQLite 只读连接、表白名单、authorizer、超时、100 行上限。Host 只适配固定只读服务，不能任意连接未知 Server；远程描述、资源和工具输出也可能包含提示注入，需作为不可信数据处理，而不是系统指令。本课不声称已经实现多租户、OAuth、字段级/行级权限或生产级审计。跨 Server 工具名冲突、分页和复杂 Schema 在通用适配器中另行处理。

## 24.6 独立补充实践：订阅通知与缓存刷新

第 22 课的 `ServerCapabilities` 描述支持的能力，不代表 Client 已经订阅，更不是实际变化。MCP SDK 2.0.0 在 2026-07-28 协商协议上采用 `subscriptions/listen`（旧协议使用不同路径）；`client.listen()` 进入上下文时等待服务器确认，`sub.honored` 是服务端同意提供的通知过滤条件，`sub.subscription_id` 标识该订阅。在 SDK 内部接收实际 JSON-RPC 通知，应用迭代得到强类型事件。

```powershell
.\.venv\Scripts\python.exe -m app.lesson24_subscription
```

无需 API Key，不依赖第 23 课数据库。`change_demo` 是独立演示控制入口，不是业务 Tool，不暴露给 Agent。Server 实际注册/删除 `report` 工具、注册 `demo://report` Resource、修改 `demo://status` 正文，然后显式 `await ctx.notify_*()`。公开 SDK 没有对称的 `MCPServer.remove_resource()`，故教学使用公开资源注册 API 验证资源列表新增，不访问私有管理器强行删除。

订阅确认后立刻读取初始快照，缩小快照与订阅间的漏事件窗口。`DemoCache` 是应用层缓存，`cache_mode="refresh"` 强制重新请求当前数据。每次调用变更后，`anext(sub)` 等待一个实际事件，`asyncio.wait_for` 只做等待上限，不是轮询。实际事件类型和应观察的变化如下：

| 变更 | 事件对象 | 刷新方法 | 缓存前 → 后 |
| --- | --- | --- | --- |
| enable_tool | `ToolsListChanged()` | list_tools() | change_demo → change_demo, report（含工具参数 Schema） |
| disable_tool | `ToolsListChanged()` | list_tools() | change_demo, report → change_demo |
| add_resource | `ResourcesListChanged()` | list_resources() | demo://status → demo://status, demo://report |
| update_content | `ResourceUpdated(uri='demo://status')` | read_resource(uri) | version 1 → version 2；资源列表不变 |

`listChanged` 是目录变化，`subscribe` 表示支持资源更新通知。声明不等于建好订阅；订阅确认不等于一定有变化。Tool 列表刷新可能包含工具新增、删除、描述或 Schema 变更，事件本身不包含新定义。Resource 正文变化仅重读 URI，不需要重列目录。未订阅的类别不应进入该流。通知不是授权许可，也没有历史事件回放；断开时重新连接、重新订阅、重新获取当前快照。真实长驻 Host 可在后台任务维护缓存，并在新 Agent 轮次重新构建经授权的工具列表；已绑定的工具定义不会因为缓存变化而自动更新。本课逐次等待事件，便于观察因果，不引入后台任务管理代码。

## 24.7 测试与排障

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson24.py tests/test_lesson24_boundary.py tests/test_lesson24_subscription.py
```

离线固定模型消息测试真实的 LangChain 消息流、stdio、SQLite；拒绝、缺少确认、超时、越权等失败获得对应 ToolMessage。订阅测试使用真实 Client/Server，不使用模拟事件，并验证未订阅事件不进入目标订阅以及无历史回放。若 Agent 不能启动，检查 `.env` 与模型是否支持 Tool Calling；若订阅不支持，检查 SDK 版本以及协商协议；若无事件，检查服务端是否实际执行注册或内容变更、是否发布通知及过滤条件。Windows 需要核对本地子进程和 Python 环境。测试结果以实际运行/CI 为准，不使用测试代码作为课堂主体。

## Summary

Agent = 模型决策 + Host 校验和执行 + 结果反馈。MCP 负责跨应用统一工具和资源协议，不负责替代 Agent 或权限系统。订阅是刷新信号，客户端按变化类型重新读取，应用缓存和 SDK 缓存不是一回事。

## 面试题与参考答案

1. **为什么 `list_tools()` 之后不能直接让模型执行工具？** 模型只看到描述和输入契约，不能持有 MCP 连接；Host 必须适配定义、校验调用并执行协议请求。
2. **Tool Calling 与 MCP Tool 有何区别？** 前者是模型提出结构化调用请求的机制；后者是 Host 与外部服务发现及执行能力的统一协议。它们在 Host 相接，不相互替代。
3. **认证、授权和人工批准有什么区别？** 认证确认身份；授权判断身份的操作范围；审批确认某次具体操作。三者职责不同，任何模型指令都不能直接代替它们。
4. **为什么有订阅仍然需要 list 或 read？** 事件提示哪个目录或资源变化，不返回完整新数据。客户端重新读取当前状态并更新缓存。
5. **断开订阅如何恢复？** 不假定有事件回放；重连和重新订阅后重新发现并读取最新数据，重新应用 Host 授权策略。

## 动手验收

运行一次批准和一次拒绝的 Agent 查询，核对调用 ID、真实结果和边界；运行订阅 CLI，逐项解释订阅确认、变化事件及刷新前后内容。课程完成后进入第 25 课 Multi-Agent：Router、Supervisor、Subagent。

参考：[MCP Python SDK v2 Client 订阅](https://py.sdk.modelcontextprotocol.io/v2/client/subscriptions/)、[Server 订阅通知](https://py.sdk.modelcontextprotocol.io/v2/handlers/subscriptions/)、[MCPServer API](https://py.sdk.modelcontextprotocol.io/v2/api/mcp/server/mcpserver/server/MCPServer/)。
