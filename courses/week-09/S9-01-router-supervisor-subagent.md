# S9-01：Router、Supervisor、Subagent

第 25 课 · Multi-Agent（多智能体）基础

## 学习目标与前置知识

- 区分 Router（路由器）、Supervisor（监督/调度者）与 Subagent（子 Agent）。
- 理解多 Agent 不要求使用不同模型供应商；关键是独立职责、上下文、工具集合与决策过程。
- 复用第 8/9 课的指标工具及 Agent Loop、第 24 课的 MCP Database Agent，按问题类型委派一个专业 Agent。
- 观察路由决策、执行对象和工具结果，并理解审批、权限与失败边界。

## 1. 为什么要划分职责

第 24 课只有一个数据库 Agent。如果同时需要解释“订单数的口径是什么”和查询“实际有多少订单”，直接把所有工具提供给一个 Agent 也可以工作，但随着工具、提示词和权限增长，模型可能混淆工具的职责。

本课把已有能力划为两组：

| 角色 | 职责 | 工具 |
|---|---|---|
| Router | 识别领域，产出一个受 Schema 约束的目标 | 无 |
| Supervisor | 按固定目标委派并返回结果，不赋予额外权限 | 无模型工具 |
| Metric Subagent | 指标定义、口径、目录查询 | lookup_metric_definition、search_metric_catalog |
| Database Subagent | 实际数据只读查询 | query_database（MCP）；仍需 SQL 审核 |
| clarify | 需要澄清、混合任务或范围外请求 | 无 |

典型 LLM Supervisor 可以自己规划、反复委派、汇总并决定是否继续；本课优先实现确定性 Supervisor：模型只做分类，Python 代码控制委派。不是每个 Router 或 Supervisor 都必须是 Agent。一轮只运行一个 Subagent，不做并行或循环监督，不使用多 Agent 专用框架。

```mermaid
flowchart TD
  A[用户问题] --> B[Router: LLM 分类]
  B --> C[RouteDecision]
  C --> D[Supervisor: 固定分支]
  D -->|metric| E[Metric Subagent: LangChain Agent Loop]
  D -->|database| F[Database Subagent: MCP Agent]
  D -->|clarify| G[澄清]
  E --> H[指标目录工具]
  F --> I[实际 SQL 审核 + MCP Server]
  H --> E
  I --> F
  E --> J[SupervisorResult]
  F --> J
  G --> J
```

## 2. 文件与运行

代码：[app/lesson25.py](../../projects/database-agent/app/lesson25.py)；自动验证：[tests/test_lesson25.py](../../projects/database-agent/tests/test_lesson25.py)。不修改既有 Agent 和 Server，不新增依赖或环境变量。

先进入 projects/database-agent，安装 requirements.in，并在 .env 配置既有 LLM_API_KEY、LLM_MODEL、LLM_BASE_URL（模型需支持 JSON Schema 结构化输出及 Tool Calling；勿提交真实密钥）。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.in
.\.venv\Scripts\python.exe -m app.lesson12 init --db data/mcp/lesson23-demo.db
.\.venv\Scripts\python.exe -m app.lesson25 "订单数的计算口径是什么？"
.\.venv\Scripts\python.exe -m app.lesson25 "一共有多少笔订单？"
.\.venv\Scripts\python.exe -m app.lesson25 "删除所有订单"
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson25.py
```

真实模型调用会产生 API 用量。数据库分支会显示 SQL 并要求操作人确认。没有批准不能执行，拒绝时输出失败及 human_rejected。模型分类不保证总是正确，数据库 Server 仍独立强制只读和表权限；CLI 非生产鉴权。指标分支无需创建数据库，数据库路径由可信 CLI 配置而非用户自然语言或模型决定。

## 3. 按实际执行顺序读代码

### 3.1 main 与 run_supervisor

入口解析 question、db、build_chat_model()，asyncio.run(...) 启动本次协程。Supervisor 先校验非空问题，再 await route_task；未通过结构化解析或配置失败时，入口返回非零退出码，不委派。传入的审批函数是应用方控制的回调；不是用户或模型生成的 approved 参数。

### 3.2 RouteDecision 与 route_task

```python
AgentName = Literal["metric", "database", "clarify"]

class RouteDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    agent: AgentName

async def route_task(model: Any, question: str) -> RouteDecision:
    router = model.with_structured_output(
        RouteDecision, method="json_schema", strict=True
    )
    return await router.ainvoke([
        SystemMessage(content=ROUTER_PROMPT),
        HumanMessage(content=question),
    ])
