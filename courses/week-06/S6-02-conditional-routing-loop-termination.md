# S6-02：条件路由、循环与终止条件

## 1. 学习目标与前置知识

上一节用 LangGraph 把第 15 课的 RAG 封装成线性工作流。本节继续复用 RAG 和第 16 课的状态、校验及结果整理逻辑，增加条件路由和有界循环。

- 理解普通边与条件边的区别。
- 根据最新 State 决定下一步执行哪个节点。
- 用回边形成循环，并通过更新状态推进下一轮。
- 区分业务终止条件和框架级安全限制，以及证据不足和调用异常。

前置：第 15 课的 `RAGResponse.insufficient_evidence`、第 16 课的 State、Node、Edge。

## 2. 核心术语

| English | 中文 | 本节作用 |
|---|---|---|
| Conditional Edge | 条件边 | 将路由函数的结果映射为后续节点 |
| Routing Function | 路由函数 | 读取 State，选择 finish 或 expand |
| Loop | 循环 | 从 expand_retrieval 返回 execute_rag_attempt |
| Termination Condition | 终止条件 | 证据充分或达到业务尝试上限 |
| Recursion Limit | 图执行步数限制 | 防止图因程序设计错误无限执行 |

## 3. 整体执行链路

```mermaid
flowchart TD
    A[START] --> B[initialize_request]
    B --> C[execute_rag_attempt]
    C --> D{route_after_rag}
    D -->|finish：证据充分或达到上限| E[finalize_result]
    D -->|expand：证据不足且仍能尝试| F[expand_retrieval]
    F --> C
    E --> G[END]
```

图中的判断菱形代表路由函数，不是通过 add_node 注册的业务节点。RAG 自身仍由第 15 课 run_rag 完成。

## 4. 文件与运行方式

- `app/lesson17.py`：新增可执行图及 CLI。
- `tests/test_lesson17.py`：通过真实图执行，替换外部 RAG 服务，不需 API Key。
- 复用 `app/lesson16.py` 的 RAGGraphState、validate_request、collect_result。
- 无新增依赖或环境变量；继续使用 requirements.in 中的 LangGraph 1.3.3 与第 13–15 课的 .env/向量索引。

在 Database Agent 项目目录运行：

```powershell
python -m app.lesson17 "客单价的分母是客户数吗？"
python -m app.lesson17 "如何识别退款订单？" --candidate-k 2 --top-n 1 --max-attempts 3 --vector-only
python -m app.lesson17 "如何识别退款订单？" --max-attempts 1
python -m pytest -q tests/test_lesson17.py
```

如未安装第 16 课依赖，先执行 `python -m pip install -r requirements.in`。如没有索引，先按第 13 课运行 ingest。真实运行的答案和分支取决于知识库及模型判断；不能保证示例问题必定触发循环。vector-only 关闭重排序，但仍会调用 Embedding 和必要的回答模型。

## 5. 按执行顺序阅读代码

### 5.1 run_adaptive_rag：启动图

该函数准备初始 State 并 invoke。不会自己写 while 循环；图定义承担控制流。config 中的 recursion_limit=20 是框架安全兜底，它限制 super-step，不等于 RAG 调用次数。

### 5.2 AdaptiveRAGState 与 initialize_request

```python
class AdaptiveRAGState(RAGGraphState, total=False):
    attempts: int
    max_attempts: int
```

继承第 16 课的状态 schema，增加已完成次数、允许的最大次数。initialize_request 调用 validate_request，返回规范化字段，并将 attempts 初始化为 0；max_attempts 默认 3，允许 1–5，包括第一次执行。每次 invoke 都建立新的运行状态，不因为复用 ADAPTIVE_RAG_GRAPH 而保留上一次的计数。

### 5.3 execute_rag_attempt：执行并写回 State

该函数调用第 15 课的 run_rag，传入当前 query、candidate_k、top_n 和 rerank。成功返回后写入最新 response、attempts+1 和 status。response 是第 15 课真实返回的 RAGResponse 实例。其余 State 字段不需要重复返回。

### 5.4 route_after_rag：根据业务结果选分支

```python
def route_after_rag(state: AdaptiveRAGState) -> Literal["finish", "expand"]:
    if not state["response"].insufficient_evidence:
        return "finish"
    if state["attempts"] >= state["max_attempts"]:
        return "finish"
    return "expand"
```

上面为省略 print 的核心逻辑，完整函数以 lesson17.py 为准。LangGraph 先执行 execute_rag_attempt 并合并状态，再调用路由函数。返回值是路由标签，不是状态更新字典，也不直接调用节点。

