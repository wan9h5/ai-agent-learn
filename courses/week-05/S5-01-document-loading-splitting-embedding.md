# S5-01 第十三课：文档解析、切分与 Embedding

## 1. 学习目标与前置知识

前四周已经完成模型调用、Tool Calling、Agent Loop 和 Database Agent。本周开始学习 RAG（Retrieval-Augmented Generation，检索增强生成）。

本节只完成 RAG 的离线准备阶段：

1. 从本地知识目录加载 Markdown 和 TXT 文档。
2. 将原始文件解析为 LangChain Document。
3. 使用 RecursiveCharacterTextSplitter 将长文档切分为 Chunk。
4. 为每个 Chunk 保留来源、文档 ID、块序号等 Metadata。
5. 调用 Embedding Model 将文本块转换为向量。
6. 将文本、向量和来源元数据持久化为 JSONL，为下一节向量检索做准备。

前置知识：Python 文件读写、列表与字典、LangChain Document、环境变量和模型 API。

本节暂不实现相似度检索、向量数据库、Reranker 或最终问答链路；这些内容安排在第十四、十五节。

## 2. 核心术语

| English | 中文 | 含义 |
|---|---|---|
| RAG | 检索增强生成 | 先检索外部知识，再把相关内容交给 LLM 生成回答 |
| Document | 文档对象 | 文本内容与来源元数据的组合 |
| Document Loader | 文档加载器 | 从文件或数据源读取内容 |
| Chunk | 文本块 | 为检索而切分出来的较小文本片段 |
| Chunking / Splitting | 文本切分 | 将长文档拆成适合检索和模型上下文的片段 |
| Metadata | 元数据 | 来源、文档 ID、块序号、文件类型等辅助信息 |
| Embedding | 文本向量化 | 将文本编码成固定维度的数字向量 |
| Embedding Model | 嵌入模型 | 负责把文本转换为向量的模型 |
| Vector | 向量 | 由一组数字组成的表示 |
| Ingestion / Indexing | 入库 / 索引构建 | 加载、切分、向量化并保存知识数据 |

## 3. 为什么需要 RAG？

Database Agent 解决的是结构化数据查询问题。例如：

- 订单表中有多少笔订单？
- 某个客户消费了多少钱？
- orders 表有哪些字段？

但如果用户问：

- 订单金额字段的单位是什么？
- GMV 的业务口径是什么？
- 为什么统计订单数时不能把订单明细行直接相加？
- 某个科研流程的参数代表什么？

这些答案可能存在于数据字典、业务说明、操作手册或科研文档中，而不是数据库记录里。

如果每次都把所有文档放进 Prompt，会产生三个问题：

1. 文档数量增加后，上下文窗口可能装不下。
2. 每次请求都发送大量无关内容，增加 Token 成本和延迟。
3. 模型容易被无关信息干扰。

RAG 的思路是：先从知识库中找出与当前问题相关的内容，再将这些内容交给 LLM。

## 4. RAG 的整体架构

### 4.1 离线知识入库（本节实现）

~~~text
Markdown / TXT 文件
        |
        v
   Document Loader
        |
        v
 LangChain Document
  page_content + metadata
        |
        v
  Text Splitter
        |
        v
   多个 Chunk
        |
        v
   Embedding Model
        |
        v
    Vector 向量
        |
        v
  JSONL 持久化
~~~

这条链路通常在文档更新时运行，不需要每次用户提问都重新执行。

### 4.2 在线检索与回答（后续课程实现）

~~~text
用户问题
   |
   v
问题 Embedding
   |
   v
向量相似度检索
   |
   v
相关 Chunk + Metadata
   |
   v
可选 Reranker 重排序
   |
   v
把证据放入 Prompt
   |
   v
LLM 生成回答并引用来源
~~~

请注意：本节只负责离线入库。生成向量不等于已经完成检索；第十四节才会根据问题向量寻找相似文本块。

## 5. Document：文档内容与元数据

LangChain 的 Document 不是单纯的字符串，而是一个数据对象，核心包含：

- page_content：文档正文。
- metadata：描述文档来源和属性的字典。

例如：

~~~python
Document(
    page_content="订单金额以分为单位。",
    metadata={
        "source": "data_dictionary.md",
        "document_id": "稳定的文档标识",
        "file_type": "md",
    },
)
~~~

为什么不直接只保存字符串？

因为检索到文本后，我们还需要知道它来自哪个文件、属于哪份文档、位于哪个文本块。后续第十五节会使用这些信息展示来源引用。

