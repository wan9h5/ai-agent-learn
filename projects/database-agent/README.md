# Database Agent：持续演进的课程项目

当前阶段：**S1-01 至 S3-03、S4-01 至 S4-03 已加入；S5-01 文档入库、S5-02 向量召回与重排序、S5-03 RAG 回答与来源引用、S6-01 线性图、S6-02 条件图与 S6-03 混合图、S7-01 Memory、S7-02 Checkpoint、S7-03 人工审核与任务执行、S8-01 MCP 架构与能力发现、S8-02 只读数据库 MCP Server、S8-03 MCP Agent 与订阅通知实践已加入。**

项目目前提供真实模型调用、多轮历史、结构化输出、可靠模型调用、LangChain Agent 循环，以及基于 SQLite 的 Database Agent。S4-01 读取真实 Schema；S4-02 根据 Schema 生成并执行只读 SQL；S4-03 在执行前加入表白名单、SQL 权限、查询超时和人工确认。

## S3-01：Function Calling / Tool Calling

课程文档：[S3-01 Function Calling / Tool Calling 执行机制](../../courses/week-03/S3-01-function-calling.md)

新增文件：
- app/lesson07.py：定义指标查询工具、绑定工具、解析模型工具调用请求、通过白名单执行工具、构造 ToolMessage 并将结果交还模型。
- tests/test_lesson07.py：覆盖工具结果、未知工具、tool_call_id 关联、完整工具调用链、直接回答和空输入。

运行示例：

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson07 "查询订单数的定义和计算口径"
~~~

离线测试：

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson07.py
~~~

本节工具查询项目内置指标目录，不连接数据库或执行 SQL。当前实现只演示一轮工具调用；Agent 循环和终止条件安排在 S3-03。

## S3-02：工具定义、参数 Schema 与结果返回

课程文档：[S3-02 工具定义、参数 Schema 与结果返回](../../courses/week-03/S3-02-tool-definition-schema-results.md)

新增文件：
- app/lesson08.py：使用两个职责不同的工具演示显式 Pydantic args_schema、工具注册表、参数校验、业务结果、工具异常和 ToolMessage 回传。
- tests/test_lesson08.py：覆盖 Schema、正常工具结果、别名、未知指标、搜索、非法参数、未知工具、工具异常、多工具调用和模型结果回传。

运行示例：

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson08 schema
.\.venv\Scripts\python.exe -m app.lesson08 lookup "订单数"
.\.venv\Scripts\python.exe -m app.lesson08 search "订单"
.\.venv\Scripts\python.exe -m app.lesson08 ask "订单数的定义和计算口径是什么？"
~~~

离线测试：

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson08.py
~~~

schema、lookup 和 search 命令不调用模型；ask 命令使用已有 .env 配置并产生真实模型请求。测试使用 FakeModel，不需要 API Key。

本节仍使用内置指标目录，不连接真实数据库，不执行 SQL；只实现一轮工具调用，不包含持续 Agent 循环。

## S3-03：使用 LangChain 构建 Agent 循环

课程文档：[S3-03 使用 LangChain 构建 Agent 循环](../../courses/week-03/S3-03-langchain-agent-loop.md)

新增文件：
- app/lesson09.py：复用原有工具和注册表，加入多轮 Agent Loop、完整消息历史、最大工具调用轮次和不带工具的最终归纳。
- tests/test_lesson09.py：覆盖多轮工具调用、单轮多个工具、直接回答、最大轮次、未知工具、非法配置和最终归纳边界。

运行示例：

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson09 schema
.\.venv\Scripts\python.exe -m app.lesson09 ask "先解释订单数的定义，再搜索销售相关指标，并总结两者的区别。"
.\.venv\Scripts\python.exe -m app.lesson09 ask "查询订单数并搜索销售指标" --max-iterations 3
~~~

离线测试：

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson09.py
~~~

本节复用原有 .env 和模型配置，不新增依赖。最大轮次限制的是模型请求工具的轮数；达到上限后，最多再进行一次不绑定工具的最终归纳。本节仍不连接真实数据库，也不执行 SQL。

---

## S4-01：数据库 Schema 与元数据读取

课程文档：[S4-01 数据库 Schema 与元数据读取](../../courses/week-04/S4-01-database-schema-metadata.md)

新增文件：
- app/lesson10.py：读取 SQLite 表、列、声明类型和外键；通过闭包固定数据库路径并提供 Schema 工具。
- tests/test_lesson10.py：覆盖正常 Schema、缺失数据库和空数据库。

