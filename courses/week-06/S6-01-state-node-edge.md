# S6-01：State、Node、Edge

## 1. 学习目标

本节开始第六模块 LangGraph。目标不是再实现一次 RAG，而是学习如何把已经存在的业务逻辑组织成一个有状态、可追踪的工作流。

完成本节后，应能解释：

- State（状态）：节点之间共享的数据。
- Node（节点）：读取当前状态、执行一段逻辑、返回状态更新的函数。
- Edge（边）：定义节点之间的执行连接。
- START / END：图的入口和结束标记。
- compile（编译）：把图定义构建成可执行对象。
- invoke（调用）：真正运行图。

## 2. 核心术语

| 英文 | 中文 | 本节中的作用 |
|---|---|---|
| State | 状态 | 保存 query、RAGResponse、最终 answer 等数据 |
| Node | 节点 | 校验请求、执行 RAG、整理结果 |
| Edge | 边 | 固定连接三个节点 |
| StateGraph | 状态图 | 用来声明状态工作流 |
| START | 起点 | 图的入口 |
| END | 终点 | 图的结束 |
| compile | 编译 | 将图定义变成可执行图 |
| invoke | 调用 | 启动图并取得最终状态 |

## 3. 为什么需要 LangGraph

第 15 节的 RAG 已经可以完成：

1. 接收问题；
2. 检索知识库；
3. 将检索证据交给模型；
4. 生成结构化回答；
5. 校验引用；
6. 根据后端检索结果回填可信来源。

但随着业务增加，流程可能不再是一个函数从头执行到尾。例如后续可能需要：

- 根据校验结果决定走哪条路径；
- 失败后回到前一个节点；
- 暂停流程，等待人工审核；
- 保存状态，稍后恢复；
- 记录每一步处理后的数据。

如果继续把所有逻辑写在一个很长的函数里，流程关系和状态变化会越来越难理解。LangGraph 将流程拆成 Node，用 State 传递数据，再用 Edge 描述执行关系。

## 4. 本节完整执行图

```text
              初始 State
                  |
                  v
          validate_request
                  |
                  v
             execute_rag
                  |
                  v
            collect_result
                  |
                  v
                 END
```

这是一个线性图。本节只学习固定边，不提前加入条件路由和循环；条件边、循环与终止条件放到 S6-02。

## 5. 代码文件

新增：`app/lesson16.py`

关键代码结构：

- `RAGGraphState`：声明图中共享的数据结构。
- `validate_request`：校验初始输入，并返回规范化后的状态更新。
- `execute_rag`：复用第 15 节 `run_rag()`，把结果写入状态。
- `collect_result`：从 RAGResponse 中整理摘要。
- `build_rag_graph`：注册节点、连接边并编译。
- `run_rag_graph`：准备初始状态，通过 `invoke()` 启动图。

## 6. 安装依赖与运行

LangGraph 1.3.3 要求 Python >= 3.11，并依赖 LangChain Core 1.x；本项目当前使用 Python 3.12 和 LangChain Core 1.7.1，版本范围兼容。

在项目目录执行：

```powershell
python -m pip install "langgraph==1.3.3"
```

如果使用虚拟环境，请先激活项目的 `.venv`。

运行：

```powershell
python -m app.lesson16 "客单价的分母是客户数吗？"
```

只使用向量召回，不调用重排序模型：

```powershell
python -m app.lesson16 "客单价的分母是客户数吗？" --vector-only
```

本节仍然复用第 13 至 15 节的 Embedding、索引和聊天模型配置。首次运行前，确保已经生成第 13 节的向量索引，并正确配置本地 `.env`。

## 7. 关键理解

### 7.1 State 不是某个节点的局部变量

State 是整个图共享的数据结构。节点接收当前 State，并返回需要更新的字段。

例如 `validate_request` 返回：

```python
return {
    "query": query.strip(),
    "candidate_k": candidate_k,
    "top_n": top_n,
    "rerank": rerank,
    "status": "validated",
}
```

它没有重新返回整个 State，只返回本节点负责更新的字段。LangGraph 会把更新合并到图的状态中，供后续节点读取。

### 7.2 Node 本质上就是函数

本节的三个 Node 都是普通 Python 函数。它们没有神秘的模型能力：

- 输入：当前 State；
- 处理：完成自己的职责；
- 输出：一个字典，表示要更新的 State 字段。

Node 不一定要调用 LLM。校验、数据整理、数据库操作、调用已有服务，都可以是 Node。

### 7.3 Edge 只负责连接执行顺序

```python
builder.add_edge(START, "validate_request")
builder.add_edge("validate_request", "execute_rag")
builder.add_edge("execute_rag", "collect_result")
builder.add_edge("collect_result", END)
```

这四条边定义了固定执行顺序。Edge 本身不负责执行 RAG，也不负责修改业务数据；它只告诉图执行完一个节点后，下一步去哪里。

### 7.4 compile 和 invoke 的区别

```python
RAG_GRAPH = build_rag_graph()
final_state = RAG_GRAPH.invoke(initial_state)
```

- `build_rag_graph()` / `compile()`：声明并构建可执行图，不会因此执行节点，也不会发起模型请求。
- `invoke()`：启动图，按边的定义运行节点；本例运行到 `execute_rag` 时才会进入第 15 节 RAG，后续可能发生 Embedding 和聊天模型请求。

这与前面学过的模型调用概念一致：配置或绑定本身不等于发起模型请求，真正执行到调用位置才会请求模型。

## 8. 不这样设计会怎么样

如果把校验、RAG 调用和结果整理全部写在一个大函数中，短期代码可能更少，但当流程增加人工审核、条件分支、失败回退和状态持久化时，执行路径会越来越难维护。

拆成 Node 并不意味着每个小函数都必须变成节点。只有当一段逻辑需要成为工作流中的独立步骤、需要明确读写状态或参与流程控制时，才值得抽成 Node。

## 9. 用 print 观察运行顺序

运行命令时，代码会输出：

```text
[validate_request] 请求已校验，向 State 写入规范化参数。
[execute_rag] 开始执行第 15 课的 run_rag()。
[execute_rag] RAG 流程完成，将 RAGResponse 写入 State。
[collect_result] 正在整理最终结果。
```

随后打印最终 State 摘要和 RAGResponse。可以通过这些输出确认节点的实际执行顺序，以及 RAG 逻辑在哪个节点发生。

## 10. Summary

本节最重要的不是记住 API，而是理解三个角色：

- State：节点之间传递什么数据；
- Node：每一步具体做什么；
- Edge：每一步之后去哪里。

LangGraph 把业务流程显式表示成图。第 15 节的 RAG 仍然负责检索和生成；第 16 节的 LangGraph 负责组织这些步骤。

## 11. 面试题

**Q1：LangGraph 中 State、Node、Edge 分别是什么？**

参考：State 是节点共享的状态数据；Node 是执行具体逻辑并返回状态更新的函数；Edge 描述节点之间的执行连接。

**Q2：Node 必须调用大模型吗？**

参考：不需要。普通 Python 函数、校验逻辑、数据库访问、调用已有业务服务都可以作为 Node。

**Q3：compile() 和 invoke() 有什么区别？**

参考：compile() 将图定义构建为可执行图；invoke() 才启动图并执行节点。

**Q4：为什么不把第 15 节的 RAG 逻辑全部搬进 LangGraph？**

参考：职责分离和复用。RAG 服务继续负责检索、模型回答和引用校验；LangGraph 负责组织流程。这样 CLI、API 或其他工作流仍可复用 RAG 能力。