本节的加载器支持 UTF-8 Markdown 和 TXT 文件。PDF、DOCX、HTML 等格式需要对应的解析器，暂时不混入本节，避免把文件解析、OCR 和 RAG 核心机制混在一起。

## 6. Chunking：为什么不能整篇文档直接向量化？

假设一份数据字典有 10,000 个字符，其中既描述 customers 表，也描述 orders 表，还包含金额单位和业务统计口径。

如果整篇文档只生成一个向量：

- 用户问订单金额单位时，向量表示混合了整篇文档的主题。
- 检索结果粒度太大，给 LLM 的上下文包含很多无关内容。
- 一旦文档过长，还可能超过 Embedding API 的输入限制。

因此需要先切分。

本节使用 LangChain 的 RecursiveCharacterTextSplitter。它按照一组分隔符从更自然的边界开始切分，例如段落、换行、中文句号和逗号；只有在前面的分隔符无法满足块长度要求时，才继续使用更细的分隔符。

参数：

- chunk_size：每个文本块的目标最大字符数，本节默认 500。
- chunk_overlap：相邻文本块的目标重叠字符数，本节默认 80。
- separators：优先保留段落、句子等自然边界。
- add_start_index：在元数据中记录文本块在原文中的起始位置。

为什么需要 overlap？

假设一条规则刚好被切分到两个文本块：

~~~text
Chunk A：订单金额统计时，需要先将金额分转换为元。
Chunk B：转换后再计算订单的总金额。
~~~

如果没有重叠，两个块可能分别缺少完整语义。适当重叠可以减少边界信息丢失。

但 overlap 不是越大越好：重叠过多会产生大量重复文本，增加 Embedding 成本和检索冗余。

注意：本节 chunk_size 和 chunk_overlap 使用字符数，不是 Token 数。中文、英文和代码的 Token 密度不同，后续可以根据实际语料调整。

## 7. Embedding：把文本转换为向量

Embedding Model 会把文本转换为固定维度的浮点数数组。

例如：

~~~text
"订单金额的单位是分"
          |
          v
[-0.02, 0.13, 0.08, ..., -0.04]
~~~

这里的数字不是词语编号，也不是模型生成的摘要，而是模型学习到的语义表示。

直观理解：

- 语义相近的文本，通常在向量空间中更接近。
- 表达方式不同，但含义接近，也有机会被检索到。
- 向量的每一维通常没有可以直接解释的业务含义。

本节使用 LangChain 的 OpenAIEmbeddings 适配器，连接硅基流动兼容 OpenAI 的 Embedding API，并通过 embed_documents() 批量生成文档向量。请求地址为 https://api.siliconflow.cn/v1/embeddings。

需要区分两个模型：

| 模型 | 作用 |
|---|---|
| Chat Model | 根据上下文理解问题并生成自然语言回答 |
| Embedding Model | 把文本编码为向量，供后续相似度检索 |

