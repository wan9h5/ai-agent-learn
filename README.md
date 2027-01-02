# AI Agent Learn

[![Python CI](https://github.com/wan9h5/ai-agent-learn/actions/workflows/python-ci.yml/badge.svg)](https://github.com/wan9h5/ai-agent-learn/actions/workflows/python-ci.yml)

面向具备 Python、Node.js、NestJS、React 和 MySQL 基础的开发者，系统学习 AI Agent 工程开发，并兼顾岗位面试与真实产品落地。

## 学习目标

完成第一轮学习后，目标是能够：

- 解释 LLM 应用、Tool Calling、RAG、Memory、MCP、LangChain、LangGraph 和 Multi-Agent 的工作原理与适用场景。
- 独立开发一个带工具调用、状态管理、权限控制和评测能力的 Agent 应用。
- 设计并实现包含规划、人工审核、工具执行、结果呈现的工作流型 Agent。
- 对 Agent 进行测试、追踪、部署、安全加固与成本控制。
- 回答常见 AI Agent 开发面试问题，并能讲清自己的架构决策。

## 学习方式

**第一课：** [S1-01：直接调用模型 API 与 LangChain 的区别](courses/week-01/s1-01-model-api-and-langchain.md)。配套代码位于 [Database Agent 项目](projects/database-agent/)。

**第二课：** [S1-02：Message、Prompt、Token 与上下文窗口](courses/week-01/s1-02-messages-prompt-context.md)，加入多轮对话、完整轮次裁剪和服务报告的 Token 用量。

**第三课：** [S1-03：Streaming 与 Structured Output](courses/week-01/S1-03-streaming-structured-output.md)，新增流式输出、结构化查询意图提取与 FastAPI 接口。

**第四课：** [S2-01：System Message、User Message 与 Prompt Template](courses/week-02/S2-01-system-user-prompt-template.md)，新增可复用聊天模板、动态变量、历史消息占位符与离线测试。

**第五课：** [S2-02：Pydantic、JSON Schema 与结构化输出校验](courses/week-02/S2-02-pydantic-json-schema-structured-output.md)，新增嵌套业务模型、JSON Schema、严格结构化输出和字段/跨字段校验。

**第六课：** [S2-03：超时、重试、错误分类与模型适配](courses/week-02/S2-03-timeout-retry-error-handling-model-adapter.md)，新增有限重试、指数退避、错误分类、模型适配层和统一 API 错误响应。

**第七课：** [S3-01：Function Calling / Tool Calling 执行机制](courses/week-03/S3-01-function-calling.md)，实现模型提出工具请求、应用执行工具、ToolMessage 回传和单轮工具调用闭环。

**第八课：** [S3-02：工具定义、参数 Schema 与结果返回](courses/week-03/S3-02-tool-definition-schema-results.md)，新增显式 Pydantic 参数 Schema、两个工具、工具注册、参数校验和结果回传。

**第九课：** [S3-03：使用 LangChain 构建 Agent 循环](courses/week-03/S3-03-langchain-agent-loop.md)，将单轮 Tool Calling 扩展为多轮工具调用、消息历史更新、终止判断和最大迭代次数控制。

**第十课：** [S4-01：数据库 Schema 与元数据读取](courses/week-04/S4-01-database-schema-metadata.md)，新增真实 SQLite 元数据读取及 Agent 工具。

**第十一课：** [S4-02：自然语言转 SQL 与结果处理](courses/week-04/S4-02-natural-language-to-sql-results.md)，新增只读 SQL 工具、查询结果结构化返回与自然语言回答。

**第十二课：** [S4-03：只读权限、SQL 限制、超时和人工确认](courses/week-04/S4-03-sql-security-timeout-human-approval.md)，为 Database Agent 增加表白名单、SQLite Authorizer、查询超时和人工审批。

**第十三课：** [S5-01：文档解析、切分与 Embedding](courses/week-05/S5-01-document-loading-splitting-embedding.md)，新增 Markdown/TXT 文档加载、Chunk 切分、硅基流动 BAAI/bge-m3 向量化和 JSONL 持久化。

**第十四课：** [S5-02：向量检索、召回与重排序](courses/week-05/S5-02-vector-retrieval-reranking.md)，复用第十三课索引，新增余弦召回、硅基流动重排、CLI 和 FastAPI 检索接口。

**第十五课：** [S5-03：检索结果注入、来源引用与质量检查](courses/week-05/S5-03-retrieval-context-citation-quality.md)，复用检索结果生成带引用的回答，并由后端校验引用和回填真实来源。

**第十六课：** [S6-01：State、Node、Edge](courses/week-06/S6-01-state-node-edge.md)，以线性图编排第 15 课 RAG。

**第十七课：** [S6-02：条件路由、循环与终止条件](courses/week-06/S6-02-conditional-routing-loop-termination.md)，根据证据充分性选择结束或扩大检索范围，加入业务轮数上限与图步数限制。

**第十八课：** [S6-03：Workflow 与 Agent 的区别及混合架构](courses/week-06/S6-03-workflow-agent-hybrid-architecture.md)，在固定图中加入结构化模型路由，复用指标工具和自适应 RAG，统一结果校验。

**第十九课：** [S7-01：对话状态、短期记忆与长期记忆](courses/week-07/S7-01-conversation-state-and-memory.md)，复用第 18 课混合图，加入按会话隔离的短期历史和按用户持久化的长期偏好；[进阶：LLM 记忆提取、语义检索、去重/冲突/更新与遗忘](courses/week-07/S7-01-advanced-memory.md)。

**第二十课：** [S7-02：Checkpoint、持久化与恢复](courses/week-07/S7-02-checkpoint-persistence-recovery.md)，使用 SQLite Checkpoint 保存两节点工作流的执行状态，按 thread_id 查看和跨进程恢复任务。

**第二十一课：** [S7-03：Human-in-the-loop、暂停、审核与继续](courses/week-07/S7-03-human-in-the-loop.md)，将结构化待办任务计划、动态中断、人工批准/拒绝、SQLite 写入及幂等重试组成任务型 Agent 的最小真实闭环。

**第二十二课：** [S8-01：MCP 架构、Tool、Resource 与 Prompt](courses/week-08/S8-01-mcp-architecture-tool-resource-prompt.md)，通过真实 stdio Client/Server 通信，观察三种能力的发现与访问，复用第 8 课指标工具，不调用模型。

**第二十三课：** [S8-02：使用 Python MCP SDK 编写 MCP Server](courses/week-08/S8-02-python-mcp-server.md)，将第 10～12 课已有数据库结构读取、受控只读 SQL 执行封装为 MCP 能力，并用独立 Client 调试。

**第二十四课：** [S8-03：MCP Client 接入 Agent 与安全边界](courses/week-08/S8-03-mcp-client-agent-security.md)，复用真实数据库 MCP Server，实现模型工具请求、人工审核、协议调用与结果回填，并独立演示订阅通知和缓存刷新。

**第二十五课：** [S9-01：Router、Supervisor、Subagent](courses/week-09/S9-01-router-supervisor-subagent.md)，复用指标目录和 MCP 数据库 Agent，按用户意图单次委派至具有独立能力边界的子 Agent。

采用项目驱动的方式，每学一个知识点就通过 AI 生成或完善对应代码，再逐步阅读、审查和验证。学习重点不只是代码如何写，更是理解代码为什么存在、每一步做什么、数据如何流动，以及约束和校验能解决什么问题。

## 录制课程

- [36 节课程录制总纲](courses/recording/curriculum.md)
- [教学方式与讲解规范](courses/recording/teaching-style.md)
- [第 1 节录制大纲](courses/recording/lessons/lesson01.md)

## 12 周路线

| 周次 | 主题 | 主要成果 |
|---|---|---|
| 1 | LLM 应用基础 | 真实模型 API + FastAPI 对话服务 |
| 2 | Prompt 与可靠输出 | 结构化输出、校验、异常处理 |
| 3 | Tool Calling + LangChain Agent | 可选择并执行多个工具的 Agent |
| 4 | Database Agent | 受权限控制的自然语言只读查询 |
| 5 | RAG | 可检索文档并引用来源的知识库 Agent |
| 6 | LangGraph | 有状态、带条件分支的 Agent 流程 |
| 7 | Memory 与人工审核 | 暂停、审核、持久化和恢复执行 |
| 8 | MCP | MCP Server/Client 与工具接入 |
| 9 | Multi-Agent | 多角色协作原型 |
| 10 | 评测与可观测性 | 可重复运行的评测集、追踪和日志 |
| 11 | 生产工程与部署 | 安全、限流、成本控制和 Docker 部署 |
| 12 | 综合项目与面试 | 通用 AI Agent 工作助手、演示与面试材料 |

课程共 12 个模块、36 节课。当前加速学习节奏为每天 1 节、每周学习 6 天，即每周完成原计划两周的课程进度；以理解和验收为准，不因赶进度跳过复盘。

## 项目

- **课程练习项目：Database Agent**。前期代码载体，逐步练习模型调用、结构化输出、Tool Calling、数据库工具、权限控制和 RAG；不再作为最终综合项目。
- **B 分支：General AI Assistant（通用 AI 工作助手）**。当前课程的主要综合实践方向，面向大众教学，整合对话、工具、RAG、Memory、LangGraph、MCP、人工审核、评测和部署。
- **A 分支：AI4S Workflow Agent**。保留为后续专业项目，待通用课程学习和录制安排完成后继续，重点应用于生物信息学科研流程自动化。

## 文件导航

- docs/learning-methods.md：学习方法
- docs/teaching-principles.md：教学原则与每节课标准
- docs/technical-principles.md：技术选型与工程原则
- docs/projects.md：项目规划
- docs/interview-plan.md：面试学习要求
- docs/continuous-integration.md：GitHub Actions 自动测试说明
- courses/00-roadmap.md：完整课程安排
- courses/recording/：视频录制教学大纲、教学方式规范与逐节录制提纲
- courses/lesson-template.md：每节课模板
- courses/week-01/ 至 courses/week-12/：每周课程目标与 3 节课安排

## 重要约定

- 课程用中文讲解，英文术语附中文解释。
- 录制教学以真实代码为主线，先整体后局部，按执行顺序讲清函数、参数、数据流、设计原因和校验边界；不要求观众以手动敲代码为主要目标。
- 示例优先使用真实、可运行的工程代码，不以伪代码代替核心实现。
- API Key、数据库凭据等通过环境变量配置，不写入代码仓库。
- 每一阶段完成后更新项目代码、README、学习进度和面试清单。
- 课程示例使用的框架/API 若发生变化，应优先核对官方文档后再编写代码。
