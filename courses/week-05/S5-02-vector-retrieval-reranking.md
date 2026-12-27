# S5-02 向量检索、召回与重排序

第 5 周 · 第 14 节 · Database Agent

## 1. 学习目标与前置知识

复用第 13 节写入的 JSONL，为一个新问题生成向量，取出最相似的文本块，再用独立模型重排。读完代码后，你应能顺着 `load_index()`、`embed_query()`、`search_knowledge()` 和 `SiliconFlowReranker.rerank()` 解释每一步的输入和输出。

前置知识是 [第 13 节的文档切分和 Embedding](S5-01-document-loading-splitting-embedding.md)。一行 JSONL 对应一个 Chunk，包含向量、原文以及 `document_id`、`chunk_index`、`chunk_id` 和 `source`。

## 2. 核心术语

| 英文 | 中文 | 在本项目中的作用 |
|---|---|---|
| Query Embedding | 查询向量 | 把本次问题编码成能与索引向量比较的数组 |
| Vector Retrieval | 向量检索 | 计算问题与索引中每个 Chunk 的相似度 |
| Candidate Recall | 候选召回 | 从所有 Chunk 中取排名靠前的 `candidate_k` 个 |
| Cosine Similarity | 余弦相似度 | 衡量两个向量方向的接近程度 |
| Reranking | 重排序 | 用问题与候选原文再次打分，返回前 `top_n` 个 |
| Cross-Encoder | 交叉编码器 | 将问题和候选文本一起输入模型，输出相关性分数 |
| Recall@K | 前 K 条召回率 | 已标注的相关 Chunk 中，有多少出现在前 K 个候选里 |

## 3. 原理与执行链路

读到「客单价的分母是客户数吗？」时，向量检索可能同时找到客单价口径与客户消费总额。两段都提到订单和客户。重排会再看问题和候选原文的具体关系，例如只有客单价那段直接说明分母是订单数。这是可能出现的排序差异，实际名次由模型返回。

~~~mermaid
flowchart TD
    Q["问题"] --> E["生成查询向量"]
    I["第 13 节 JSONL"] --> C["计算余弦相似度"]
    E --> C
    C --> K["保留 candidate_k 个候选"]
    Q --> R["按问题与候选原文重排"]
    K --> R
    R --> N["取 top_n 个结果"]
    K --> V["向量模式直接取 top_n"]
~~~

索引中的文档向量已经在导入时预计算。每次查询只需用同一个 Embedding 模型生成一个新向量。代码将两个向量各自除以长度，再把对应坐标相乘求和。这个点积就是余弦相似度。方向相同接近 1，正交为 0，方向相反接近 −1。向量维度相同只说明坐标数量一致。它们还要来自同一模型的向量空间。

## 4. 适用场景与常见误区

| 场景 | 选择及原因 |
|---|---|
| 小型教学知识库 | 用 JSONL 加线性扫描，可以逐条观察相似度 |
| 数据量扩大、查询频繁 | 考虑常驻索引或近似最近邻搜索，减少加载与逐条比较的开销 |
| 已知唯一 ID、字段值或订单编号 | 优先使用精确匹配、结构化查询或关键字检索 |
| 候选广泛相关，需要优先找到直接回答问题的段落 | 在候选集上启用重排，观察顺序变化和额外耗时 |

`candidate_k` 控制重排能看到几段，`top_n` 控制最终输出几段。召回漏掉的段落无法靠重排补回。重排分数与余弦相似度使用各自的尺度，直接相加或当成答对概率缺少依据。请求成功且有 Top N 结果，也只能说明有候选完成排序。

## 5. 文件、依赖与配置

| 文件 | 作用 |
|---|---|
| [app/lesson14.py](../../projects/database-agent/app/lesson14.py) | 索引读取、余弦召回、硅基流动重排客户端和 CLI |
| [app/lesson14_api.py](../../projects/database-agent/app/lesson14_api.py) | FastAPI 的 `POST /retrieval/search` |
| [tests/test_lesson14.py](../../projects/database-agent/tests/test_lesson14.py) | 用第 13 节索引格式、假 Embedding 和 HTTP Mock 做离线测试 |

复用已有的 LangChain、httpx、Pydantic、FastAPI 和 pytest。已有虚拟环境可直接使用，仅在缺少依赖时执行 `python -m pip install -r requirements.in`。沿用第 13 节本地 `.env` 的 `SILICONFLOW_API_KEY`、`EMBEDDING_BASE_URL`、`EMBEDDING_MODEL`。重排序配置可省略，默认如下。

~~~dotenv
RERANK_BASE_URL=https://api.siliconflow.cn/v1
RERANK_MODEL=BAAI/bge-reranker-v2-m3
RERANK_TIMEOUT_SECONDS=60
~~~

接口规范参见 [硅基流动重排序 API](https://docs.siliconflow.cn/docs/api/rerank-post) 和 [LangChain OpenAIEmbeddings](https://reference.langchain.com/python/langchain-openai/embeddings/base/OpenAIEmbeddings)。

## 6. 运行与预期结果

在 `projects/database-agent` 下执行。已有第 13 节生成的默认索引时，直接运行第二和第三条。自定义索引路径可用 `--index` 指定。

~~~powershell
.\.venv\Scripts\python.exe -m app.lesson13 ingest
.\.venv\Scripts\python.exe -m app.lesson14 "客单价的分母是客户数吗？" --candidate-k 8 --top-n 3
.\.venv\Scripts\python.exe -m app.lesson14 "客单价的分母是客户数吗？" --candidate-k 8 --top-n 3 --vector-only
~~~

输出 `candidates` 按原始召回顺序排列，`results` 按最终顺序排列。每条命中包含原文、`metadata`、`vector_rank` 和 `vector_score`。启用重排时，`results` 中每条还有 `rerank_score`。实际结果数受索引大小和候选数限制。`--vector-only` 仍调用查询 Embedding API。

HTTP 入口使用同一检索流程。在一个终端启动服务，在另一个终端发请求。

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn app.lesson14_api:app --host 127.0.0.1 --port 8000
~~~

~~~powershell
$body = @{ query = "客单价的分母是客户数吗？"; candidate_k = 8; top_n = 3; rerank = $true } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/retrieval/search -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) | ConvertTo-Json -Depth 8
~~~

