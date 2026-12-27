# S7-01 进阶：长期记忆自动提取、语义检索与治理

这是第 19 课的选学扩展（19.6–19.9），不新增独立课号，不改变第 20 课 Checkpoint。基础版先讲清短期/长期记忆；本节优先演示开启自动记忆后的普通问答，CLI 记忆命令只作为调试入口。

## 1. 学习目标与前置知识

- 复用第 3、5、6 课结构化输出、Pydantic 校验和有限重试，区分 LLM 候选与后端实际写入。
- 复用第 13、14 课 Embedding 与余弦相似度，使长期记忆能够按语义检索，而不是只能按用户 ID 查固定字段。
- 理解稳定槽位、重复、冲突、显式更新、删除、TTL 过期及用户数据隔离。
- 理解新增记忆层如何复用第 18 课混合图和第 19 课短期历史。

## 2. 核心术语

| 英文 | 中文 | 本节作用 |
|---|---|---|
| Memory Extraction | 记忆提取 | 从用户原文提出长期记忆候选 |
| Memory Slot / Key | 记忆槽位 / 标识 | 用稳定 key 代表某一主题，区分同主题旧值和新值 |
| Semantic Retrieval | 语义检索 | 查询向量与已有记忆向量计算相似度 |
| Deduplication | 去重 | 同槽位规范化后内容相同则跳过写入和 Embedding |
| Conflict Resolution | 冲突处理 | 同槽位内容不同，默认保留旧值，显式允许后更新 |
| TTL (Time to Live) | 有效期 | 过期后不进入检索或精确读取，可主动清理 |

## 3. 整体架构及执行链路

```mermaid
flowchart TD
    U[当前用户问题] --> H[SessionHistory：当前会话历史]
    U --> R[SemanticMemoryStore：同用户有效记忆]
    R --> EX[精确读取 preference.metric]
    R --> V[Embedding + 余弦评分 + 阈值 + Top N]
    H --> Q[resolve_memory_query]
    EX --> Q
    V --> Q
    Q --> G[第18课 run_hybrid]
    G --> A[校验回答并追加原始问答]
    A --> O{用户是否启用自动记忆}
    O -->|否| Z[返回回答]
    O -->|是| L[LLM 提取当前原文]
    L --> C[Schema + 原文证据 + 槽位校验]
    C --> S[后端判定创建、重复或冲突]
    S -->|创建或明确允许更新| E[Embedding + SQLite 写入]
    S -->|重复或冲突| Z
    E --> Z
```

长期记忆与业务 RAG 分库：一个保存用户自述与偏好，另一个保存业务知识文档。短期历史不等于长期记忆，完整业务任务 State 也不直接写入长期记忆。精确读取用于已知固定槽位，语义召回用于未知主题；合并按 key 去重，最多注入 top_n+1 条长期记忆。

## 4. 文件结构与运行

- `app/lesson19.py`：原基础版，短期历史与显式指标偏好。
- `app/lesson19_memory_store.py`：语义存储、向量计算、读写、去重、冲突、过期；只依赖 Python 标准库。
- `app/lesson19_advanced.py`：LLM 结构化提取、校验、查询改写、自动写入开关、CLI、业务图编排。
- `tests/test_lesson19_memory_store.py`、`tests/test_lesson19_advanced.py`：离线测试；真实 SQLite + Fake Embeddings / Fake Model。

不新增第三方依赖；复用原 .env 的 LLM_API_KEY、LLM_MODEL、LLM_BASE_URL、SILICONFLOW_API_KEY、EMBEDDING_MODEL 等配置。LLM 提取和查询改写，以及 Embedding 请求，都会向配置的供应商发送相关文字；不要输入敏感数据。

在 `projects/database-agent` 下执行：

```powershell
python -m pip install -r requirements.in
python -m app.lesson19_advanced --user-id alice --session-id s1
```

首次启动默认不自动提取。进阶 SQLite 文件默认位于 `data/memory/lesson19_advanced.sqlite3`，已由原课程 .gitignore 的 memory 目录规则排除。与基础版数据库独立，不自动迁移旧记录。

### 演示 A：显式触发 LLM 提取（调试入口）

```text
/learn 我是一名前端开发工程师，平时使用 React，最近在学习 LangGraph，我关注营收。
/memories
/search 前端开发技术栈
/session s2
我关注的指标的计算口径是什么？
```

预期：模型提出 `profile.occupation`、`tech.react`、`learning.langgraph`、`preference.metric` 等候选；后端将营收规范化为销售额。实际候选和排序由模型决定，不能保证完全相同。换会话后历史为零，长期记忆仍可读取；指标追问预期改写为销售额的计算口径，再进入第 18 课指标工具。无关记忆不应该影响问题，实际效果需要联调评测。

