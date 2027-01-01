# S8-01（第 22 课）：MCP 架构、Tool、Resource 与 Prompt

## 学习目标与前置知识

本节理解 Model Context Protocol（模型上下文协议，MCP）的角色、能力类型、发现与访问机制，以及 MCP 与普通 Tool Calling 的关系。复习第 7～9 课模型提出工具调用、应用执行以及参数 Schema 的作用。

本节只建立一条真实、最小的 MCP 通信链路：CLI Host 启动本地 Server，通过 Client 发现并访问 Tool、Resource、Prompt。第 23 课才深入 Server 实现与受控只读 SQL；第 24 课才把 MCP 工具接入 Agent。不是重新实现 JSON-RPC 或完整 Agent，也不调用 LLM。

## 22.1 术语与问题背景

| English | 中文 | 本节职责 |
| --- | --- | --- |
| Host | 宿主应用 | CLI 主程序，决定什么时候连接/访问能力；真实产品也可管理 LLM、多个 Client、用户交互与权限 |
| Client | 客户端 | Host 中负责同特定 Server 通信的协议组件 |
| Server | 服务端 | 暴露经过注册的能力并执行业务逻辑；可在本地进程或远程服务中 |
| Transport | 传输机制 | 本课用 stdio 在两个进程间传递消息；HTTP 等方式不是不同的业务能力 |
| JSON-RPC 2.0 | JSON 远程过程调用协议 | 用 method、params、id 组织请求，由匹配的 id 关联响应；通知无 id，不要求响应 |
| Tool | 工具 | 可执行的业务能力，例如按名称查询一个指标；可能只读也可能有副作用 |
| Resource | 资源 | 通过 URI 标识并读取可提供给 Host 的上下文数据 |
| Prompt | 提示词模板 | 接收参数并生成可复用的模型消息，而不是执行模型 |
| Capability discovery | 能力发现 | 先协商支持的能力，再获取具体工具、资源、模板及参数契约 |

第 8 课中，应用直接导入 Python 工具，并通过工具注册表执行。如果另一个语言的应用也想使用这个能力，直接 import 就不够了。可以自己写 HTTP API，但每个服务若有不同的发现、参数描述、调用和结果格式，每个 AI 应用仍需逐一适配。MCP 统一这些协议约定，不负责替代你的业务逻辑、权限系统、模型或数据库。

## 22.2 文件结构与完整执行链路

- [app/lesson22.py](../../projects/database-agent/app/lesson22.py)：Host 入口、MCP Client、发现/调用和实际返回数据打印。
- [app/lesson22_server.py](../../projects/database-agent/app/lesson22_server.py)：MCP Server，暴露 3 个只读示例能力。
- [app/lesson08.py](../../projects/database-agent/app/lesson08.py)：复用已存在的指标目录和工具，不修改它。
- [tests/test_lesson22.py](../../projects/database-agent/tests/test_lesson22.py)：真实 stdio 子进程通信的自动验证（课堂不逐行讲测试）。

```mermaid
sequenceDiagram
    participant H as Host (lesson22.py)
    participant C as MCP Client
    participant S as MCP Server (子进程)
    participant B as 第8课指标目录与工具
    H->>C: 连接 Server
    C->>S: 协议版本与能力协商
    S-->>C: Server 能力
    C->>S: tools/list, resources/list, prompts/list
    S-->>C: 名称、Schema、URI 等元数据
    H->>C: 选择 lookup_metric
    C->>S: tools/call + arguments
    S->>B: 执行 lookup_metric_definition.invoke()
    B-->>S: 指标定义
    S-->>C: Tool result
    C-->>H: 返回结果
    H->>C: 读取资源、获取模板
    C->>S: resources/read, prompts/get
    S-->>C: 资源内容、Prompt 消息
    C-->>H: 返回结果
    H->>C: 离开连接上下文
```

Host 和 Client 不是两个必须分开部署的应用。在这里它们在同一个 Python 进程中；Server 是 Client 拉起的另一个 Python 进程。真实 Host 可以为多个 Server 管理多个连接。Server 不需要直接连接 LLM，MCP 也不等同于 Agent 框架。

## 22.3 三种能力的边界

先完整看 lesson22_server.py，随后对应三个装饰器。Server 注册函数；SDK 从声明生成相应能力的发现与调用接口。