Embedding Model 不负责回答用户问题。默认使用硅基流动免费模型 BAAI/bge-m3，官方模型信息标注为多语言、1024 维、最大 8192 Token。注意选择精确模型 ID `BAAI/bge-m3`；不要误选收费的 `Pro/BAAI/bge-m3`。价格以[硅基流动官方模型价格页](https://siliconflow.cn/pricing)当前显示为准。

重要约束：建立索引和查询时应使用兼容的同一套 Embedding 模型及向量维度。更换 Embedding 模型后，旧向量和新向量通常不能直接混合比较，需要重新构建索引。

### 7.1 Embedding API 配置

本节使用硅基流动（SiliconFlow）的 OpenAI 兼容 Embedding API：

- 请求地址：`https://api.siliconflow.cn/v1/embeddings`
- Base URL：`https://api.siliconflow.cn/v1`
- API Key 环境变量：`SILICONFLOW_API_KEY`
- 默认模型：`BAAI/bge-m3`
- 向量维度：1024
- 最大输入长度：8192 Token

请在项目本地 `.env` 中配置：

~~~env
SILICONFLOW_API_KEY=替换为你重新创建的密钥
EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_TIMEOUT_SECONDS=60
~~~

聊天模型继续使用原有的 `LLM_API_KEY`、`LLM_MODEL` 和 `LLM_BASE_URL`；Embedding 单独读取 `SILICONFLOW_API_KEY`，不会自动回退使用聊天模型密钥。这样可以避免把一个供应商的密钥发送给另一个供应商。

硅基流动官方价格页当前将 `BAAI/bge-m3` 标记为免费；不要误选收费版本 `Pro/BAAI/bge-m3`。免费模型的调用限制和可用性可能调整，以[官方价格页](https://siliconflow.cn/pricing)和模型广场为准。官方 API 文档说明了 Bearer Token、`model`、`input` 和 `encoding_format` 等请求字段，详见[Embeddings API](https://api-docs.siliconflow.cn/docs/api/embeddings-post)。

代码将 SDK 隐式重试设为 0，避免和应用层重试策略叠加；本节先把调用边界讲清楚，后续再完善统一的 Embedding 可靠性策略。

## 8. 本节代码与文件结构

新增：

- app/lesson13.py：文档加载、文本切分、Embedding 调用、向量校验和 JSONL 保存。
- tests/test_lesson13.py：使用 FakeEmbeddings 测试切分、元数据、向量数量、维度、非法数值和持久化。
- knowledge_base/data_dictionary.md：示例数据库数据字典。
- knowledge_base/business_metrics.md：订单数、订单金额和客单价等业务口径。

生成文件（不会提交到 Git）：

- data/rag/lesson13_embeddings.jsonl：每行保存一个 Chunk、来源元数据和对应向量。

依赖：

~~~powershell
uv pip install -r requirements.in
~~~

本节新增 langchain-text-splitters。Embedding 调用复用已有 langchain-openai，不需要安装另一个模型 SDK。

## 9. 运行步骤

在项目目录 projects/database-agent 下执行。

### 9.1 预览文档和切分结果（不调用模型）

~~~powershell
python -m app.lesson13 preview
~~~

调整切分长度：

~~~powershell
python -m app.lesson13 preview --chunk-size 400 --chunk-overlap 60
~~~

预览会输出文档数量、文本块数量，以及前几个文本块的来源、ID、字符数和正文片段。

### 9.2 生成 Embedding 并保存

先确认本地 .env 中已经配置 Embedding API：

~~~env
SILICONFLOW_API_KEY=替换为你重新创建的密钥
EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1
EMBEDDING_MODEL=BAAI/bge-m3
~~~

请使用新创建的密钥，不要继续使用已经在聊天中明文发送的旧密钥。聊天模型的 `LLM_API_KEY` 与 Embedding 的 `SILICONFLOW_API_KEY` 是两套独立配置。

执行：

~~~powershell
python -m app.lesson13 ingest
~~~

也可以指定模型和切分参数：

~~~powershell
python -m app.lesson13 ingest --embedding-model BAAI/bge-m3 --chunk-size 400 --chunk-overlap 60
~~~

成功后会输出：

- 文档数量。
- 文本块数量。
- Embedding 模型名称。
- 向量维度。
- JSONL 输出路径。

预览命令不需要 API Key；ingest 会调用硅基流动的 `BAAI/bge-m3`。该模型在官方价格页当前标记为免费，但仍受账户限流和平台可用性约束；请勿使用收费的 `Pro/BAAI/bge-m3`。

### 9.3 离线测试

~~~powershell
python -m pytest tests/test_lesson13.py -q
~~~

测试使用 FakeEmbeddings，不调用外部模型服务，也不产生 Token 或 Embedding 费用。

### 9.4 最小知识库文档管理（CLI）

在 `knowledge_base/` 目录中新增、编辑或删除 UTF-8 Markdown/TXT 文件，再运行：

```powershell
python -m app.lesson13 list
python -m app.lesson13 ingest
```

`list` 只读取文件元数据，不请求 Embedding；`ingest` 按当前目录重新构建完整索引，以原子替换方式写入 JSONL。删除或修改文件后必须重新 ingest，否则旧索引仍可能被检索。删除最后一份文档后 ingest 将索引清空（不调用 Embedding），避免继续返回已删除内容。目录不存在或非 UTF-8 等异常仍应报错，不当成空目录。此处直接使用本地文件目录作为最小管理方式，不引入上传 API、数据库、增量索引或额外服务；综合项目再提供简单界面。

## 10. 关键执行链路

~~~text
main()
  |
  +-- load_documents(source_dir)
  |     +-- 遍历 .md / .txt
  |     +-- 读取 UTF-8 文本
  |     +-- 生成 document_id
  |     +-- 构造 Document(page_content, metadata)
  |
  +-- split_documents(documents)
  |     +-- 创建 RecursiveCharacterTextSplitter
  |     +-- split_documents()
  |     +-- 为每个 Chunk 生成 chunk_id
  |     +-- 写入 chunk_index / start_index / char_count
  |
  +-- build_embeddings()
  |     +-- 读取本地 .env
  |     +-- 读取 Embedding API 配置
  |     +-- 创建 OpenAIEmbeddings
  |
  +-- embed_chunks(chunks, embeddings)
  |     +-- embeddings.embed_documents(texts)
  |     +-- 校验向量数量
  |     +-- 校验维度与数值
  |     +-- 组合文本、向量和元数据
  |
  +-- save_embedding_records(records)
        +-- 写入临时 JSONL
        +-- os.replace() 原子替换输出文件
~~~

这里有一个重要边界：

Document Loader 和 Text Splitter 不调用 LLM；Embedding 阶段调用专门的嵌入模型；保存 JSONL 只是持久化，不代表已经完成向量检索。

## 11. 常见误区与工程注意事项

1. **Chunk 越小越好吗？** 不是。过小会丢失上下文，过大则会降低检索粒度。需要结合语料和检索任务调参。
2. **Overlap 越大越好吗？** 不是。过大的重叠会制造重复内容，增加存储与检索成本。
3. **Embedding 就是摘要吗？** 不是。向量不等于摘要，不能直接当作人类可读内容。
4. **生成向量就完成 RAG 了吗？** 不是。还需要向量检索、排序、Prompt 注入和答案质量控制。
5. **只保存向量够不够？** 不够。必须同时保存原文和来源元数据，否则检索后无法向用户展示证据。
6. **更换 Embedding 模型能直接复用旧向量吗？** 通常不能。模型和维度可能不同，应重新构建索引。
7. **Prompt 可以替代知识库吗？** 不能。Prompt 是指令，RAG 是按需检索外部知识，两者职责不同。

## 12. Summary

- RAG 将外部知识检索与 LLM 生成结合起来。
- Document 将正文与 Metadata 放在同一个对象中。
- Chunking 把长文档切成适合检索的小片段。
- RecursiveCharacterTextSplitter 优先从段落、换行和句子等自然边界切分。
- Chunk Overlap 用于减少切分边界的信息损失。
- Embedding Model 把文本转换成固定维度的向量。
- 文档向量和原文、来源元数据需要一起保存。
- 本节生成 JSONL，为第十四节向量检索与重排序准备数据。

## 13. 面试题与参考答案

### 1. 为什么 RAG 需要先进行 Chunking，而不是直接把整篇文档向量化？

整篇文档向量会混合多个主题，导致检索粒度过粗；过长文本也可能超过 Embedding 模型输入限制。切分后可以更准确地定位相关内容，并控制注入 LLM 的上下文长度。

### 2. Chunk Size 和 Chunk Overlap 分别解决什么问题？

Chunk Size 控制文本块粒度；Chunk Overlap 在相邻文本块之间保留部分重复内容，减少关键信息刚好位于切分边界而丢失上下文的问题。两者都需要根据语料和任务调参。

### 3. Embedding 与 Chat Model 有什么区别？

Embedding Model 将文本映射为向量，用于语义相似度计算和检索；Chat Model 根据输入上下文生成自然语言或结构化回答。二者服务于不同阶段。

### 4. 为什么向量记录还要保存原文和 Metadata？

向量用于计算相似度，但本身不可读。检索命中后需要原文作为证据，还需要来源、文档 ID 和块序号用于追溯、引用和去重。

### 5. 更换 Embedding Model 后，为什么通常需要重新构建向量索引？

不同模型学习到的向量空间和维度可能不同。旧文档向量与新查询向量不一定处于兼容的语义空间，直接比较会导致结果失真。

## 14. 动手练习与验收

1. 修改 data_dictionary.md，增加一个字段说明，重新执行 preview，观察它落在哪个 Chunk。
2. 分别使用 chunk_size=300、500、800，比较文本块数量和内容边界。
3. 将 chunk_overlap 改为 0，再改为 100，观察切分结果和重复内容。
4. 执行 ingest，检查 JSONL 中是否同时包含 content、embedding、embedding_model 和 source。
5. 能够讲清楚从原始文件到向量记录的完整执行链路。

完成标准：能够解释 Document、Chunk、Metadata、Embedding 的关系，理解为什么本节只完成离线入库，以及下一节如何利用这些向量完成语义检索。