### 演示 B：去重、冲突、更新与删除

```text
/learn 我关注销售额。
/learn 我关注订单数。
/memories
/replace 我关注订单数。
/memories
/forget preference.metric
/forget-all
```

预期：槽位相同、内容相同返回 duplicate，不产生新的向量请求；同一槽位内容变化返回 conflict，原记录不变。显式 `/replace` 允许覆盖已存在的槽位并重新生成向量；`/forget` 删除指定槽位，`/forget-all` 删除当前用户的全部长期记忆。`/clear` 只清会话历史。另起 `--user-id bob` 观察用户隔离；CLI 的 user-id 是本地演示标识，不是身份认证。

### 演示 C：自动记忆与可选过期

```powershell
python -m app.lesson19_advanced --user-id alice --session-id s3 --auto-remember
python -m app.lesson19_advanced --user-id alice --session-id s4 --auto-remember --ttl-days 7
```

启用后，图正常完成并保存本轮完整问答，随后自动从本轮用户原文提取长期候选（不使用 AI 回答）。失败只记录安全的失败状态，不把长期记忆写入说成已成功；提取异常不丢弃已经生成的回答。普通陈述不会自动覆盖冲突槽位。用户明确纠正或声明旧信息变更（如“我之前是前端工程师，现在转做 AI 工程师了”）时，LLM 可以在原文证据基础上提出 `replace_existing=True`，应用层才允许更新；`/replace` 是显式调试/管理入口。模型对更正的语义判断仍可能出错，实际产品可提供确认和记忆管理入口。TTL 仅影响新建/更新的记录；重复记录不刷新 TTL。过期记录不可读取或召回，`/purge-expired` 才删除其数据库行。

## 5. 按代码执行顺序讲解（录制不讲测试代码）

### 19.6 LLM 自动提取

1. 完整展示 `MemoryCandidate`、`ExtractedMemories`、`extract_memory_candidates()`。输出结构是候选列表，可为空，不是直接写库操作。
2. `build_extract_model()` 复用结构化输出；`invoke_with_retry()` 发起模型调用。模型只能提议 key/content/evidence/replace_existing。使用已验证的 Pydantic 实例，不重复转换。
3. `validate_key()` 限制固定槽位和技术/学习/项目主题 key；`validate_content()` 限制长度。evidence 必须是用户原文连续片段，content 必须在 evidence 内；指标复用第 8 课别名，但不限制在目录内；记忆可以保存当前工具尚不支持的用户偏好，业务执行仍独立校验。校验能减少无依据的记忆，但不能证明含义正确或排除所有隐私信息。
4. `learn_from_text()` 先校验全部候选，再逐条执行存储；每条有 created/duplicate/conflict/updated/failed 的明确结果。每条独立事务，批次不是全有或全无。

必须讲清：为什么 LLM 不能直接写库？模型可能误解用户或提取敏感信息，应用层要控制候选的内容、范围、是否允许覆盖和身份权限。自动提取仅在本地明确启用后发生。

### 19.7 语义检索

1. `SemanticMemoryStore.__init__()`：复合主键 `(user_id, memory_key)`；内容、模型名、维度、向量、更新时间、过期时间同一行保存。
2. `_memory_text()`：用槽位标签和内容生成文档文本。在创建/更新时调用 `embed_documents([text])`，校验并规范化向量，再与原文一起存储。
3. `search()`：先 SQL 筛选当前用户及未过期记录；无记录直接返回，不请求 Embedding；检查模型名与维度，调用 `embed_query()`；单位向量点积就是余弦相似度，按阈值过滤，再以分数降序和 key 排序取 Top N。
4. `run_advanced_memory_turn()`：精确查 `preference.metric`，再获取语义命中，将结果按 key 合并；`resolve_memory_query()` 注入历史与相关记忆，随后复用第 18 课图。

必须讲清：余弦相似度高不代表记忆一定相关或正确；min_score=0.3 是教学默认值，不是通用最优阈值。召回使用当前原始问题，极短代词追问可能召回不足；精确槽位及近期历史作为补充。第 18 课仍只支持业务知识问答，不会因为保存职业、技术栈而变成全能个人助手，也不会自动控制回答风格。精确召回 preference.metric 属于教学业务约定；综合项目再按上下文用途分配召回，例如稳定偏好直接用于回答，任务事实用于规划，不强制全部经过问题改写。

