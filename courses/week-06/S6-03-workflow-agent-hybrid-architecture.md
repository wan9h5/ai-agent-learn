# S6-03：Workflow 与 Agent 的区别及混合架构

## 1. 学习目标与前置知识

- 区分开发者定义的流程控制和模型决定的行动。
- 用结构化输出限制模型可选择的行动与参数。
- 复用第 8 课工具、第 17 课 RAG，在同一个 LangGraph 中组织校验、路由、执行和结果整理。
- 理解单次 LLM Router 与第 9 课多轮 Agent Loop 的区别。

前置：S2-02 Pydantic/结构化输出、S3-02 工具定义、S3-03 Agent Loop、S6-01/02 State/Node/Edge、条件路由和循环。

## 2. 核心术语

| 英文 | 中文 | 本节作用 |
|---|---|---|
| Workflow | 工作流 | 后端预先定义可执行的节点、连接与必经步骤 |
| Agent | 智能体 | 模型根据任务动态决定行动，通常还可根据结果继续选择行动 |
| Router | 路由器 | 模型从限定选项中选择一个顶层路径 |
| Hybrid Architecture | 混合架构 | 自主决策嵌入受约束的确定性流程 |
| Output Contract | 输出契约 | Pydantic 限定 action 与 metric 的结构和业务约束 |

## 3. 为什么第 17 课属于 Workflow

第 17 课的 RAG 内部调用模型回答，但 route_after_rag 的扩展或结束规则是程序写好的。模型间接影响 evidence 状态，后端决定如何使用该状态。不能因为用了 LLM 或循环就把所有 Workflow 叫作 Agent。

本节在固定流程中引入一次明确的模型行动选择。它属于混合路由模式，不是能够自行创建工具、规划任意多轮步骤的完整 Agent Loop。

## 4. 整体执行链路

```mermaid
flowchart TD
    A[START] --> B[initialize_request]
    B --> C[decide_action: LLM + Pydantic]
    C --> D{route_action}
    D -->|metric_lookup| E[execute_metric_lookup]
    D -->|rag| F[execute_knowledge_rag]
    D -->|clarify| G[request_clarification]
    E --> H[validate_result]
    F --> H
    G --> H
    H --> I[END]
```

路由函数不是业务节点。模型提出选择；Python 校验；图只从映射表中的节点选择后继。三个分支必须经过 validate_result。

## 5. 文件与运行

- app/lesson18.py：混合图、结构化路由、结果校验、CLI。
- tests/test_lesson18.py：正常三分支、未知指标、证据不足、非法输入/决策、错误工具结果、异常传播。
- 无新增依赖或环境变量。复用原有聊天模型与 Embedding 配置；首次运行 RAG 前需要第 13 课索引。

在 projects/database-agent 目录执行：

```powershell
python -m pip install -r requirements.in
python -m app.lesson18 "订单数的计算口径是什么？"
python -m app.lesson18 "根据资料解释有效订单和退款订单的关系" --max-attempts 2 --vector-only
python -m app.lesson18 "帮我处理一下"
python -m pytest -q tests/test_lesson18.py
```

所有 CLI 问答都先调用聊天模型进行路由。只有选择 rag 才需要索引、Embedding 及 RAG 模型调用；metric_lookup 使用本地目录，不实际查询数据库。示例分支是设计预期，不保证任何模型每次都选对路径。vector-only 只关闭重排，不关闭 Embedding/聊天模型。离线测试不需要 API Key。

## 6. 按执行顺序阅读代码

### 6.1 run_hybrid 与 initialize_request

run_hybrid 传入初始 State 并调用编译好的 HYBRID_GRAPH.invoke。复用第 17 课 initialize_request 校验 query、candidate_k、top_n、rerank、max_attempts，并初始化 attempts=0。校验不过，模型不应被调用。

### 6.2 RouteDecision 与 decide_action

RouteDecision 限定 action 为 metric_lookup、rag、clarify，metric 字符串仅在指标查询路径非空。ConfigDict(extra="forbid", strict=True) 拒绝额外字段和不符合约定的类型，model_validator 约束跨字段关系。

build_route_model 使用第 6 课 build_chat_model 与 with_structured_output；绑定 schema 不发起请求。decide_action 调用 invoke_with_retry，实际发出模型请求，再用 model_validate 本地校验决策并返回 State 更新。服务或解析错误不得继续执行工具。

结构合法不代表语义正确，模型仍可能误选某个合法路径。

### 6.3 route_action 与条件边