| 能力 | 发现方法 | 使用方法 | 本节示例 | 典型选择方 |
| --- | --- | --- | --- | --- |
| Tool | tools/list | tools/call | lookup_metric(metric) 查单个指标 | 模型提出、应用受控执行 |
| Resource | resources/list | resources/read | metrics://catalog 读取完整目录 | 应用选择并提供上下文 |
| Prompt | prompts/list | prompts/get | explain_metric(metric) 生成解释任务消息 | 用户主动选择模板 |

Tool 是“做一件事”，Resource 是“取一份上下文”，Prompt 是“获取如何提问的模板”。选择方是典型交互设计，不是协议自动强制的权限规则；这三个方法在本节都由 Host 固定调用。Resource 也可动态生成；其 URI 是标识符，并非必须是 HTTP 地址或本地文件路径。Prompt 返回的是消息，还没有发生模型推理。

lookup_metric() 使用已有 LangChain Tool 的 invoke()，复用第 8 课校验及业务结果。其原本返回 JSON 字符串，这里解码为 dict 是在 MCP 边界提供结构化结果，不是重复结构校验。metrics://catalog 也读取同一份 METRIC_CATALOG，不引入另一个有冲突的指标数据源。没有实际 SQL 查询或写入；指标口径仍是第 8 课的教学数据。

## 22.4 能力发现和协议生命周期

按实际调用顺序讲完整 main()、SERVER_PARAMS、run_demo()，再回到 Server 注册的能力。

1. main() 解析指标名称，asyncio.run() 驱动异步函数。
2. StdioServerParameters 指定当前 Python 可执行文件、模块和工作目录；不接受用户传入任意启动命令。
3. stdio_client(SERVER_PARAMS) 创建传输对象，async with Client(...) 进入连接上下文，SDK 启动子进程并完成协议协商。打印协议版本、Server capabilities（支持哪种能力类别）。
4. list_tools()、list_resources()、list_prompts() 返回各类别具体条目。Tool 返回名称、描述、inputSchema 等元数据；Resource 返回 URI；Prompt 返回名称和参数定义。
5. call_tool()、read_resource()、get_prompt() 才分别执行/读取/获取。返回值属于 MCP 协议结果，而不是 LangChain ToolMessage，也不是最终模型回答。
6. 离开 async with，通过 SDK 清理连接与子进程。

本课固定 `mcp==2.0.0` 并使用官方 SDK v2 高层 Client 与 MCPServer。该版本的 Client 需要接收 stdio_client(SERVER_PARAMS) 创建的传输对象，而不是直接接收 StdioServerParameters 配置。v2 默认自动协商，2026-07-28 协议支持 server/discover，连接较早版本时可回退到 initialize / notifications/initialized；因此不要把所有版本的握手写死成 initialize。CLI 实际打印的协议版本以运行结果为准。

举例帮助理解 tools/call 的基础 JSON-RPC 消息（仅解释核心字段，实际 SDK 可能添加版本相关的 _meta 等；不是抓包）：

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"lookup_metric","arguments":{"metric":"订单数"}}}
```

在传统直接调用中，应用执行 lookup_metric_definition.invoke({"metric": "订单数"})；在 MCP 中，Client 把工具名和参数按协议发送给 Server，Server 路由至注册函数，再返回结果。业务函数没变，协议边界变了。

print_result() 展示真实 SDK 返回对象的 JSON 序列化字段（by_alias=True 使用协议字段名称），并不声称打印的是完整 JSON-RPC 原始报文或网络抓包。错误应区分协议/连接失败、工具执行错误 isError 与业务结果 ok=false。MCP Server 的 stdout 专用于 stdio 协议消息，普通日志应使用 stderr，不要随意 print。

## 22.5 运行与预期结果

在 projects/database-agent 目录，使用已有虚拟环境：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.in
.\.venv\Scripts\python.exe -m app.lesson22 "订单数"
.\.venv\Scripts\python.exe -m app.lesson22 "不存在的指标"
```

无需 API Key，无需额外服务端开终端或手动启动。Host 会自动启动、连接并清理 Server。实际输出为多个 JSON 对象，关注：