## S4-02：自然语言转 SQL 与结果处理

课程文档：[S4-02 自然语言转 SQL 与结果处理](../../courses/week-04/S4-02-natural-language-to-sql-results.md)

新增文件：
- app/lesson11.py：初始化示例数据、只读 SQL 执行、Schema/SQL 两个工具、Agent 入口和 CLI。
- tests/test_lesson11.py：覆盖查询结果、空结果、行数上限、只读限制、Schema 前置条件和完整 Agent 工具调用链。

运行示例：

~~~powershell
python -m app.lesson11 init
python -m app.lesson11 schema
python -m app.lesson11 sql "SELECT name, amount_cents FROM orders"
python -m app.lesson11 ask "统计每个客户的订单数量和消费总额，金额按元展示。"
python -m pytest tests/test_lesson11.py -q
~~~

init/schema/sql 不需要模型 API Key；ask 沿用现有 .env。数据库路径由后端闭包绑定，不作为模型工具参数。本节提供基础只读保护和 100 行返回上限。

## S4-03：只读权限、SQL 限制、超时和人工确认

课程文档：[S4-03 只读权限、SQL 限制、超时和人工确认](../../courses/week-04/S4-03-sql-security-timeout-human-approval.md)

新增文件：
- app/lesson12.py：在原有 Agent Loop 上增加只读连接、表白名单、SQLite Authorizer、查询超时、行数限制和人工确认回调。
- tests/test_lesson12.py：覆盖 SQL 权限、未授权表、危险函数、查询超时、人工拒绝/批准及完整 Agent 调用链。

运行示例：

~~~powershell
python -m app.lesson12 init
python -m app.lesson12 schema
python -m app.lesson12 sql "SELECT COUNT(*) AS order_count FROM orders"
python -m app.lesson12 ask "统计每个客户的订单数量和消费总额，金额按元展示。"
python -m pytest tests/test_lesson12.py -q
~~~

sql 和 ask 在执行查询前都会展示 SQL 并要求输入 y。没有人工确认回调时，工具默认拒绝执行。init/schema/sql 不需要模型 API Key；ask 沿用现有 .env。

本节没有重新实现 Agent Loop，而是复用第九课的 run_agent_loop，只替换为具备后端安全控制的数据库工具。

第四周完成后，Database Agent 已具备 Schema 读取、自然语言转 SQL、查询结果处理和基础安全控制。下一周进入 RAG。


## S5-01：文档解析、切分与 Embedding

课程文档：[S5-01 文档解析、切分与 Embedding](../../courses/week-05/S5-01-document-loading-splitting-embedding.md)

新增文件：
- app/lesson13.py：加载 Markdown/TXT、构建 LangChain Document、递归文本切分、Embedding、向量校验和 JSONL 持久化。
- tests/test_lesson13.py：使用 FakeEmbeddings 离线测试文档读取、切分、元数据、向量校验和保存。
- knowledge_base/：包含数据库数据字典和业务指标口径两份示例知识文档。

运行示例：

~~~powershell
python -m app.lesson13 preview
python -m app.lesson13 preview --chunk-size 400 --chunk-overlap 60
python -m app.lesson13 ingest
python -m pytest tests/test_lesson13.py -q
~~~

preview 不调用模型；ingest 调用 Embedding API，默认使用硅基流动免费 Embedding 模型 BAAI/bge-m3（1024 维）；配置 SILICONFLOW_API_KEY、EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1 和 EMBEDDING_MODEL=BAAI/bge-m3。Embedding 密钥与聊天模型密钥分开保存。向量输出为 data/rag/lesson13_embeddings.jsonl，生成数据不提交到 Git。


## S5-02：向量检索、召回与重排序

课程文档：[S5-02 向量检索、召回与重排序](../../courses/week-05/S5-02-vector-retrieval-reranking.md)

第 14 节直接读取第 13 节的 Embedding JSONL。BAAI/bge-m3 编码查询，余弦相似度选出候选，BAAI/bge-reranker-v2-m3 重排。响应保留初始候选、最终结果、Chunk 来源和两种分数。

~~~powershell
python -m app.lesson14 "客单价的分母是客户数吗？" --candidate-k 8 --top-n 3
python -m app.lesson14 "客单价的分母是客户数吗？" --vector-only
python -m uvicorn app.lesson14_api:app --host 127.0.0.1 --port 8000
python -m pytest -q tests/test_lesson14.py
~~~