### 19.8 去重、冲突、更新与遗忘

完整展示 `put()`、`_write_status()`、`forget()`、`purge_expired()`。同一槽位、规范化内容一致为重复；同一槽位、内容不一致为冲突；只有传入 replace=True 才覆盖（来自显式 /replace 或模型识别到原文中的明确纠正；一般陈述保持 False）。网络请求在事务外，事务内重新检查当前值，再写入，保证文本和对应向量一并更新。

反例：如果每轮都插入，用户多次说同一事实就会重复存储；如果模型直接覆盖旧记忆，一次误判会破坏用户资料；如果只更新文本不重建向量，检索仍会命中旧语义。

本例仅按槽位及规范化文本识别重复和冲突；不同槽位的同义内容、语义矛盾、时间线冲突并未自动判定。过期是逻辑不可见，清理或删除移除 SQLite 行，不等于擦除日志、旧备份或历史会话中残留的信息。

### 19.9 阶段复盘

```mermaid
flowchart LR
    Q[当前问题] --> R[召回相关记忆]
    R --> C[上下文构造]
    C --> G[业务任务执行]
    G --> H[完整短期问答]
    H --> X[可选长期记忆提取]
    X --> V[证据/策略校验]
    V --> S[长期存储]
    S -->|未来会话| R
```

核心结论：记忆是应用层持续更新的可检索数据，不是 LLM 参数被重新训练。生产系统还需要身份鉴权、数据最小化、内容安全/DLP、用户审阅、访问审计、并发测试、Embedding 版本迁移和更高效的向量索引。当前本地实现按用户全量扫描，不能用其证明大规模 ANN 性能；自动学习同步执行，真实用户界面可先交付回答并在需要时采用后台处理，本套入门不引入任务队列；模型与向量服务失败时查询明确报错，不静默混用模型。真实模型提取、检索准确性、冲突语义仍需评测。

## 6. 测试、故障与验收

```powershell
python -m unittest discover -s tests -p test_lesson19_memory_store.py -v
python -m pytest -q tests/test_lesson19_memory_store.py tests/test_lesson19_advanced.py tests/test_lesson19.py
```

存储测试覆盖真实 SQLite 隔离/重开、重复/冲突/显式更新、召回排序/阈值、过期、删除、模型/维度不一致及异常向量。编排测试使用 Fake LLM，覆盖原文证据校验、别名、空提取、跨会话精确+语义记忆注入、自动提取开关、任务失败不写历史与提取失败保留业务回答。

- 无 Embedding Key：配置第 13 课 .env；本地 `/memories`、`/forget` 不需要模型请求。
- 切换 Embedding 模型或维度：使用原配置，或备份用户确认保留的文本后重新建立向量；本节未实现自动迁移。
- 召回不准：检查 key、内容、模型、阈值和查询语义；先观察 `/search` 的 score，不盲目扩大上下文。
- 提取遗漏或错误：观察候选与原文，使用显式 `/learn`、`/replace`、`/forget`；不要将提示词或原文证据检查当完全的防泄漏控制。

验收：同一用户切换会话可读记忆，另一个用户不可；重复不重复生成向量，普通冲突不覆盖；明确纠正或显式更新后文本与向量同步；删除或过期后不再召回；任务失败不写本轮记忆。

## 7. 面试题与参考答案

1. **为什么自动提取不等于自动写入？** LLM 输出只是候选，可信写入需要应用根据身份、证据、槽位、存储规则和用户意愿执行。
2. **精确检索和语义检索如何组合？** 固定字段按用户与 key 查询；开放问题按用户范围内的向量相似度召回，合并去重后按预算注入模型。
3. **如何处理记忆冲突？** 本节同槽位新值与旧值不同即视为待处理冲突，默认保留原值；显式更新同时替换内容和向量。复杂语义冲突需另外评测或人工确认。
4. **为什么向量模型换了要重建？** 不同模型的向量空间不一定兼容，即便维度相同，点积也可能失去意义；需要记录模型标识和维度并迁移。
5. **Memory、RAG 与 Checkpoint 的区别？** Memory 是跨交互复用用户相关信息；RAG 获取业务知识；Checkpoint 恢复同一任务的执行状态，第 20 课再讲。

## 8. 动手练习与下一节

将业务指标偏好保存为长期记忆，观察跨会话问题改写；将技术主题重复记忆、制造冲突后显式更新，验证向量随内容变化；设置 TTL 并通过离线测试验证过期。能够用自己的话解释存储、召回、注入、写入和遗忘各环节后，进入第 20 课 Checkpoint。
