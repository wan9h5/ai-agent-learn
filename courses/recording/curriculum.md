# AI Agent 系列课程录制大纲

版本：V1.0（第一版）
课程规模：12 个模块，36 节课。
教学主线：通用 AI Agent 工程开发。
长期专业实践：AI4S Workflow Agent（独立 A 分支）。

## 课程定位与项目关系

本套课程先学习通用 AI Agent 技术，再通过一个通用 AI 工作助手完成综合实践。

项目分工：

- **前期学习代码：Database Agent。** 已有课程代码的承载项目，用于逐步学习模型调用、结构化输出、Tool Calling、数据库工具和 RAG。它是学习过程中的练习项目，不再作为最终综合项目。
- **B 分支：General AI Assistant（通用 AI 工作助手）。** 当前课程的主要综合实践方向，面向大众、便于教学和录制。逐步整合对话、工具、RAG、Memory、LangGraph、MCP、人工审核、评测和部署。
- **A 分支：AI4S Workflow Agent。** 保留为后续专业项目，待通用课程学习和录制安排完成后再继续。将通用 Agent 能力应用于生物信息学和科研流程自动化。

## 教学方式

课程对照仓库中的真实代码讲解，不要求观众以手写代码为主要学习方式。重点解释代码为什么存在、每一步做什么、数据如何流动、为什么要约束输出、为什么要做校验，以及设计的能力边界。

详细规范见 [teaching-style.md](teaching-style.md)。

## 从 0 到 1 的教学原则