```python
builder.add_conditional_edges(
    "execute_rag_attempt",
    route_after_rag,
    {
        "finish": "finalize_result",
        "expand": "expand_retrieval",
    },
)
```

第二个参数是函数对象，并非提前执行 route_after_rag()。第三个参数是映射表。不要同时为 execute_rag_attempt 添加固定的 finalize_result 边，否则固定路径可能与条件路径一起被调度。

### 5.5 expand_retrieval：为什么重新执行 RAG

该节点将 candidate_k 和 top_n 都乘以 2，并返回状态更新。固定边 expand_retrieval → execute_rag_attempt 形成循环。

假设初始 candidate_k=2、top_n=1、max_attempts=3，且持续证据不足：

| 轮次 | candidate_k | top_n | 路由结果 |
|---|---:|---:|---|
| 1 | 2 | 1 | expand |
| 2 | 4 | 2 | expand |
| 3 | 8 | 4 | finish |

实际命中数量还受索引大小约束。扩大范围是教学用可解释策略，不保证找到新证据，也可能引入噪声；本节不做 query 改写、历史证据去重、预算或停滞检测。生产中应设置检索大小、上下文及成本上限，不应直接无限扩大。

### 5.6 finalize_result：正常结束与证据不足

复用 collect_result 得到 answer、citation_count 和 insufficient_evidence。如果最后一次仍不足，status 改为 insufficient_evidence；保留真实的最后一轮回答，不强行生成确定答案。若 RAG 调用抛出 RAGQualityError 或服务异常，则向 CLI 传播，而不是当成证据不足重新扩大检索。第 6 课的调用重试机制仍属于 RAG 内部的另一个层次。

## 6. 设计原因与方案比较

- 普通边固定后续节点；条件边根据运行时状态选择路径，二者均由开发者定义图结构。
- if/while 同样可以实现当前逻辑。LangGraph 的价值在于分离节点、状态和执行连接，便于未来扩展持久化、暂停、人工审核和跟踪。
- 本节路由确定性地读取模型生成并校验后的 insufficient_evidence 字段，但该字段不是事实正确性的独立证明。
- 业务终止条件应正常走到 finalize_result；recursion_limit 超限将抛 GraphRecursionError，不能代替业务终止。
- 多尝试一次 RAG 可能产生新的 Embedding、重排及 LLM 请求，轮数不等于 API 请求数；不要为了追求成功无限循环。

官方参考：[LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)（Conditional edges、Recursion limit）。

## 7. 运行观察与排查

终端可看到 initialize_request（复用校验）、execute_rag_attempt、route_after_rag 的打印。每次 expand 后下一轮打印的 candidate_k/top_n 应增大。若首次证据充分，attempts=1、status=completed；若始终不足，attempts=max_attempts、status=insufficient_evidence。

- max_attempts 非法或空 query：在发起 RAG 前拒绝。
- 索引不存在：检查第 13 课是否已 ingest。
- 模型配置或接口错误：按第 6/13/14/15 课排查，不将异常视为证据不足。
- GraphRecursionError：检查路由能否到达终点、是否更新计数、是否混用了固定边和条件边。

离线测试覆盖正常首次结束、扩展后成功、上限终止、非法输入、质量异常不循环、跨调用状态重置。真实请求未在教材编写时执行。

## 8. Summary

State 决定路由的输入，Node 执行业务和更新状态，Conditional Edge 决定下一步。循环不是在节点内部 while，而是由图中的回边实现；业务必须有正常终止条件和框架安全兜底。

## 9. 面试题与参考答案

1. add_edge 和 add_conditional_edges 的区别？前者声明固定后继，后者在源节点完成后调用路由函数，利用最新状态选后继。
2. 为什么路由函数不返回状态更新？本节让节点负责更新状态、路由函数负责返回标签，再由映射表定位下一节点，职责更清楚。
3. 怎样防止循环失控？用 State 中的 attempts/max_attempts 实现业务限制，用 recursion_limit 防止图结构错误导致无界 super-step。
4. 证据不足和异常有什么区别？前者是业务正常结果，可改变检索策略；后者可能是配置、网络或引用校验异常，按异常机制处理，不能盲目循环。
5. 为什么不一直扩大范围？资料可能根本没有答案，增加范围也可能带来噪声、成本和上下文压力。达到限制后应该明确告诉用户证据不足。

## 10. 项目练习与验收

- 阅读完整 build_adaptive_rag_graph，手画两条路径，解释什么时候回边会执行。
- 使用 max_attempts=1 和 3 比较日志；解释首次成功时为什么不会多请求。
- 能说明第 6 课模型调用重试与本节 RAG 业务循环的区别。

下一课：S6-03 Workflow 与 Agent 的区别及混合架构。
