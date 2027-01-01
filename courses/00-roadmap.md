# AI Agent 学习路线总表

## 总目标

系统掌握通用 AI Agent 工程开发，完成一个通用 AI 工作助手，并为后续 AI4S 专业实践建立技术基础。

课程共 12 个模块、36 节课。原始课程结构为每周 3 节；当前加速学习节奏为每天 1 节、每周学习 6 天，即每周完成原计划两周的课程进度。学习节奏不替代理解、测试和阶段复盘。

## 12 个模块安排

### 第 1 模块：大模型应用基础
- S1-01：直接调用模型 API 与 LangChain 的区别
- S1-02：Message、Prompt、Token 与上下文窗口
- S1-03：Streaming 与 Structured Output
- 阶段成果：理解模型接入、消息、上下文、流式与结构化输出。

### 第 2 模块：Prompt 与可靠输出
- S2-01：System/User Message 与 Prompt Template
- S2-02：Pydantic、JSON Schema 与结构化输出校验
- S2-03：超时、重试、错误分类与模型适配
- 阶段成果：可复用 Prompt、结构化校验和可靠模型调用。

### 第 3 模块：Tool Calling 与 LangChain Agent
- S3-01：Function Calling / Tool Calling 执行机制
- S3-02：工具定义、参数 Schema 与结果返回
- S3-03：使用 LangChain 构建 Agent 循环
- 阶段成果：工具定义、参数校验、工具执行和 Agent Loop。

### 第 4 模块：Database Agent
- S4-01：数据库 Schema 与元数据读取
- S4-02：自然语言转 SQL 与结果处理
- S4-03：只读权限、SQL 限制、超时和人工确认
- 阶段成果：受后端权限控制的自然语言只读查询。

### 第 5 模块：RAG
- S5-01：文档解析、切分与 Embedding
- S5-02：向量检索、召回与重排序
- S5-03：检索结果注入、来源引用与质量检查
- 阶段成果：能够检索知识并基于证据回答的 RAG 流程。

### 第 6 模块：LangGraph
- S6-01：State、Node、Edge
- S6-02：条件路由、循环与终止条件
- S6-03：Workflow 与 Agent 的区别及混合架构
- 阶段成果：有状态、带条件分支的 Agent 工作流。

### 第 7 模块：Memory 与人工审核
- S7-01：对话状态、短期记忆与长期记忆
- S7-02：Checkpoint、持久化与恢复
- S7-03：Human-in-the-loop、暂停、审核与继续（任务型 Agent 低风险本地写入实践）
- 阶段成果：支持记忆、暂停、审核和恢复的任务执行流程。

### 第 8 模块：MCP
- S8-01：MCP 架构、Tool、Resource 与 Prompt
- S8-02：使用 Python MCP SDK 编写 MCP Server
- S8-03：MCP Client 接入 Agent 与安全边界（补充实践：订阅变化通知、动态能力发现与缓存刷新）
- 阶段成果：可被 Agent 或其他客户端发现和调用的 MCP 能力，并通过真实订阅演示理解列表变化与资源内容更新的区别。

### 第 9 模块：Multi-Agent
- S9-01：Router、Supervisor、Subagent
- S9-02：委派、并行、结果合并与失败处理
- S9-03：何时采用多 Agent，以及复杂度控制
- 阶段成果：多角色 Agent 协作原型及架构取舍能力。

### 第 10 模块：评测与可观测性
- S10-01：Tracing、日志、Token、延迟和成本
- S10-02：评测数据集、成功率与工具调用准确率
- S10-03：规则评测、LLM-as-a-Judge 与回归测试
- 阶段成果：可重复运行的 Agent 评测集、Trace 和运行报告。

### 第 11 模块：生产工程与部署
- S11-01：Prompt Injection、最小权限和数据隔离
- S11-02：超时、重试、幂等性、并发和限流
- S11-03：Docker、认证授权、监控和配置管理
- 阶段成果：具备基本安全、可靠性和部署能力的 Agent 服务。

### 第 12 模块：通用 AI Agent 综合项目
- S12-01：通用 AI Agent 项目架构设计（任务计划、上下文工程）
- S12-02：整合 LangGraph、工具、RAG、Memory 与人工审核（任务计划、审核、执行闭环）
- S12-03：部署、测试、项目文档与架构复盘（最终增加简单 React + FastAPI 界面）
- 阶段成果：General AI Assistant（通用 AI 工作助手）端到端应用。

## 项目分支

- **课程练习项目：Database Agent。** 承载前期模型调用、Tool Calling、数据库工具和 RAG 学习，不再作为最终综合项目。
- **B 分支：General AI Assistant。** 本套通用课程的综合实践项目，面向大众教学和课程录制。
- **A 分支：AI4S Workflow Agent。** 保留为后续专业实践，待通用课程学习和录制安排完成后继续。

## 课程完成标准

每节课均应有真实代码、执行链路解释、设计原因、关键约束、测试与阶段总结。录制大纲另存于 [courses/recording/](recording/README.md)，并与实际代码保持一致。