详见 [教学原则第 10 节](../../docs/teaching-principles.md#10-从-0-到-1以最小真实闭环为目标)。优先真实、简单、可运行的最小闭环；每节围绕一个核心机制，不为展示 API 增加不必要的逻辑。区分通用机制、业务特化及教学简化；不要把示例中的固定槽位、CLI 命令等视为通用产品设计。先完整函数，再按实际调用顺序讲解；保留必要校验、安全和可靠性，不重复转换和过早抽象。独立机制实验不要求预先整合后续内容，综合项目才复用已有能力形成真实应用。保持 36 节，明显超出一课容量的进阶内容作为选学。

## 贯穿全课程的工程化思维

工程化思维是整套课程的重要主线，但不单独安排一节把所有设计模式一次讲完，也不在每节课机械罗列所有概念。应当在代码实际涉及某种设计时，顺势解释它背后的工程思想，让学习者在不同场景中逐渐建立联系。

| 工程思想 | 对应课程 | 在讲解中需要说明的内容 |
|---|---|---|
| 职责分离与模块化 | S1-01、S2-03、S4、S12 | 为什么配置、模型调用、业务逻辑、工具和 API 要分层；模块边界如何降低修改成本。 |
| 抽象、接口与依赖解耦 | S1-01、S2-03、S3、S8 | 为什么需要统一接口、Protocol、Adapter；如何替换具体实现而不影响调用方。 |
| 数据契约与约束 | S1-03、S2-02、S3-02、S5-03 | 为什么需要 Pydantic、JSON Schema、参数校验和稳定返回结构；格式正确与语义正确的区别。 |
| 控制权与信任边界 | S3、S4-03、S8-03、S11-01 | 模型负责提出建议，后端负责校验和执行；Prompt 不能代替权限系统。 |
| 状态管理与生命周期 | S1-02、S3-03、S6、S7 | 状态由谁持有、如何更新、何时持久化、如何恢复，为什么不能把状态散落在全局变量中。 |
| 可靠性与失败处理 | S2-03、S3-03、S4、S11-02 | 超时、重试、幂等、错误分类、终止条件和失败后的状态处理。 |
| 可追溯性与证据管理 | S5、S10 | 为什么保留来源、引用、执行记录和 Trace；如何知道答案或结果从哪里来。 |
| 复杂度与成本控制 | S6-03、S9、S10、S11 | 为什么不是什么都交给 Agent；如何权衡灵活性、可维护性、Token、延迟和成本。 |
| 简洁性与避免过度设计（KISS） | 贯穿全部课程，尤其 S2-02、S7-01 | 不把简单问题复杂化，不添加多此一举的逻辑；已通过结构化输出解析和校验的稳定实例直接使用，避免重复转换和同层校验；只在真实的业务、异常或信任边界需要时增加逻辑。 |

讲解原则：先讲当前代码正在解决的问题，再把它联系到对应工程思想。比如讲 Protocol 时讲接口抽象，讲 Pydantic 时讲数据契约，讲 Checkpoint 时讲状态持久化。不要把这些内容集中成一堂脱离代码的理论课。

## 课程总览

| 模块 | 主题 | 课程编号 | 模块成果 |
|---|---|---|---|
| 1 | 大模型应用基础 | S1-01 至 S1-03 | 理解模型接入、消息、上下文、流式与结构化输出 |
| 2 | Prompt 与可靠输出 | S2-01 至 S2-03 | 可复用 Prompt、结构化校验、可靠模型调用 |
| 3 | Tool Calling 与 Agent | S3-01 至 S3-03 | 工具定义、参数校验、Agent Loop |
| 4 | Database Agent | S4-01 至 S4-03 | Schema 读取、自然语言 SQL、后端安全控制 |
| 5 | RAG | S5-01 至 S5-03 | 文档入库、向量检索、基于证据的回答 |
| 6 | LangGraph | S6-01 至 S6-03 | 有状态图、条件路由、Workflow/Agent 混合架构 |
| 7 | Memory 与人工审核 | S7-01 至 S7-03 | 记忆、Checkpoint、暂停审核与恢复 |
| 8 | MCP | S8-01 至 S8-03 | MCP Server/Client 与能力接入 |
| 9 | Multi-Agent | S9-01 至 S9-03 | Agent 路由、委派、并行和协作 |
| 10 | 评测与可观测性 | S10-01 至 S10-03 | Trace、评测集、回归测试 |
| 11 | 生产工程与部署 | S11-01 至 S11-03 | 安全、可靠性、部署和监控 |
| 12 | 通用 AI Agent 综合项目 | S12-01 至 S12-03 | General AI Assistant 端到端应用 |

---

## 模块 1：大模型应用基础

### S1-01：直接调用模型 API 与 LangChain 的区别

**教学目标：** 理解模型 API 的请求/响应机制，区分直接 HTTP 调用、SDK 与 LangChain 抽象。

**代码讲解顺序：**
1. 项目文件职责：config.py、messages.py、direct_api.py、langchain_api.py、cli.py。
2. Settings 配置模型：字段、环境变量读取、密钥保护和配置校验。
3. build_messages：System/User 消息结构、空输入校验。
4. direct_api.ask：HTTP 请求、认证头、请求体、超时、状态码和响应解析。
5. langchain_api.create_model：ChatOpenAI 初始化与参数含义。
6. langchain_api.ask：invoke、AIMessage 和正文提取。
7. cli.main：配置加载、后端选择、HTTP Client 生命周期和错误处理。
8. 运行演示：执行两种调用方式，结合终端输出和必要的临时 print 观察请求前后的数据。

**重点讲清：** HTTP、SDK、LangChain 的层次关系；HTTP 200 不代表答案正确；AIMessage 不等于原始 JSON；连接复用不等于对话记忆；为什么配置和业务代码要分离。

### S1-02：Message、Prompt、Token 与上下文窗口

**教学目标：** 理解消息角色、历史传递、上下文预算和多轮对话状态。

**代码讲解顺序：**
1. 消息列表的数据结构与 Role。
2. Conversation 类及其内部状态。
3. turn() 如何构建本轮 pending 消息。
4. invoke() 如何使用显式历史。
5. 成功后如何提交 user/assistant 完整轮次。
6. keep_turns 如何裁剪历史。
7. 失败时为什么不提交半轮。
8. usage_metadata 如何读取 Token 用量。
9. chat_cli 的 /history、/reset、/exit。

**重点讲清：** 历史记录与本次发送上下文的区别；为什么要保留 assistant 消息；按轮次裁剪的边界；Token 不等于字符数；上下文窗口与输出 Token 预算的区别；进程内历史不等于长期记忆。

### S1-03：Streaming 与 Structured Output

**教学目标：** 理解流式输出、结构化输出及其校验边界。

**代码讲解顺序：**
1. stream_text() 的流式调用。
2. yield 如何逐块交付内容。
3. CLI 如何增量显示文本。
4. QueryIntent 等 Pydantic Schema。
5. with_structured_output() 如何绑定输出结构。
6. FastAPI SSE 接口与 JSON 接口。
7. 流中断、错误事件和完成事件。
8. 运行演示：观察流式片段如何逐步输出，以及结构化结果如何返回。

**重点讲清：** Streaming 改变的是交付方式，不代表模型一定更快完成；普通文本 JSON 与 Schema 约束的区别；字段格式校验与业务语义校验的区别；流开始后发生错误时为什么不能伪装成正常完成。

---

## 模块 2：Prompt 与可靠输出

### S2-01：System Message、User Message 与 Prompt Template

**教学目标：** 理解提示词的职责分离、模板化和动态变量注入。

**代码讲解顺序：**
1. System/User Message 的角色边界。
2. ChatPromptTemplate 的定义。
3. 模板变量和 invoke 输入。
4. MessagesPlaceholder。
5. 历史消息转换。
6. system 消息过滤和角色校验。
7. CLI 的 preview/ask 入口。
8. 运行演示：打印模板最终生成的消息列表，观察角色和变量替换结果。

**重点讲清：** 为什么系统指令与用户输入分开；模板解决重复拼接问题；变量缺失或历史角色异常会造成什么问题；Prompt 不是权限系统。

### S2-02：Pydantic、JSON Schema 与结构化输出校验

**教学目标：** 理解 Pydantic 模型、Schema 生成、严格输出和业务校验。

**代码讲解顺序：**
1. FilterCondition 嵌套模型。
2. DatabaseQueryIntent 主模型。
3. Literal、Field、Annotated 等类型约束。
4. field_validator。
5. model_validator。
6. model_json_schema()。
7. with_structured_output()。
8. model_validate() 与 model_validate_json()。
9. 运行演示：观察合法输出、字段错误和跨字段校验失败时的终端信息。

**重点讲清：** Schema 为什么存在；类型约束能解决什么；字段校验与跨字段校验区别；模型输出符合格式不代表业务含义正确；为什么下游系统需要稳定的数据契约。

### S2-03：超时、重试、错误分类与模型适配

**教学目标：** 理解可靠调用层、错误分类和模型适配器。

**代码讲解顺序：**
1. ErrorCategory 与 ErrorClassification。
2. classify_error()。
3. RetryPolicy。
4. invoke_with_retry()。
5. 指数退避与 jitter。
6. QueryIntentModelAdapter Protocol。
7. LangChainQueryIntentAdapter。
8. ReliableQueryService。
9. CLI/FastAPI 统一使用 Service。
10. 错误到 HTTP 状态码的映射。

**重点讲清：** 为什么只重试暂时性错误；max_attempts 是否包含第一次请求；Protocol 的接口约定作用；Adapter 如何隔离模型实现；Service 为什么统一承载重试和业务调用。

---

## 模块 3：Tool Calling 与 Agent

### S3-01：Function Calling / Tool Calling 执行机制

**教学目标：** 理解模型提出工具请求、应用执行工具、结果回传模型的完整闭环。

**代码讲解顺序：**
1. @tool 工具定义。
2. bind_tools()。
3. AIMessage.tool_calls。
4. execute_tool_calls()。
5. 工具注册表与白名单。
6. ToolMessage 和 tool_call_id。
7. follow_up_messages。
8. 第二次模型调用。
9. 单轮闭环的边界。

**重点讲清：** 模型只提出调用请求，程序才真正执行；为什么要校验工具名称和参数；tool_call_id 为什么必须对应；为什么工具结果还要交回模型。

### S3-02：工具定义、参数 Schema 与结果返回

**教学目标：** 理解工具的职责、参数约束、注册分发和结果协议。

**代码讲解顺序：**
1. 多个工具函数。
2. Pydantic args_schema。
3. 工具 Schema 展示。
4. DEFAULT_TOOLS。
5. Tool Registry。
6. 参数校验与工具 invoke。
7. 正常结果、业务错误、执行异常。
8. ToolMessage 组装。
9. 运行演示：观察不同工具的参数、执行结果和错误返回。

**重点讲清：** 为什么工具描述和参数 Schema 影响模型选择；工具白名单的意义；工具异常为什么不能直接泄露内部信息；结果格式如何让模型理解。

### S3-03：使用 LangChain 构建 Agent 循环

**教学目标：** 理解多轮决策、工具执行、消息历史和循环终止。

**代码讲解顺序：**
1. AgentIteration。
2. AgentRunResult。
3. run_agent_loop() 参数。
4. 模型绑定工具。
5. 消息列表初始化。
6. for 循环与每轮 AIMessage。
7. 工具调用和 ToolMessage 追加。
8. 无工具请求时正常结束。
9. 最大轮次后的无工具最终归纳。
10. stop_reason 与统计属性。

**重点讲清：** 单轮 Tool Calling 与 Agent Loop 的区别；一轮可以包含多个工具调用；为什么完整消息历史不可丢；为什么需要硬性迭代上限；达到上限后如何安全收尾。

---

## 模块 4：Database Agent

### S4-01：数据库 Schema 与元数据读取

**教学目标：** 理解数据库元数据读取及其工具化方式。

**代码讲解顺序：**
1. SQLite 连接与数据库路径。
2. 表名读取。
3. PRAGMA table_info。
4. 外键元数据读取。
5. Schema 结果结构。
6. 闭包固定后端数据库路径。
7. get_database_schema 工具。
8. Agent 工具集成。

**重点讲清：** Schema 和业务数据的区别；为什么先了解结构再生成 SQL；为什么数据库路径不应成为模型可控参数；元数据如何转成模型上下文。

### S4-02：自然语言转 SQL 与结果处理

**教学目标：** 理解从模型工具请求到只读 SQL 执行和结果回传的过程。

**代码讲解顺序：**
1. SQLQueryInput。
2. SQL 工具定义。
3. Schema 前置条件。
4. SQL 输入校验。
5. SQLite 查询执行。
6. 列名与行数据处理。
7. JSON 安全序列化。
8. Agent 工具注册。
9. CLI 执行链路。

**重点讲清：** SQL 生成与 SQL 执行是两个环节；为什么 Schema 是生成 SQL 的依据；为什么查询结果需要结构化；为什么行数和 SQL 类型需要限制。

### S4-03：只读权限、SQL 限制、超时和人工确认

**教学目标：** 理解模型之外的后端安全边界。

**代码讲解顺序：**
1. _normalize_sql()。
2. _normalize_allowed_tables()。
3. 只读连接 mode=ro。
4. SQLite Authorizer。
5. set_progress_handler 查询超时。
6. fetchmany 与行数上限。
7. confirm_query 回调。
8. build_safe_database_tools()。
9. run_database_agent()。
10. 错误状态返回。

**重点讲清：** 为什么不能只靠 Prompt 防止危险 SQL；白名单与数据库权限；Authorizer 的实际作用；超时如何中断查询；没有人工确认回调时为什么默认拒绝。

---

## 模块 5：RAG

### S5-01：文档解析、切分与 Embedding

**教学目标：** 理解文档如何变成可检索的向量索引。

**代码讲解顺序：**
1. load_documents()。
2. LangChain Document。
3. metadata。
4. RecursiveCharacterTextSplitter。
5. split_documents()。
6. document_id 与 chunk_id。
7. embed_chunks()。
8. Embedding 维度和数值校验。
9. save_embedding_records() 原子写入。
10. build_embeddings() 配置。

**重点讲清：** 为什么文档要切 Chunk；Chunk Size/Overlap 的作用；为什么必须保留 source；Embedding 的输入输出；向量维度一致的意义；为什么索引要持久化。

### S5-02：向量检索、召回与重排序

**教学目标：** 理解向量检索和 Reranker 如何共同确定最终候选。

**代码讲解顺序：**
1. load_index()。
2. IndexedChunk 与 SearchHit。
3. embed_query()。
4. _unit_vector()。
5. 余弦相似度。
6. scored 排序。
7. candidate_k 与 vector_rank。
8. SiliconFlowReranker。
9. index 映射回候选。
10. top_n 与最终 SearchResult。

**重点讲清：** 为什么查询与索引使用同一 Embedding 模型；向量排序与重排序的区别；候选召回和最终结果的区别；Reranker 的 index 为什么从0开始；为什么保留初始 rank。

### S5-03：检索结果注入、来源引用与质量检查

**教学目标：** 理解 RAG 如何将检索证据注入模型并返回可追溯答案。

**代码讲解顺序：**
1. RAGAnswerDraft。
2. SourceCitation。
3. RAGResponse。
4. build_evidence_context()。
5. build_messages()。
6. build_answer_model()。
7. run_rag()。
8. validate_answer_draft()。
9. citation_id 到 SearchHit 的映射。
10. 来源元数据回填。
11. 空检索与证据不足处理。

**重点讲清：** 为什么需要 Context Injection；为什么模型输出需要结构化；为什么模型只返回引用编号而真实来源由后端回填；相关性不等于证据充分性；引用格式校验不能完全证明语义事实正确。

---

## 模块 6：LangGraph

### S6-01：State、Node、Edge

**教学目标：** 理解 LangGraph 的图结构与状态流转。

**代码讲解顺序：**
1. State Schema。
2. Node 函数签名。
3. 节点返回状态更新。
4. StateGraph 初始化。
5. add_node()。
6. add_edge()。
7. START/END。
8. compile() 与 invoke()。

**重点讲清：** 状态为什么是显式对象；节点为什么保持职责单一；边如何描述执行关系；图编译与图执行的区别。

### S6-02：条件路由、循环与终止条件

**教学目标：** 理解条件边、循环执行和退出控制。

**代码讲解顺序：**
1. 路由函数。
2. add_conditional_edges()。
3. 路由映射。
4. 循环边。
5. 状态更新与判断依据。
6. 终止节点。
7. 最大步骤限制。
8. 运行演示：观察循环达到上限、工具失败和正常终止时的执行结果。

**重点讲清：** 条件边与普通边的区别；状态如何决定下一节点；如何防止无限循环；如何让结束条件可测试。

### S6-03：Workflow 与 Agent 的区别及混合架构

**教学目标：** 理解确定性工作流与模型自主决策的组合方式。

**代码讲解顺序：**
1. 固定节点链。
2. LLM 决策节点。
3. 条件路由。
4. 工具执行节点。
5. 结果校验节点。
6. 混合 Graph。
7. 运行演示：观察不同节点的执行轨迹和状态变化。

**重点讲清：** 哪些流程适合确定性代码；哪些步骤适合模型决策；为什么不是所有步骤都需要 Agent；混合架构如何兼顾灵活性与可控性。

---

## 模块 7：Memory 与人工审核

### S7-01：对话状态、短期记忆与长期记忆

**教学目标：** 区分消息历史、执行状态、短期记忆和长期记忆。

**代码讲解顺序：**
1. Message History。
2. Thread/Session 标识。
3. State 中的历史消息。
4. 短期状态存储。
5. 长期记忆数据模型。
6. 记忆检索。
7. 记忆写入与更新。
8. 多用户隔离与基础记忆执行闭环。
9. LLM 自动提取 `extract_memory_candidates()`：结构化候选、证据、写入边界、显式开启自动记忆。
10. `SemanticMemoryStore.search()`：按用户筛选、Embedding 召回、阈值/Top N、精确检索与语义结果合并。
11. `put()`、`forget()`、`purge_expired()`：稳定槽位、重复与冲突、显式更新、删除和 TTL。
12. `run_advanced_memory_turn()`：复用第 18 课图，成功后更新短期历史并按开关自动提取；普通问答、明确纠正、跨会话复用优先演示；CLI 管理命令仅用于调试。第 9–12 项为进阶选学。

**重点讲清：** 对话历史不等于长期记忆；记忆存储与模型上下文的区别；为什么需要检索和更新策略；如何隔离不同用户；为什么模型只能提出候选、同槽位冲突默认保留旧值、语义召回不是事实保证。进阶备课见 [S7-01 进阶](../week-07/S7-01-advanced-memory.md)。

### S7-02：Checkpoint、持久化与恢复

配套代码：`projects/database-agent/app/lesson20.py`；[本节讲义、完整执行链路和参考答案](../week-07/S7-02-checkpoint-persistence-recovery.md)。以 SQLite Checkpoint 的静态断点演示恢复，不引入动态审核；先完整入口和 build_checkpoint_graph，再逐段讲解。

**教学目标：** 理解图执行状态的持久化和恢复。

**代码讲解顺序：**
1. Checkpointer。
2. thread_id 配置。
3. State Snapshot。
4. Checkpoint 保存。
5. 状态读取。
6. 中断后的恢复入口。
7. 持久化后端。
8. 运行演示：暂停流程、读取保存状态并恢复执行。

**重点讲清：** Checkpoint 保存的是什么；为什么恢复需要线程标识；状态恢复与重新执行的区别；如何避免状态错乱。

### S7-03：Human-in-the-Loop、暂停、审核与继续

配套代码：`projects/database-agent/app/lesson21.py`；[本节讲义、运行步骤和参考答案](../week-07/S7-03-human-in-the-loop.md)。真实待办写入，以 `--title` 入口离线演示审核，再介绍自然语言规划、恢复后的重试和幂等。

**教学目标：** 理解人工审核如何嵌入任务型 Agent 工作流；使用真实但低风险的本地待办任务写入 SQLite 作为副作用，先生成简单结构化计划，批准后执行，拒绝则不写入，恢复时验证不重复创建。不提前实现复杂 Planner、任务队列或多 Agent。

**代码讲解顺序：**
1. interrupt()。
2. 中断前的状态。
3. 审核数据结构。
4. Command(resume=...)。
5. 批准分支。
6. 拒绝分支。
7. 恢复执行。
8. 审核记录与测试。

**重点讲清：** 暂停与终止的区别；为什么需要持久化配合中断；人工决定如何进入状态；模型不能自行批准高风险操作。

---

## 模块 8：MCP

### S8-01：MCP 架构、Tool、Resource 与 Prompt

**教学目标：** 理解 MCP 的参与方、能力类型和交互协议。

**代码讲解顺序：**
1. Host。
2. Client。
3. Server。
4. Tool。
5. Resource。
6. Prompt。
7. 能力发现。
8. 请求与响应生命周期。

**重点讲清：** MCP 与普通函数调用的区别；协议统一解决什么问题；不同能力类型的职责；Host/Client/Server 的边界；逐项解析实际输出（ServerCapabilities、listChanged/subscribe、三类 list 与 call/read/get 的返回对象和字段）。

### S8-02：使用 Python MCP SDK 编写 MCP Server

**教学目标：** 理解 MCP Server 如何暴露工具和资源。

**代码讲解顺序：**
1. Server 初始化。
2. Tool 定义与注册。
3. 参数 Schema。
4. Resource 定义。
5. Prompt 定义。
6. 结果内容结构。
7. Server 启动方式。
8. Inspector/客户端调试。
9. 错误处理。

**重点讲清：** 能力发现和执行分离；Server 如何封装已有业务函数；输入校验和权限检查为什么仍由服务端负责。

### S8-03：MCP Client 接入 Agent 与安全边界

**教学目标：** 理解 Client 连接、发现能力和适配 Agent 工具。

**代码讲解顺序：**
1. Client Session。
2. Transport。
3. 连接与初始化。
4. list_tools()。
5. 工具适配。
6. Agent 绑定 MCP Tools。
7. call_tool()。
8. 连接关闭与异常处理。

**重点讲清：** MCP 工具如何进入 Agent；连接生命周期；远程工具与本地工具的差异；认证、授权和工具风险控制。

**第 24 课补充实践：订阅通知与动态能力更新（独立最小闭环）。** 保留上述 Agent 主线及第 23 课已完成的只读 SQL 实现，不增加课程节数；使用独立的真实 MCP Server/Client 演示文件和可重复验证的受控数据变更，不强行整合到 Agent 主流程，也不依赖 LLM。

**讲解顺序及验收：**
1. 回顾第 22 课 ServerCapabilities 的 listChanged 与 subscribe 字段：声明支持不等于已经订阅。根据课程固定的 MCP Python SDK/协商协议版本核对官方订阅与通知 API（现代协议 subscriptions/listen，SDK 对应的实际接口以该固定版本为准）。
2. 建立实际订阅并确认成功，再进行初次 list_tools()/list_resources() 与指定资源读取，将结果作为本地缓存的初始状态，缩小漏事件窗口。
3. Server 通过受控的演示操作实际新增或删除工具，发布列表变化通知；Client 收到事件后重新 list_tools()，打印刷新前后的工具名称及必要的 Schema。
4. Server 实际新增资源（固定 SDK 无公开 remove_resource 方法），发布列表变化通知；Client 收到事件后重新 list_resources()，打印刷新前后的 URI 列表。
5. Server 修改已存在资源的内容且保持 URI 及描述不变，发布资源内容变化通知；Client 收到事件后 read_resource(uri)，打印刷新前后的正文，不将内容变化误当成资源列表变化。
6. 讲解真实订阅与通知返回对象、字段、事件方法和数据来源，说明为何无需每次调用都重新发现；订阅断开、事件遗漏时重新连接并发现当前能力，关闭时清理订阅和连接。
7. 自动测试应证明真实通知确实发生、缓存与服务端最终一致，并区分未订阅、列表变化和内容变化；课堂使用 CLI/print 观察，不逐行讲 test 代码。注明订阅通知是刷新信号，不是权限校验、完整变更数据或缓存一致性的绝对保证。

---

## 模块 9：Multi-Agent

### S9-01：Router、Supervisor、Subagent

**教学目标：** 理解多 Agent 的职责划分和控制关系；复用第 8/9 课指标 Agent 和第 24 课 MCP Database Agent，完成单次单目标委派。

**代码讲解顺序：**
1. lesson25.py 的四个角色、main 入口与真实执行流程。
2. RouteDecision、ROUTER_PROMPT 与 route_task：结构化分类而非授权。
3. run_supervisor：确定性分派与 clarify 分支，对比自治式 LLM Supervisor。
4. run_metric_agent：复用第 9 课循环和第 8 课工具白名单。
5. run_database_agent：独立 MCP 会话、复用第 24 课人工审核和只读权限。
6. 每个专业 Agent 的独立上下文、工具结果与 SupervisorResult 字段。
7. CLI 实际路由、指标、SQL 批准/拒绝、澄清输出；解释失败不自动切换。
8. 比较单 Agent 与多 Agent，明确本课不含共享持久状态、并行和动态反复委派。

**重点讲清：** 路由与监督的区别；Agent 的职责如何划分；为什么要限制子 Agent 能力；何时需要共享状态。

### S9-02：委派、并行、结果合并与失败处理

**教学目标：** 理解多任务执行、并发与结果聚合。

**代码讲解顺序：**
1. Task Schema。
2. 任务拆分。
3. 子任务执行。
4. 并行调度。
5. 结果收集。
6. 结果归一化。
7. 部分失败处理。
8. 聚合与最终总结。

**重点讲清：** 并行与串行的取舍；如何处理部分成功；结果格式为什么要统一；并发限制和超时如何设置。

### S9-03：何时采用多 Agent，以及复杂度控制

**教学目标：** 能够判断单 Agent、多 Agent 和 Workflow 的适用边界。

**代码讲解顺序：**
1. 单 Agent 执行链路。
2. Router 架构。
3. Supervisor 架构。
4. 并行子任务。
5. 状态共享与隔离。
6. 成本、延迟和失败率统计。
7. 架构对比。

**重点讲清：** 多 Agent 不天然更好；拆分带来的通信和协调成本；何时采用确定性 Workflow；如何控制系统复杂度。

---

## 模块 10：评测与可观测性

### S10-01：Tracing、日志、Token、延迟和成本

**教学目标：** 理解 Agent 运行过程如何被记录和观测。

**代码讲解顺序：**
1. Structured Logging。
2. Trace ID。
3. Span。
4. Agent 节点追踪。
5. 模型调用记录。
6. Tool 调用记录。
7. Token 用量。
8. 延迟统计。
9. 成本汇总。

**重点讲清：** 日志与 Trace 的区别；一次任务如何跨多个组件关联；如何定位失败步骤；Token 和成本统计的边界。

### S10-02：评测数据集、成功率与工具调用准确率

**教学目标：** 理解固定评测集和 Agent 任务指标。

**代码讲解顺序：**
1. Evaluation Case Schema。
2. 输入与预期结果。
3. 测试集加载。
4. Agent 执行。
5. 结果校验。
6. 成功率计算。
7. Tool Selection/Calling Accuracy。
8. 评测报告。

**重点讲清：** 为什么需要固定测试集；成功率如何定义；工具调用正确与最终任务正确的区别；如何避免只凭主观体验判断效果。

### S10-03：规则评测、LLM-as-a-Judge 与回归测试

**教学目标：** 理解规则、人工和模型辅助评测的组合方式。

**代码讲解顺序：**
1. 规则评测器。
2. 评测 Schema。
3. 人工标注数据。
4. LLM-as-a-Judge。
5. 评分解析。
6. 评测结果聚合。
7. Regression Test。
8. 版本对比。

**重点讲清：** Judge 本身也可能出错；为什么评分结果要结构化；规则与模型评测的适用边界；回归测试如何发现能力退化。

---

## 模块 11：生产工程与部署

### S11-01：Prompt Injection、最小权限和数据隔离

**教学目标：** 理解 Agent 的输入安全、权限控制和数据隔离。

**代码讲解顺序：**
1. Prompt Injection 的输入路径。
2. 可信指令与不可信数据。
3. Prompt 分层。
4. Tool Allowlist。
5. 后端授权。
6. 用户与租户隔离。
7. 敏感信息处理。
8. 运行演示：观察不可信输入、权限拒绝和隔离结果。

**重点讲清：** Prompt 不能构成安全边界；模型输出必须经过后端验证；最小权限；多用户数据隔离。

### S11-02：超时、重试、幂等性、并发和限流

**教学目标：** 理解高并发和外部依赖下的可靠执行机制。

**代码讲解顺序：**
1. Timeout。
2. Retry Policy。
3. 幂等键。
4. 请求去重。
5. 并发限制。
6. Rate Limiting。
7. 任务状态。
8. 失败恢复。

**重点讲清：** 为什么重试可能重复产生副作用；幂等性解决什么问题；并发与限流的区别；模型调用和业务写操作的重试边界。

### S11-03：Docker、认证授权、监控和配置管理

**教学目标：** 理解服务部署、运行配置和基础运维。

**代码讲解顺序：**
1. Dockerfile。
2. 镜像构建。
3. 依赖和启动命令。
4. 环境变量与 Secret。
5. FastAPI 部署。
6. 认证与授权。
7. Health Check。
8. 日志与指标。
9. 运行演示：启动容器、访问健康接口并观察日志。

**重点讲清：** 容器化解决什么问题；配置和密钥如何管理；认证与授权区别；健康检查和业务可用性区别。

---

## 模块 12：通用 AI Agent 综合项目（B 分支）

本模块的最终项目是 General AI Assistant（通用 AI 工作助手），不再把 AI4S 作为本套大众课程的最终项目。

### S12-01：通用 AI Agent 项目架构设计

**教学目标：** 将前面学习的能力组织成清晰、可扩展的任务型通用 AI 助手。先以 CLI 完成真实用户任务，再复用已有 API 和服务。明确任务计划、执行状态、对话历史、长期记忆和知识库各自职责；设计最小上下文构建逻辑，按节点用途选择并控制历史、记忆、检索证据与工具结果。

**代码讲解顺序：**
1. 项目目录与模块边界。
2. 用户、会话和任务数据模型。
3. 模型服务层。
4. Prompt/Structured Output。
5. Tool Registry。
6. RAG 服务。
7. Memory 服务。
8. Agent 服务。
9. API 层与配置。

**重点讲清：** 模块职责；服务层边界；数据契约；为什么不能把所有逻辑堆进一个 Agent 函数。

### S12-02：整合 LangGraph、工具、RAG、Memory 与人工审核

**教学目标：** 完成通用 Agent 的完整任务执行链路，复用前面已学的工具（含第 10–12 课受限只读 SQL）、RAG 和任务型工作流。最小任务计划 → 校验 → 审核 → 工具执行 → 结果；可用确定性流程的部分不强制交给 LLM。

**代码讲解顺序：**
1. Graph State。
2. 输入与任务理解节点。
3. Agent 决策节点。
4. Tool Node。
5. RAG Node。
6. Memory Node。
7. Conditional Edge。
8. Human Approval。
9. Checkpoint 与恢复。
10. 最终结果节点。

**重点讲清：** 多模块如何共享状态；哪些步骤由代码控制、哪些由模型决策；如何在关键操作前暂停；如何恢复和记录执行结果。

### S12-03：部署、测试、项目文档与架构复盘

**教学目标：** 完成通用 Agent 项目的工程化交付。最后提供简单 React + FastAPI 界面：会话、文本流式回答、任务进度、审批、结果与引用；文档上传/删除可复用最小文档管理，不做复杂前端教学。此前各节仍使用 CLI。

**代码讲解顺序：**
1. 配置和环境检查。
2. 单元测试与集成测试。
3. Agent 评测集。
4. Docker 构建与启动。
5. API 验证。
6. 日志、Trace 和成本观察。
7. README 与架构文档。
8. 演示与完整链路复盘。

**重点讲清：** 什么叫可交付；如何验证功能和质量；如何说明架构取舍；如何维护与迭代。

---

## A 分支：AI4S Workflow Agent（后续专业实践）

A 分支继续保留，作为通用 Agent 技术学习之后的专业实践，不纳入本套 36 节大众课程的必修范围。

后续方向：

1. 科研任务、执行实例和 Pipeline 数据模型。
2. 文献检索与科研 RAG。
3. 生物信息学工具和分析环境接入。
4. Nextflow 工作流集成。
5. LangGraph 科研流程编排。
6. 多 Agent 科研协作。
7. Human-in-the-Loop 科研审核。
8. 结果文件、日志和可追溯报告。
9. 科研可视化与结果解释。
10. 可复用 Pipeline 沉淀。

## 每节录制大纲的固定要求

每节录制大纲都要包含：真实代码文件、整体执行流程图、逐段讲解路线、关键设计原因、必要的反例及口语化参考答案、常见误解（只补充尚未讲到的内容）、实际运行演示，以及位于文档末尾的学生版知识地图。运行时通过命令行输出和必要的临时 print 观察过程，不安排讲解 test 文件或测试框架。

## 录制大纲维护规则

- 每节课程对应一份独立录制大纲，放在 lessons 目录。
- 先维护全课程总纲，再按录制顺序逐节完善。
- 录制大纲中的代码路径必须对应仓库真实文件。
- 代码变更后，同步检查教学大纲。
- 未实现或未测试的内容必须标注为计划或待验证。
- 当前第一版只详细展开第 1 节，其余课程先保留本总纲的粒度，后续按录制顺序逐节细化。