以 JSON 方式向 `POST /retrieval/search` 发送 `query`、`candidate_k`、`top_n` 和 `rerank`，接口文档位于 `/docs`。CLI 和 API 沿用第 13 节的 `SILICONFLOW_API_KEY`。首次创建索引使用 `python -m app.lesson13 ingest`。

## S5-03：检索结果注入、来源引用与质量检查

课程文档：[S5-03 检索结果注入、来源引用与质量检查](../../courses/week-05/S5-03-retrieval-context-citation-quality.md)

新增文件：app/lesson15.py、app/lesson15_api.py、tests/test_lesson15.py。

运行示例：
```powershell
python -m app.lesson15 "客单价的分母是客户数吗？"
python -m app.lesson15 "客单价的分母是客户数吗？" --vector-only
python -m uvicorn app.lesson15_api:app --host 127.0.0.1 --port 8000
python -m pytest -q tests/test_lesson15.py
```

本节复用第 14 节检索，完成证据上下文注入、结构化回答、引用校验和后端来源回填。

## 自动测试（GitHub Actions）

仓库已配置 [Python CI](../../.github/workflows/python-ci.yml)：向 main 推送代码、创建/更新 Pull Request 或手动触发时，自动在 Python 3.12 环境中安装依赖、检查依赖冲突、编译 Python 文件并运行全部离线测试。

本地复现：

~~~powershell
python -m pip install -r requirements.in
python -m pip check
python -m compileall -q app tests
python -m pytest -q
~~~

CI 不需要真实模型或硅基流动 API Key；模型和 Embedding 调用均使用 Mock/Fake 测试对象，不会产生 API 费用。详细说明见 [自动测试文档](../../docs/continuous-integration.md)。


### CI 首次验收结果