- [connect] protocol=...：当前协商的协议版本。
- [server capabilities] 包含 tools、resources、prompts 类别。
- [tools/list] 出现 lookup_metric、metric 的 inputSchema。
- [resources/list] 出现 metrics://catalog。
- [prompts/list] 出现 explain_metric 及 metric 参数。
- [tools/call] 结构化结果（structuredContent）包含 ok=true、metric="订单数"、calculation="COUNT(orders.id)" 等。
- [resources/read] 返回完整指标目录的 JSON 文本；[prompts/get] 返回包含具体指标的一条 user 消息。
- [disconnect]：连接已关闭。

第二条运行命令通过 MCP 真实调用同一服务；未知指标返回业务错误 ok=false、error="unsupported_metric" 而不是假造统计结果。该工具的业务失败不等于 MCP 传输失败。


### 22.5.1 实际输出的字段解析（必讲）

`print_result()` 接收 SDK 的返回对象并用 Pydantic 的 model_dump(mode="json", by_alias=True, exclude_none=True) 序列化：mode 处理 JSON 兼容类型，by_alias 使用协议字段名（如 Python 的 list_changed 对应 JSON 的 listChanged、input_schema 对应 inputSchema），exclude_none 不打印空值；json.dumps 控制中文及缩进。打印的是 SDK 对象的 JSON 表示，而不是带 jsonrpc/id 的完整传输报文。

首先看 `client.server_capabilities`（ServerCapabilities 实例）。第 22 课示例在现代协议协商后输出的能力声明如下：

```json
{
  "prompts": {"listChanged": true},
  "resources": {"subscribe": true, "listChanged": true},
  "tools": {"listChanged": true}
}
```

| 字段 | 类型/含义 | 实际用途 |
| --- | --- | --- |
| prompts | 对象，Server 支持提示词类别 | 可以发现和获取 Prompt |
| resources | 对象，Server 支持资源类别 | 可以发现和读取 Resource |
| tools | 对象，Server 支持工具类别 | 可以发现和执行 Tool |
| listChanged | 布尔值，声明支持对应列表变化通知 | 客户端订阅相应事件后，列表变化时可刷新相应的 list 接口 |
| resources.subscribe | 布尔值，声明支持指定资源内容变化订阅 | 资源内容更新后重新 read_resource(uri)，不是必然重新 list_resources() |

listChanged 声明的是**某类能力列表本身的变化**（例如新增或删除资源/工具、修改工具描述或 Schema）；subscribe 支持**已存在资源的内容变化**（例如 metrics://catalog 中数据改变但 URI 和资源元数据不变）。前者刷新 list_tools/list_resources/list_prompts，后者重读 read_resource。SDK 2.0.0 会根据注册的处理机制自动派生 ServerCapabilities；现代 2026-07-28 协议使用 subscriptions/listen，较早版本可有 resources/subscribe 等方式。布尔值 true 不表示已经订阅、已经发生变化或自动刷新；本课只读取能力声明，没有建立订阅或模拟动态变化。

按终端输出顺序解释其他返回对象；下面是核心字段，实际包含可选字段时对照输出讲解并说明其作用：

| 输出 | SDK 对象 | 需要讲清的字段 |
| --- | --- | --- |
| tools/list | ListToolsResult | tools 是工具定义数组；name/description 是工具名称和用途；inputSchema 描述输入 JSON 对象，其 properties 指定各参数结构、required 指定必填项；outputSchema（若提供）描述结构化工具结果契约。不是执行结果。 |
| resources/list | ListResourcesResult | resources 是可用资源描述数组；uri 是资源标识符，name 是名称，description 是描述，mimeType 是内容类型，如 application/json。此时还没有读取资源正文。 |
| prompts/list | ListPromptsResult | prompts 是模板描述数组；name 用于 get_prompt 查找，description 表示用途，arguments 描述模板参数名称、描述与 required（必填标志）。不是 LLM 回答。 |
| tools/call | CallToolResult | content 是内容块数组（type/text 等）；structuredContent 是结构化结果，当前为指标业务字典；isError 表示工具执行错误；业务字典中的 ok 是第 8 课定义的业务成功标志，并非 MCP 协议字段。 |
| resources/read | ReadResourceResult | contents 是资源内容块数组；uri 标识对应资源，mimeType 描述内容类型，text 是文本内容（本例为完整指标目录的 JSON 字符串，并非已经解析的 dict）。 |
| prompts/get | GetPromptResult | messages 是渲染后的消息数组；role 表示消息角色（本例 user），content.type 与 content.text 表示消息内容类型和文本。取回消息不是调用 LLM。 |