route_action 只返回 state["decision"].action，不调用模型，也不直接执行业务。add_conditional_edges 把三个标签映射到三个预先注册的节点。模型无法通过返回任意 Python 函数名来添加权限或运行新工具。

### 6.4 三个可选路径

- execute_metric_lookup：调用第 8 课 lookup_metric_definition.invoke，工具负责查本地指标目录及其参数校验，返回 JSON 字符串。
- execute_knowledge_rag：调用第 17 课 run_adaptive_rag，后者有自己的 State、循环业务上限和图步数兜底。保留 response、attempts 及实际检索参数，证据不足也正常返回。
- request_clarification：后端返回固定提示，不让模型生成未经证实的业务回答。它结束本次图，不是暂停等待人工输入；持久化和 interrupt 安排在下一周。

### 6.5 validate_result

三个分支均通过该节点。指标工具 JSON 校验必要字段，再确定性地整理回答；未知指标标记 not_found。RAG 复用已通过第 15 课引用检查的 RAGResponse，保留引用和 insufficient_evidence；澄清路径标记 needs_clarification。

本节结果校验检查结构，而不是验证所有业务事实。RAG 的引用规则也不保证回答一定正确。异常向 CLI 传播，不伪造成功或任意切换工具。

## 7. 方案比较与常见误区

| 维度 | 固定 Workflow | 模型驱动 Agent | 本节混合路由 |
|---|---|---|---|
| 行动选择 | 后端规则 | 模型根据任务及反馈选择 | 模型仅从有限路径选择一次 |
| 安全约束 | 代码 | 仍需代码 | 入口、可选动作与结果由后端控制 |
| 灵活性 | 较低 | 较高 | 有限且便于追踪 |
| 成本 | 不需要模型决策时更低 | 多轮模型调用可能更高 | 一次额外决策，RAG 内部仍可能多轮 |

- 如果输入已经明确提供 action，通常直接按参数路由，不必额外调用 LLM。
- 如果用户输入自由自然语言且难通过固定关键词表达，模型路由比较合适。
- 不要用 Prompt 代替权限控制；当前图根本不注册 SQL 执行或写操作。
- 不要把单次路由误认为第 9 课的多轮 Agent Loop。要多轮选择，需要把工具反馈传回模型并设置终止条件。
- 不是所有问题都应走 RAG。查单一已知指标的定义可以直接调用本地工具。

官方参考：[LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)、[Thinking in LangGraph](https://docs.langchain.com/oss/python/langgraph/thinking-in-langgraph)。

## 8. 运行观察与排查

观察终端 [decide_action] action=...、实际执行节点、[validate_result]，以及最终 status。
- completed：得到指标目录或 RAG 回答。
- not_found：目录不支持该指标。
- insufficient_evidence：RAG 达到终止条件仍缺少证据。
- needs_clarification：用户需补充问题或请求超出能力范围。
- 失败退出：非法输入、结构化输出、工具 JSON、模型或检索服务错误。

本节使用 LangGraph 1.3.3 进行离线测试，不调用真实外部模型；实际模型路由质量需要通过真实问题评测。

## 9. Summary

Workflow 描述必经流程，模型在受控位置选择行动；图的结构和可执行能力始终由程序定义。模型决策、路由、执行、校验应分离。不是每一步都需要 AI。

## 10. 面试题与参考答案

1. Workflow 与 Agent 的主要区别是什么？重点是行动决策权：Workflow 的控制逻辑预定义，Agent 的模型可动态选择行动，二者都能使用模型和工具。
2. 为什么 decide_action 和 route_action 拆开？前者发请求并更新 State，后者只读已校验标签，便于追踪和保证路由无额外副作用。
3. 结构化输出能否保证正确决策？不能；它限制格式和集合，无法证明模型理解用户意图正确，需要评测与必要的人工审核。
4. 为什么不让模型控制 validate_result？输出必须符合后端契约，校验应是必经路径而不是模型自选行为。
5. 单次路由和 Agent Loop 有什么区别？单次路由只选择一个顶层分支；Agent Loop 可以读取工具结果继续决定后续动作，必须设定迭代与终止限制。

## 11. 动手练习与验收

- 比较三个 CLI 示例的实际节点日志，解释每条路径有没有 Embedding 请求。
- 用自己的话解释为什么第 17 课有 LLM 和循环但仍是固定控制策略。
- 能指出新增第四条工具路径需要修改哪些 schema、Prompt、节点和映射；不能只让模型多输出一个字符串。
- 能解释非法结构与合法但错误路由分别怎样防范。

第 6 模块完成。下一课 S7-01：对话状态、短期记忆与长期记忆。