2026-12-08 首次完整 GitHub Actions 回归测试通过：Python 3.12，183 passed，4 warnings；依赖一致性检查和 Python 编译检查均通过。详见 [GitHub Actions Run #11](https://github.com/wan9h5/ai-agent-learn/actions/runs/48041399868)。

## S6-01：State、Node、Edge

课程文档：[S6-01 State、Node、Edge](../../courses/week-06/S6-01-state-node-edge.md)

新增文件：`app/lesson16.py`。本节使用 LangGraph 组织第 15 节已有的 RAG 能力，不重复实现检索与回答逻辑。

安装本节依赖：

```powershell
python -m pip install "langgraph==1.3.3"
```

运行示例：

```powershell
python -m app.lesson16 "客单价的分母是客户数吗？"
python -m app.lesson16 "客单价的分母是客户数吗？" --vector-only
```

本节以线性图演示 State、Node、Edge、START/END、compile 和 invoke。条件路由与循环安排在 S6-02。


## S6-02：条件路由、循环与终止条件

课程文档：[S6-02 条件路由、循环与终止条件](../../courses/week-06/S6-02-conditional-routing-loop-termination.md)

新增 `app/lesson17.py` 和 `tests/test_lesson17.py`。复用第 15 课 RAG 与第 16 课 State/校验；证据不足时扩展检索范围并循环，达到最大尝试次数后保留不足说明。

```powershell
python -m app.lesson17 "客单价的分母是客户数吗？"
python -m app.lesson17 "如何识别退款订单？" --candidate-k 2 --top-n 1 --max-attempts 3 --vector-only
python -m pytest -q tests/test_lesson17.py
```

不新增依赖或环境变量，沿用第 16 课的 LangGraph 和 RAG 配置。

## S6-03：Workflow 与 Agent 的区别及混合架构

课程文档：[S6-03](../../courses/week-06/S6-03-workflow-agent-hybrid-architecture.md)。新增 `app/lesson18.py`，复用第 8 课指标目录工具和第 17 课 RAG，演示由 LLM 提出路由决策、后端执行固定分支。该例是业务知识问答机制实验，不要求把第 10–12 课 SQL 工具提前全部接入；完整任务型应用在第 12 模块整合。

```powershell
python -m app.lesson18 "订单数的计算口径是什么？"
python -m pytest -q tests/test_lesson18.py
```

## S7-01：对话状态、短期记忆与长期记忆

课程文档：[S7-01 对话状态、短期记忆与长期记忆](../../courses/week-07/S7-01-conversation-state-and-memory.md)

新增 `app/lesson19.py`、`tests/test_lesson19.py`。同会话历史保留最近完整轮次；SQLite 保存用户显式设置的关注指标，跨会话和重启可读取。复用第 18 课混合图，不新增依赖或环境变量。

```powershell
python -m app.lesson19 --user-id alice --session-id s1
python -m pytest -q tests/test_lesson19.py
```

控制命令：`/remember 销售额`、`/recall`、`/forget`、`/history`、`/clear`、`/session s2`、`/exit`。默认长期记忆文件 data/memory/lesson19.sqlite3 不纳入 Git；短期历史重启即清空。CLI user_id 不是鉴权。本节不包含 Checkpoint 和任务恢复。

### S7-01 进阶：自动提取与语义长期记忆

课程文档：[第 19 课进阶](../../courses/week-07/S7-01-advanced-memory.md)。新增 `app/lesson19_memory_store.py`、`app/lesson19_advanced.py`；基础版不变。复用聊天模型、Embedding 配置、第 18 课混合图和短期历史。独立 SQLite 文件存储用户记忆及向量。

```powershell
python -m app.lesson19_advanced --user-id alice --session-id s1
python -m app.lesson19_advanced --user-id alice --session-id s2 --auto-remember
python -m pytest -q tests/test_lesson19_memory_store.py tests/test_lesson19_advanced.py
```

`/learn 原文` 显式提取，`/replace 原文` 允许同槽位更新，`/memories`、`/search 问题` 查看和召回，`/forget key`、`/forget-all`、`/purge-expired` 管理遗忘。默认自动提取关闭（以 --auto-remember 演示普通问答）；一般陈述不覆盖冲突，明确纠正时模型可提出更新标记；可选 `--ttl-days`。不新增依赖。真实模型/Embedding 请求使用原 .env，勿提交密钥或记忆数据库。

## S7-02：Checkpoint、持久化与恢复

课程文档：[S7-02](../../courses/week-07/S7-02-checkpoint-persistence-recovery.md)。新增 app/lesson20.py，复用第 8 课指标工具，使用 SqliteSaver 和静态断点演示跨进程恢复，不调用 LLM。

```powershell
python -m pip install -r requirements.in
python -m app.lesson20 --thread-id task-001 start 订单数
python -m app.lesson20 --thread-id task-001 inspect
python -m app.lesson20 --thread-id task-001 resume
python -m app.lesson20 --thread-id task-001 history
```

默认数据库 data/checkpoints/lesson20.sqlite3 不纳入 Git；同一任务使用相同 thread_id 和数据库文件。首次启动用新 ID；人工审核在下一课。requirements.txt 已同步成功 CI 的完整依赖快照；requirements.in 记录直接依赖。

## S7-03：Human-in-the-loop、暂停、审核与继续

课程文档：[S7-03](../../courses/week-07/S7-03-human-in-the-loop.md)。新增 `app/lesson21.py`，将结构化任务计划、interrupt、Command(resume=...)、条件路由和真实 SQLite 待办写入组合为最小任务闭环。默认模型入口复用第 6 课配置与重试；`--title` 为无需 API Key 的演示入口。

```powershell
python -m app.lesson21 --thread-id todo-001 start "完成接口文档" --title
python -m app.lesson21 --thread-id todo-001 inspect
python -m app.lesson21 list
python -m app.lesson21 --thread-id todo-001 approve
python -m app.lesson21 list
python -m app.lesson21 --thread-id todo-001 history
python -m app.lesson21 --thread-id todo-002 start "取消这条待办" --title
python -m app.lesson21 --thread-id todo-002 reject
```

默认使用 data/checkpoints/lesson21.sqlite3（不纳入 Git）；可用 --db 隔离演示数据。在同一文件中分别保存 Checkpoint 和业务待办表 lesson21_todos。批准前不创建记录，拒绝不写业务表；稳定 task_id 与唯一约束保障已批准写入重试不重复。仅当已批准执行节点待重试时使用 retry。CLI 不提供生产级鉴权或并发审批，不支持任意 SQL，不改变第 18/19 课问答入口。依赖不变。

## 最小文档管理与检索降级

在 knowledge_base 中新增、更新或删除 Markdown/TXT，运行 `python -m app.lesson13 list` 查看文档并使用 `python -m app.lesson13 ingest` 重建完整索引；空目录重建会清空旧索引。本地文件管理是 CLI 入门方案，不新增服务。重排暂时不可用时使用已有向量召回并返回警告；索引损坏、错误响应与配置错误仍报错。

## S8-01：MCP 架构、Tool、Resource 与 Prompt

课程文档：[S8-01](../../courses/week-08/S8-01-mcp-architecture-tool-resource-prompt.md)。新增 `app/lesson22.py`（CLI Host + MCP Client）、`app/lesson22_server.py`（最小 Server）、`tests/test_lesson22.py`（真实 stdio 通信）。复用第 8 课指标工具和目录。无需模型、密钥、数据库或外部服务。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.in
.\.venv\Scripts\python.exe -m app.lesson22 "订单数"
.\.venv\Scripts\python.exe -m app.lesson22 "不存在的指标"
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson22.py
```

本课新增固定 `mcp==2.0.0`（官方 SDK v2），Host 自动通过 stdio 启动 Server 并协商协议，依次发现和使用 Tool、Resource、Prompt。第 23 课深入 Server，第 24 课接入 Agent 与安全控制。requirements.in 是当前直接依赖清单；requirements.txt 已同步第 22 课成功 CI 的 Linux/Python 3.12 依赖快照；Windows 推荐使用 requirements.in。

## S8-02：使用 Python MCP SDK 编写 MCP Server

课程文档：[S8-02](../../courses/week-08/S8-02-python-mcp-server.md)。新增 `app/lesson23_server.py`（真实数据库 Server）、`app/lesson23.py`（调试 Client）、`tests/test_lesson23.py`。复用第 10～12 课已有 SQLite 代码，固定后端数据库路径配置、表白名单、行数和查询超时。无需 LLM 或 API Key；依赖不变。

```powershell
.\.venv\Scripts\python.exe -m app.lesson12 init --db data/mcp/lesson23-demo.db
.\.venv\Scripts\python.exe -m app.lesson23
.\.venv\Scripts\python.exe -m app.lesson23 "SELECT SUM(amount_cents) / 100.0 AS sales_yuan FROM orders"
.\.venv\Scripts\python.exe -m app.lesson23 "DELETE FROM orders"
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson23.py
```

默认查询返回 5 笔订单；删除请求返回工具错误。通过 Resource 读取授权表真实 Schema，通过 Prompt 获取分析消息。可使用 Inspector 独立调试，启动/连接方式见讲义。本课为可信本地调用演示，不包含生产级鉴权或 Agent 适配。

## S8-03：MCP Client 接入 Agent 与安全边界

课程文档：[S8-03](../../courses/week-08/S8-03-mcp-client-agent-security.md)。`app/lesson24.py` 复用第 23 课数据库 Server，发现工具、适配模型工具定义、读取 Schema、人工审核并实际调用 MCP，再将结果反馈给 LLM。独立的 `app/lesson24_subscription.py` 和 `app/lesson24_subscription_server.py` 演示真实订阅与缓存刷新，不修改第 23 课 Server；依赖不变。

```powershell
.\.venv\Scripts\python.exe -m app.lesson12 init --db data/mcp/lesson23-demo.db
.\.venv\Scripts\python.exe -m app.lesson24 "一共有多少笔订单？"
.\.venv\Scripts\python.exe -m app.lesson24_subscription
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson24.py tests/test_lesson24_boundary.py tests/test_lesson24_subscription.py
```

Agent 需既有 `.env` 模型配置，订阅和离线测试无需 Key。本地可信 stdio 示例不实现生产远程认证。查询前必须批准实际 SQL，Server 仍独立强制只读及表权限等限制。

## S9-01：Router、Supervisor、Subagent

课程文档：[S9-01](../../courses/week-09/S9-01-router-supervisor-subagent.md)。新增 `app/lesson25.py`，复用第 8/9 课指标 Agent 和第 24 课真实 MCP Database Agent；模型结构化路由、确定性 Supervisor、一次单目标委派、独立工具集合和失败返回。不新增依赖。

```powershell
.\.venv\Scripts\python.exe -m app.lesson12 init --db data/mcp/lesson23-demo.db
.\.venv\Scripts\python.exe -m app.lesson25 "订单数的计算口径是什么？"
.\.venv\Scripts\python.exe -m app.lesson25 "一共有多少笔订单？"
.\.venv\Scripts\python.exe -m app.lesson25 "删除所有订单"
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson25.py
```

沿用既有模型 .env；数据库分支仍需人工批准实际 SQL，并受第 23/24 课安全策略约束。单次只执行一个专业 Agent；本课不实现并行调度、共享长期状态或自治式主管循环。