如果出现 resultType（例如 complete），说明协议结果是否完整；如果出现 nextCursor，则表示列表还有下一页（本例无需分页）；若出现 _meta 等协议元数据，说明其与业务结果的区别，不把附加字段当作业务数据。输出中 label（如 [tools/list]）来自 print_result 的 method 参数，只用于阅读终端，不是发起协议调用。

此外，read_timeout_seconds=15 是 Client 等待单次 MCP 请求响应的默认读取超时，不是整个 run_demo() 的总期限；单次 call_tool 可以覆盖。Client 超时不能证明 Server 上的业务已经停止或回滚。

## 22.6 常见误区、方案比较与边界

- MCP 不是 Tool Calling。Tool Calling 解决模型如何提出结构化工具调用；MCP 解决应用如何标准化发现和访问外部能力。两者可以组合，模型本身通常不直接执行 MCP 网络请求。
- MCP 不是 HTTP API 的替代品。HTTP 可作为 MCP 的一种传输，也可继续用普通 REST；单一应用的稳定本地函数通常无需为 MCP 额外创建服务。
- 能力可发现不等于获得执行权限。工具、资源和模板内容均须按应用安全策略消费；输入校验、资源范围、鉴权、人工审核依然需要在可信边界落实，本地示例不实现生产级认证授权。
- list 只是元数据，不会自动执行工具；Prompt 被取回也不会自动提交给模型。
- 本课用可信、固定的 Server 命令，不能通过用户输入执行任意命令。安装/连接外部 MCP 服务前仍应审查来源和权限。

## 22.7 测试、边界与排查

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson22.py
```

测试启动真实 stdio Server 子进程，覆盖能力发现、Tool/Resource/Prompt 实际访问与未知指标业务错误，不使用 Fake MCP 或真实模型。课堂只实际运行 CLI 和观察 print。若 import MCPServer 或 Client 失败，检查安装的是本课程固定 SDK v2，而不是 v1 的 FastMCP API；确保项目虚拟环境已执行 requirements.in。若连接关闭，查看子进程 stderr、确保 Server 未向 stdout 打印普通日志；若连接超时，检查 Python 路径、项目依赖和子进程启动状态。

## Summary

MCP 统一的是 Host 中的 Client 与 Server 之间的通信协议和可发现的能力契约。Tool 执行业务函数，Resource 提供上下文，Prompt 提供可复用消息。MCP 不强制业务采用何种编程语言或 Agent 框架，也不是授权、模型推理或业务实现本身。

## 面试题与参考答案

1. **MCP 与 Tool Calling 有什么区别？** Tool Calling 描述模型如何向应用提出工具名和参数；MCP 描述应用怎样发现、读取和调用独立 Server 的能力。可以先获得 MCP Tool Schema 再交给模型；模型决定调用时，仍由应用通过 Client 执行。
2. **Host、Client、Server 怎样分工？** Host 管理用户交互、AI 和安全策略，Client 负责特定 Server 的协议连接和请求响应，Server 暴露/执行业务能力。Host 与 Client 可以同进程，一个 Host 可以连接多种 Server。
3. **Tool、Resource 和 Prompt 有哪些区别？** Tool 执行操作并返回结果；Resource 通过 URI 获取可用于上下文的数据；Prompt 返回可复用的消息模板，取回它不代表已经发起模型调用。
4. **为什么先发现能力而不是直接执行？** Host 需要知道服务支持什么类别、有哪些具体工具和参数约束。发现阶段不执行它们。可发现也不意味着能未经批准执行，应用仍要做权限控制。
5. **什么时候没必要使用 MCP？** 单一进程、共享语言、业务函数稳定且没有跨应用复用需求时，直接调用更简单；需要让多个 AI Host 以一致契约连接工具/资源时，MCP 才有明显收益，也需承担连接、版本兼容及安全治理成本。

## 动手练习与验收

运行默认指标、销售额和不存在的指标；比较 list 与 call/read/get 输出。能指出 Host、Client、Server 各自在哪个文件/对象，并讲清工具执行返回、资源数据和 Prompt 消息为何不同。验收后进入第 23 课，重点由架构理解转向 Server 封装只读业务接口。

参考：[MCP 官方架构](https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture)、[MCP Python SDK v2](https://py.sdk.modelcontextprotocol.io/v2/)、[First steps](https://py.sdk.modelcontextprotocol.io/v2/get-started/first-steps/)。
