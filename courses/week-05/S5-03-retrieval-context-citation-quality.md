# S5-03 检索结果注入、来源引用与质量检查

第 5 周 · 第 15 节 · Database Agent

## 1. 学习目标

复用第 14 节 run_search()，将检索结果作为证据注入 LLM，生成结构化回答，并由后端校验引用编号、回填来源。学习 Context Injection、Grounded Generation、Source Citation、Evidence Sufficiency、Hallucination Control 和 Citation Validation。

## 2. 执行链路

1. run_rag() 调用第 14 节 run_search()。
2. build_evidence_context() 为最终 results 分配本次请求的临时编号，并保存编号到 SearchHit 的映射。
3. build_messages() 将问题和证据放入 SystemMessage / HumanMessage。
4. build_answer_model() 使用 Pydantic Schema 约束模型回答。
5. invoke_with_retry() 复用第 6 节重试机制。
6. validate_answer_draft() 校验回答、证据状态和引用标记。
7. 后端从映射中回填 source、document_id、chunk_id 和原文。

```mermaid
flowchart TD
Q[用户问题] --> S[第14课 run_search]
S --> R[SearchResult]
R --> C[构建编号证据 Context]
C --> P[构建模型消息]
P --> M[结构化 LLM 输出]
M --> V[后端校验引用]
V -->|通过| F[回填可信来源]
F --> O[RAGResponse]
V -->|失败| E[RAGQualityError]
R -->|results 为空| N[直接返回证据不足]
```

## 3. 结构化回答

RAGAnswerDraft 包含 answer、citation_ids、insufficient_evidence、evidence_note。

- 证据充分：insufficient_evidence=false，必须至少有一个有效引用，正文中的 [n] 必须与 citation_ids 一致。
- 证据不足：insufficient_evidence=true，引用列表和正文引用标记必须为空，并说明缺少什么证据。
- 没有检索结果：直接返回证据不足，不调用回答模型。

引用编号只在当前请求中有效。后端维护 citation_id 到 SearchHit 的映射，模型不能自行决定来源路径、文档 ID 或 Chunk ID。Rerank 分数是相关性信号，不是答案正确率。

引用校验能检查来源是否存在、编号是否越界、正文标记是否一致，但不能完全证明引用内容在语义上支持每个结论。真实质量仍需固定评测集和人工标注。

## 4. 文件与配置

- app/lesson15.py：Context 构建、结构化生成、引用校验、来源回填和 CLI。
- app/lesson15_api.py：POST /rag/ask。
- tests/test_lesson15.py：Fake Search / Fake Model 离线测试。

复用现有依赖。沿用第 13、14 节的 SILICONFLOW_API_KEY、EMBEDDING_BASE_URL、EMBEDDING_MODEL、RERANK_BASE_URL、RERANK_MODEL、RERANK_TIMEOUT_SECONDS，以及聊天模型的 LLM_API_KEY、LLM_MODEL、LLM_BASE_URL。

## 5. 运行

在 projects/database-agent 目录执行：

```powershell
.\.venv\Scripts\python.exe -m app.lesson13 ingest
.\.venv\Scripts\python.exe -m app.lesson15 "客单价的分母是客户数吗？"
.\.venv\Scripts\python.exe -m app.lesson15 "客单价的分母是客户数吗？" --vector-only
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson15.py
```

启动 API：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.lesson15_api:app --host 127.0.0.1 --port 8000
```

请求 POST /rag/ask，JSON 字段为 query、candidate_k、top_n、rerank。响应包含 answer、insufficient_evidence、evidence_note、citations、候选数、结果数及模型信息。

## 6. 测试覆盖

- 引用编号和来源映射。
- 问题与证据是否进入模型消息。
- 正常回答和后端来源回填。
- 空检索结果不调用回答模型。
- 有相关文本但证据不足时允许拒答。
- 不存在的引用、重复引用、正文标记不一致、证据不足却带引用等异常。
- HTTP 请求校验和质量错误状态码。

### 检索退化与知识库更新

第 13 课的 `list` / `ingest` 支持最小文档目录管理，新增、更新、删除文档后重建索引。第 14 课重排暂时不可用时回退到原有向量召回，并通过 `rerank_warning` 表明降级；本课 RAGResponse 透传该警告，引用和证据校验照常进行，不能将降级视为提高答案正确率。

## 7. 总结

第 13 课完成文档入库，第 14 课完成召回和重排，第 15 课完成证据注入、基于证据生成、引用校验和来源回填。完整链路为：文档入库 → 向量检索 → 重排序 → 上下文注入 → 基于证据生成 → 引用校验 → 返回答案。

## 8. 面试题

1. 为什么 RAG 需要 Context Injection？检索只返回文本，模型还需要问题、证据和回答规则。
2. 为什么不能把 Rerank 分数当成答案正确率？它衡量相关性，不直接衡量证据是否充分或事实是否正确。
3. 为什么来源由后端回填？避免模型编造路径和 Chunk ID。
4. 没有检索结果为什么不让 LLM 自由回答？避免模型依赖参数记忆冒充知识库证据。
5. 引用编号校验能否保证答案正确？不能，它只验证引用存在和格式一致，语义支持度仍需评测。

## 9. 练习与验收

分别测试客单价分母、订单金额单位换算、退款订单识别。前两题应引用实际证据；退款问题应在知识库缺少规则时明确说明证据不足。能解释 run_rag 调用链、citation_id 映射和质量校验边界，并通过离线测试，即完成验收。