## 7. 逐步读代码

1. **`load_index()`** 逐行读取 JSONL，校验重复 ID、向量长度及模型和维度一致性。每个 `IndexedChunk` 保留了文本及来源。
2. **`embeddings.embed_query(query)`** 把当前问题转成一条向量。代码在请求前检查模型名，在请求后检查维度及数值。
3. **第一次排序** 对每个 Chunk 计算余弦相似度，再按得分降序取 `candidate_k`。每条 `SearchHit` 的 `vector_rank` 从 1 开始。
4. **重排请求** 把问题和候选的原文数组发送给硅基流动。返回行里的 `index` 从 0 开始，指向发送的候选数组。例如 `index=1` 对应 `candidates[1]`，也就是原召回第 2 名。
5. **组装输出** 根据下标找回本地命中的 `source` 和 `chunk_id`，加上 `rerank_score`。候选数组保留原序，便于解释名次变化。

## 8. 项目实践

用同一份索引、同一组问题，分别开启和关闭重排。记录每个问题的首条 `chunk_id`、`source` 及对应段落。按段落内容判断是否找到了证据。

| 固定问题 | 需要找的证据 |
|---|---|
| 客单价的分母是客户数吗？ | `business_metrics.md` 的客单价章节。分母是订单数 |
| 订单金额存的是分还是元？怎么换算？ | 两篇文档都可能提供证据。金额以分存储，转换为元除以 100.0 |
| 客户订单通过哪两个字段关联？ | 数据字典或指标口径中的 `orders.customer_id = customers.id` |
| 怎么识别一笔订单已经退款？ | 当前两份文档未给出退款字段或判断规则。查看检索还能排出哪些近似文本 |

先固定 `top_n=1` 对比首条命中，再将 `candidate_k` 从 2 调到 8，观察证据是否进入候选集。如果顺序相同，仍可检查正确证据在两轮是否都排在前面。

## 9. 测试与故障排查

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson14.py
~~~

离线测试覆盖第 13 节索引兼容、余弦排序、重排下标回填、API 负载、索引格式异常、查询向量不匹配和 HTTP 错误。测试使用人工构造的向量和服务响应，可以确定排序机制正确。用真实模型的固定问题检验实际排名质量。

| 现象 | 排查 |
|---|---|
| 找不到索引 | 确认运行过 `ingest`，自定义输出用 `--index` 指向相同路径 |
| 模型或维度不一致 | 核对生成索引时的模型。用同一模型查询，或按当前配置重新建索引 |
| HTTP 422 | 检查查询内容和两个数量参数 |
| HTTP 503 | 检查索引文件和本地模型配置 |
| HTTP 502 或 CLI 模型错误 | 查错误中的服务和状态码。429 表示遇到限流，可对照 `--vector-only` 定位是 Embedding 还是重排 |

### 最小降级机制

向量召回先得到 `candidates` 和 `results = candidates[:limit]`。重排出现网络错误、HTTP 429 或 5xx 时，保留该向量排序结果，返回 `rerank_model=None` 与 `rerank_warning`，不重复生成查询向量。无效下标、非法响应结构、权限／配置错误及 Embedding 或索引错误仍明确失败，不能用降级掩盖数据错误。没有启用重排时没有警告。

## 10. 本节总结

第 13 节完成文档入库。第 14 节读取同一份索引，把问题转成向量，在本地找候选，再通过重排给候选排序。端到端的输出是带来源的文本块。第 15 节会把这些文本块注入模型上下文，生成带引用的答案并处理证据不足的场景。

## 11. 面试题与参考答案

1. **为什么先用 Embedding 召回，再用重排？**  
   文档向量可以预先生成，一次查询只编码问题，即可与大量文档向量比较。重排需要联合查看每一对问题和文本，逐一应用到全库的成本更高。候选召回缩小了精排范围。
2. **两个模型生成的向量维度都为 1024，可以直接比较吗？**  
   维度只描述坐标数量。模型决定每个坐标如何由文本产生。用于同一索引的文档和问题应使用同一模型及兼容的预处理配置。
3. **重排返回 `index=2` 时如何找回引用来源？**  
   用它定位本次请求的第 3 个候选，从该候选的本地元数据读取 `source` 和 `chunk_id`，并保留第一轮的 `vector_rank`。
4. **如何判断是召回问题还是重排问题？**  
   先查标注的相关段落是否进入 `candidates`。候选中缺失时从切分、检索策略和 `candidate_k` 排查。候选中存在但排出最终 Top N 时再看重排分数和 `top_n`。

## 12. 练习与验收标准

从固定问题中任选两条，记录两种模式下的首条命中。选中一条 `results`，通过 `chunk_id` 在 `candidates` 找回同一条记录，并解释 `vector_rank` 与最终位置。针对退款问题检查命中原文，能指出当前知识库缺少实际证据，即完成验收。