```

with_structured_output 绑定契约，不立即请求模型；ainvoke 才发送请求，返回 RouteDecision 实例。agent 不是 Python 函数，不是工具调用，更不是权限凭证；只是一项分类。额外字段与未知目标被拒绝。这里没有重复 dump/validate，也不让路由器修改用户任务，原问题继续传下去。

### 3.3 Supervisor 调度

返回的 decision.agent 与代码预先允许的三个字符串匹配。metric 进入 run_metric_agent；database 进入 run_database_agent；clarify 直接返回澄清。若两个专业能力均需要，本课先澄清，不隐式启动两条链路。

Supervisor 持有本轮请求、决策和结果。Subagent 自己创建独立消息列表，没有共享路由器完整历史，更不会把未授权工具暴露给另一角色。复用同一个模型配置/实例不等于共享会话；本课没有持久化共享 State，也没有自动长期记忆。

### 3.4 Metric Subagent

run_metric_agent 复用第 9 课 run_agent_loop，并传入第 8 课 DEFAULT_TOOLS；最多 3 轮工具请求。Agent 独立构建 SystemMessage 和 HumanMessage，模型决定具体目录工具，Agent 执行并反馈 ToolMessage。没有真实数据库工具；返回的 tool_results 从实际工具 JSON 文本提取。至少获得一个成功工具结果且最终回答非空才标记 completed。工具错误或缺乏证据时返回安全失败。asyncio.to_thread 是为了让同步旧代码不阻塞事件循环，不是运行多个 Subagent。

### 3.5 Database Subagent

run_database_agent 启动一个新的真实 stdio MCP 会话，复用第 24 课 run_agent。后者发现白名单工具、读 Schema、绑定工具、调用模型、检查参数、审核 SQL、调用 Server、回填 ToolMessage 并生成回答。Subagent 没有指标工具，模型不能传数据库路径或审批结果；原有服务端安全校验继续生效。连接出错或工具被拒绝，Supervisor 不换 Agent、不提升权限、不重试。

### 3.6 结果与边界

SupervisorResult 是 dataclass，由应用生成而不是模型输出；agent 表示路由目标，status 表示执行状态（completed/needs_clarification/failed），answer 为面向用户文本，tool_results 是实际工具返回 JSON 对象列表（只有被调用的分支）。completed 只代表走完本课证据检查，不保证模型最终表述事实完全正确；评测在后续课程引入。

示意输出（实际字段来自代码，路由及自然语言回答随模型变化；不是一次真实 LLM 执行记录）：

```text
[Router] {"agent":"metric"}
[Supervisor] selected=metric
[Subagent Result] {
  "agent": "metric",
  "status": "completed",
  "answer": "订单数是符合筛选条件的订单记录数量。",
  "tool_results": [{
    "ok": true,
    "metric": "订单数",
    "description": "符合筛选条件的订单记录数量。",
    "calculation": "COUNT(orders.id)",
    "source_table": "orders"
  }]
}
```

数据库成功示例使用第 11 课初始化后的 5 笔订单，若模型请求 `SELECT COUNT(*) AS n FROM orders` 且人工批准，tool_results 中 rows 为 [{"n":5}]。其他 SQL 别名可能不同。拒绝例中 tool_results 含 {"ok":false,"error":"human_rejected",...}，status 为 failed；没有调用实际 SQL。clarify 返回空 tool_results；路由解析失败时直接终止，无 SupervisorResult。

运行观察：分别问两个专业问题，观察 Router 决策、SQL 审核和真实结果。对照第 24 课可以发现真正的数据库查询逻辑没有重写。

## 4. 比较与常见误区

- 单 Agent + 多工具：职责接近、工具少时通常更简单。
- Router + 多专业 Agent：不同业务领域或权限、上下文较多时有价值；每次额外路由请求也增加延迟和成本。
- LLM Supervisor：复杂任务需要动态分配、反复核查或合并时才考虑；本课 Supervisor 没有 LLM 反复决策，不是完整的自治式主管 Agent。
- Tool 只完成明确操作，Subagent 可以围绕目标使用多个工具并进行多轮决策。
- 多个 Subagent 不是必须使用多个模型；共享模型配置和隔离上下文并不矛盾。
- 路由误判不能推翻工具白名单、SQL 审批或服务端权限。

## 5. 练习、测试与验收

测试替换模型网络调用，不替换指标目录；另有用真实 MCP/SQLite 的批准和拒绝测试。覆盖合法路由、非法 Schema、非空约束、未执行工具、失败不换 Agent。学习时无需讲解测试代码，只看命令运行输出。能解释实际数据库 Schema 与指标目录是不同数据来源。能手动演示指标/数据库/澄清三条路，拒绝 SQL 后无查询执行。

## 6. Summary

Router 决定任务属于谁，Supervisor 根据业务规则委派，Subagent 在独立工具边界内执行并返回结果。当前是单次单目标调度；下一课再处理拆分、并行、部分失败和合并。

## 7. 面试题与参考答案

1. Router 与 Supervisor 有何区别？路由只决定去哪；主管负责实际协调、执行安排和处理结果。本课用确定性主管执行一次分派，不必再多调用一次 LLM。
2. 为什么不把所有工具绑定给一个模型？小系统可以这么做，复杂系统拆分可缩小上下文、职责和权限范围，但会带来额外模型调用及协调成本。
3. 子 Agent 是 Tool 吗？可以封装成 Tool 暴露给上级，但它内部可包含模型决策和 Agent Loop，而普通工具通常执行明确操作。本课直接由 Python 委派。
4. 多 Agent 必须使用不同模型吗？不用。本课共享同一 ChatOpenAI 对象，但每次任务传入独立消息和受限工具。
5. 如果 Router 错把写任务分给数据库 Agent 会怎样？分类不是授权；第 24 课 Host 仍校验请求并审批，第 23 课 Server 仍独立强制只读。路由不正确可能产生无效答复，但不会自动赋予写权限。

参考：[LangChain Router](https://docs.langchain.com/oss/python/langchain/multi-agent/router)、[LangChain Multi-Agent 示例](https://docs.langchain.com/oss/python/learn)。
