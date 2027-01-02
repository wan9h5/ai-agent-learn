# 学习进度

## S1-01：直接调用模型 API 与 LangChain

- 教材与代码：已准备。
- 自动验证：Python 3.12.14；20 项 pytest 通过；pip check、CLI 帮助、两种后端空输入退出与本课本地 Markdown 链接检查通过。
- 远程同步：之前写入授权失败，课程包包含最新代码；本地提交不等于已推送 GitHub。
- 真实服务联调：待学习者在本地配置自己的服务后完成；课程生成时未使用真实模型密钥。
- 学习验收：待完成，不因教材生成而自动标记掌握。

### 我的运行记录（完成练习后填写）

- 日期：
- Python 版本：
- 模型服务 / 模型 ID（不填密钥）：
- direct 运行结果：
- langchain 运行结果：
- pytest 结果：
- 修改 system 提示后的观察：
- 我能解释的执行链路：
- 仍然困惑的问题：
- 本课面试题复盘：
- 下一节：S1-02 Message、Prompt、Token 与上下文窗口。

## S1-02：Message、Prompt、Token 与上下文窗口

- 教材与代码：已准备多轮入口、完整轮次裁剪、用量观察与状态测试。
- 自动验证：33 项 pytest 通过（包含第一课 20 项）；本地 /history、/reset、/exit 与本课文档链接检查通过。
- 真实服务联调：待学习者在本地完成；自动测试不会使用真实密钥或产生模型调用费用。
- 学习验收：待完成；提供教材不代表已经掌握。
- 远程同步：与 S1-01 一样，尚待可写的 GitHub 授权。

### 我的运行记录

- 两轮版本背景与追问：
- 第一 / 二轮 input_tokens：
- keep-turns=1 的历史变化：
- /reset 的结果：
- 自动测试结果：
- 对“保存历史”和“本次发送上下文”的解释：
- 仍然困惑的问题：
- 下一节：S1-03 Streaming 与 Structured Output。

## S1-03：Streaming 与 Structured Output

- 教材与代码：已准备并同步至 GitHub；新增流式 CLI、结构化查询意图、FastAPI SSE / JSON 接口、可选终端客户端及离线测试。
- 自动验证：课程讲义记录 9 项离线测试通过；本次同步只完成文件写入，没有在当前环境重新执行 pytest。
- 真实服务联调：待学习者使用原有 .env 在本地验证；未使用真实密钥，也未调用真实模型。
- 学习验收：待完成；教材与代码已准备不代表已经掌握。
- 下一节：S2-01 System/User Message 与 Prompt Template。

## S2-01：System Message、User Message 与 Prompt Template

- 教材与代码：已准备并同步至 GitHub；新增 app/lesson04.py，包含 ChatPromptTemplate、动态变量、MessagesPlaceholder、历史消息转换与 CLI 预览/调用入口。
- 测试：新增 tests/test_lesson04.py，覆盖角色分离、模板变量、历史插入、旧 system 过滤、非法角色、空输入和 MockTransport 请求内容。
- 自动验证：GitHub 文件写入成功；当前执行环境没有检出项目工作区，因此未在本地重新运行 pytest。请在学习者本地运行文档中的测试命令。
- 真实服务联调：待学习者使用原有 .env 执行 ask 命令；本节文件生成与测试不使用真实密钥，也不调用真实模型。
- 学习验收：待完成；教材与代码已准备不代表已经掌握。
- 下一节：S2-02 Pydantic、JSON Schema 与结构化输出校验。

## S2-02：Pydantic、JSON Schema 与结构化输出校验

- 教材与代码：新增 S2-02 讲义、app/lesson05.py 和 tests/test_lesson05.py；继续复用 S1-03 的 build_model() 与原有 .env，不新增依赖。
- 功能：新增嵌套 FilterCondition、DatabaseQueryIntent、JSON Schema 生成、strict Structured Output、字段校验和跨字段业务校验。
- 测试：覆盖合法对象、Schema 必填字段、缺字段、错误类型、多余字段、嵌套字段、业务约束、MockTransport 模型调用和空输入。
- 自动验证：之前代码与测试已同步；需要在学习者本地运行 pytest，不能仅凭教材生成标记测试通过。
- 真实服务联调：待学习者使用原有 .env 执行 extract 命令；未使用真实密钥，也未调用真实模型。
- 学习验收：待完成；教材与代码已准备不代表已经掌握。
- 下一节：S2-03 超时、重试、错误分类与模型适配。

## S2-03：超时、重试、错误分类与模型适配

- 教材与代码：新增 S2-03 讲义、app/lesson06.py、app/lesson06_api.py 和 tests/test_lesson06.py。
- 配置：复用 app/config.py 的 Settings.from_env()，从原有 .env 读取 LLM_API_KEY、LLM_MODEL、LLM_BASE_URL、LLM_TIMEOUT_SECONDS 和 LLM_MAX_COMPLETION_TOKENS；不新增密钥，不覆盖 .env。
- 功能：新增统一错误分类、有限重试、指数退避、随机抖动、LangChain 模型适配器、ReliableQueryService 和 FastAPI 统一错误响应。
- 测试：覆盖超时、连接错误、429、5xx、认证错误、请求错误、结构化校验错误、最大尝试次数、退避、配置复用和 API 错误格式。
- 自动验证：本次通过 GitHub 文件提交更新教材与代码；当前没有在学习者本地运行 pytest，因此测试结果待本地确认。
- 真实服务联调：待学习者在原有 .env 下运行 CLI 或 FastAPI；本次没有读取或提交真实密钥，也没有调用真实模型。
- 学习验收：待完成；教材与代码已准备不代表已经掌握。
- 下一节：第三周 S3-01 Function Calling / Tool Calling 的执行机制。

## S3-01：Function Calling / Tool Calling 执行机制

- 教材与代码：app/lesson07.py、tests/test_lesson07.py 和 S3-01 讲义已存在于仓库。
- 课程边界：单轮工具调用闭环，不包含持续 Agent 循环；工具读取内置指标目录，不连接数据库。
- 学习验收：待学习者完成本地运行和知识复盘。
- 下一节：S3-02 工具定义、参数 Schema 与结果返回。

## S3-02：工具定义、参数 Schema 与结果返回

- 新增文件：app/lesson08.py、tests/test_lesson08.py 和 S3-02 讲义。
- 功能：两个独立工具、显式 Pydantic args_schema、JSON Schema 查看、Tool Registry、参数校验、业务错误、工具执行异常和 ToolMessage 回传。
- 测试设计：覆盖工具 Schema、正常结果、别名、未知指标、搜索、缺失/错误/空白/额外参数、未知工具、工具异常、多工具调用和模型结果回传。
- 自动验证：本次通过 GitHub Git Data API 写入单个提交；当前执行环境未安装项目的 langchain-core 依赖，因此没有声称 pytest 已通过。请在学习者本地运行讲义中的 pytest 命令。
- 真实服务联调：ask 命令复用原有 .env；本次没有读取密钥，也没有调用真实模型。
- 学习验收：待完成；代码和讲义已同步不代表已经掌握。
- 下一节：S3-03 使用 LangChain 构建 Agent 循环。

 
## S3-03：使用 LangChain 构建 Agent 循环

- 新增文件：app/lesson09.py、tests/test_lesson09.py 和 S3-03 讲义。
- 功能：复用 S3-02 的工具、Schema 和注册表；实现多轮模型决策、工具执行、AIMessage/ToolMessage 历史追加、直接回答终止、最大工具调用轮次和无工具最终归纳。
- 测试设计：覆盖连续多轮工具调用、单轮多个工具、模型直接回答、最大轮次、未注册工具、最终归纳意外返回 tool_calls、非法轮次、空问题、空工具列表和非 AIMessage 响应。
- 自动验证：代码已进行静态语法检查；当前执行环境未安装项目所需的 langchain-core / langchain-openai，因此不能声称真实依赖环境下的 pytest 已通过。请在学习者本地按讲义运行本节测试。
- 真实服务联调：ask 命令复用原有 .env；本次没有读取密钥，也没有调用真实模型。
- 学习验收：待完成；代码与讲义已同步不代表已经掌握。
- 下一节：第四周 S4-01 数据库 Schema 与元数据读取。


## S4-01：数据库 Schema 与元数据读取

- 新增文件：app/lesson10.py、tests/test_lesson10.py 和 S4-01 讲义。
- 功能：读取 SQLite 表、列、声明类型和外键；通过闭包绑定数据库路径，将真实 Schema 作为 Agent 工具结果返回。
- 学习验收：已完成课程讲解；本地测试记录由学习者实际运行后填写。
- 下一节：S4-02 自然语言转 SQL 与结果处理。

## S4-02：自然语言转 SQL 与结果处理

- 新增文件：app/lesson11.py、tests/test_lesson11.py 和 S4-02 讲义。
- 功能：新增示例业务数据、Schema 工具、只读 SQL 工具、SQL 结果 JSON 序列化，以及复用 S3-03 Agent Loop 的数据库查询闭环。
- 基础保护：SQLite mode=ro、Authorizer 只允许读取相关操作、只接受 SELECT/WITH 查询、单语句执行和默认 100 行上限。
- 测试设计：覆盖聚合查询、金额分转元、空结果、行数截断、写操作拒绝、WITH 查询授权、缺失数据库、Schema 前置条件、SQL 错误回传和 Agent 完整调用链。
- 自动验证：本次已生成并提交代码与测试文件；未在当前环境安装项目依赖并运行 pytest，测试结果待学习者本地确认。
- 真实服务联调：init、schema、sql 不调用模型；ask 复用原有 .env。本次没有读取密钥，也没有调用真实模型。
- 学习验收：待完成；代码和讲义已同步不代表已经掌握。
- 下一节：S4-03 只读权限、SQL 限制、超时和人工确认。


## S5-01：文档解析、切分与 Embedding

- 新增文件：app/lesson13.py、tests/test_lesson13.py、knowledge_base/data_dictionary.md、knowledge_base/business_metrics.md 和 S5-01 讲义。
- 功能：支持 Markdown/TXT 加载、LangChain Document、RecursiveCharacterTextSplitter、来源与 Chunk 元数据、Embedding API、向量校验和 JSONL 原子持久化。
- 依赖：新增 langchain-text-splitters；Embedding 复用 langchain-openai 的 OpenAI 兼容客户端，连接 SiliconFlow API。
- 默认模型：BAAI/bge-m3（官方价格页当前标注免费，1024 维、最大 8192 Token）；不要误选收费的 Pro/BAAI/bge-m3。
- 测试设计：使用 FakeEmbeddings 覆盖文件读取、空目录、切分参数、来源元数据、向量数量/维度/数值校验和 JSONL 保存。
- 自动验证：文件已写入 GitHub；尚未在学习者 Windows 环境运行 pytest，也未调用真实 Embedding API。
- 真实服务联调：待学习者在本地 .env 配置 SILICONFLOW_API_KEY、EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1 和 EMBEDDING_MODEL=BAAI/bge-m3 后运行 ingest；preview 和离线测试不需要 API Key。之前在聊天中暴露的旧 Key 应先撤销并重新创建，本项目不使用或保存聊天中明文发送的 Key。
- 学习验收：待完成；教材与代码已准备不代表已经掌握。
- 下一节：S5-02 向量检索、召回与重排序。


### S5-01 GitHub 静态代码审查补充（2026-12-08）

- 已检查 lesson13.py、test_lesson13.py、requirements.in / requirements.txt、.env.example、项目 README 和课程讲义。
- 修复 CLI 读取 .env 的顺序：现在会先加载环境变量，再解析 EMBEDDING_MODEL，避免忽略用户在 .env 中设置的模型名。
- 将 Embedding 单次批量文本数限制为 32，降低一次请求过大的风险。
- 增加 SiliconFlow 配置单元测试，验证 API Key、Base URL、模型名、超时和批量参数；增加缺少 Key 的异常测试。
- 将生成目录 projects/database-agent/data/rag/ 加入 .gitignore，避免误提交向量数据。
- 更新根 README 和 Database Agent README，补齐第十三课入口与当前阶段。
- 说明：本次审查基于 GitHub 源码静态检查；当前执行环境无法连接 GitHub 拉取工作区，因此未实际运行 pytest，也未发送真实 Embedding 请求。测试仍需在本地验收。


## S5-02：向量检索、召回与重排序

- 新增文件：app/lesson14.py、app/lesson14_api.py、tests/test_lesson14.py 和 S5-02 讲义。
- 功能：复用 S5-01 JSONL，使用 BAAI/bge-m3 生成查询向量、按余弦相似度召回，再用 BAAI/bge-reranker-v2-m3 重排，保留来源及两轮排序信息。
- 验证：离线测试覆盖索引读入、召回、Mock 重排请求及响应下标映射、CLI、HTTP 入口和异常边界。真实模型排序待用讲义中的固定问题验收。
- 下一节：S5-03 检索结果注入、来源引用与质量检查。

## GitHub Actions：自动回归测试

- 工作流：.github/workflows/python-ci.yml，已在 GitHub Actions 中识别并启用。
- 触发条件：push 到 main、针对 main 的 Pull Request、手动 workflow_dispatch。
- 最新验证：2026-12-08，Python 3.12，依赖安装成功、pip check 通过、compileall 通过、pytest **183 passed，4 warnings**。
- 本次 CI 首轮发现 7 个旧测试失败，已修复：FastAPI 空输入测试依赖隔离、指标搜索优先匹配指标名、订单示例总额预期修正为 730 元、SQLite Authorizer 对 main 数据库名称为空值的兼容。
- CI 不配置真实 API Key；模型调用和 Embedding 测试使用 Mock/Fake，不产生真实 API 请求。
- 最新运行记录：[GitHub Actions Run #11](https://github.com/wan9h5/ai-agent-learn/actions/runs/48041399868)。


## S6-02：条件路由、循环与终止条件

- 新增 lesson17.py、test_lesson17.py 和 S6-02 讲义。
- 功能：复用第 15–16 课，添加条件边、有限检索扩展循环、业务终止与框架步数兜底。
- 静态 Python 语法检查通过；完整依赖环境下的 pytest 和真实服务联调待验证。CI 使用离线 Fake RAG，不需要 API Key。
- 学习验收：待完成。
- 下一节：S6-03 Workflow 与 Agent 的区别及混合架构。

## S6-03：Workflow 与 Agent 的区别及混合架构

- 新增 lesson18.py、test_lesson18.py 和 S6-03 讲义。
- 功能：固定校验、模型结构化决策、条件路由、指标工具/自适应 RAG/澄清分支及必经结果校验。
- 自动验证：Python 3.12.16、LangGraph 1.3.3、langchain-core 1.9.5；本节 16 项离线测试通过，Python 编译检查通过。全仓 CI 和真实模型联调待验证。
- 学习验收：待完成，教材发布不等于掌握。
- 下一节：S7-01 对话状态、短期记忆与长期记忆。

## S7-01：对话状态、短期记忆与长期记忆

- 新增 lesson19.py、test_lesson19.py 和 S7-01 讲义。
- 功能：按用户+会话维护有限历史；SQLite 持久化明确指定的关注指标；上下文补全后复用第 18 课混合图，不将旧任务状态带入新任务。
- 自动验证：Python 编译检查通过；独立记忆类的会话隔离、裁剪和真实 SQLite 读写/更新/删除冒烟检查通过。当前执行环境缺少完整 LangChain/LangGraph/pytest 依赖，未运行完整测试，待 CI 或本地验证；未调用真实模型。
- 学习验收：待完成。
- 下一节：S7-02 Checkpoint、持久化与恢复。

### S7-01 进阶（19.6–19.9）

- 新增 lesson19_memory_store.py、lesson19_advanced.py、两份测试和进阶讲义；原基础版不变。
- 功能：LLM 结构化候选提取及原文证据校验、用户隔离的 SQLite 记忆向量、精确槽位和语义召回、去重/冲突/显式更新、删除和 TTL；复用第 18 课混合图。
- 验证：Python 编译和 8 项真实 SQLite + Fake Embedding unittest 均通过；使用模拟外部依赖的编排冒烟检查通过。当前环境未安装项目完整 LangChain/LangGraph/pytest，未执行完整 pytest 或真实模型联调；待 CI/本地验证。
- 学习验收：待完成原第 19 课及新增进阶讲解；下一节仍为 S7-02 Checkpoint。

## S7-02：Checkpoint、持久化与恢复

- 新增 lesson20.py、test_lesson20.py 和 S7-02 讲义；复用第 8 课指标工具及第 16 课图结构。
- 功能：SqliteSaver、thread_id、静态断点、get_state、get_state_history、invoke(None) 跨进程恢复。
- 依赖：requirements.in 新增 langgraph-checkpoint-sqlite==3.2.0，原 langgraph==1.3.3 不变。
- 自动验证：Python 3.12.16；5 项本节测试通过，全套离线回归 280 passed、4 warnings，compileall 通过；独立 CLI 进程 start/inspect/resume/history 验证通过。未调用真实模型。
- 学习验收：开始第 20 课，待完成讲解；第 21 课才引入动态人工审核。

## S7-03：Human-in-the-loop、暂停、审核与继续

- 新增 lesson21.py、test_lesson21.py 和 S7-03 讲义；复用第 6 课模型调用、第 16～18 课图编排、第 20 课 SQLite Checkpoint。
- 功能：结构化待办计划、无需模型的直接标题入口、动态 interrupt、Command 恢复、批准/拒绝、真实 SQLite 写入、审核历史、已批准节点重试与稳定任务 ID 去重。
- 依赖不变；Python 3.12.16、按 requirements.in 直接版本安装依赖。编译检查和 pip check 通过；本节 11 项测试通过，全套离线回归 298 passed、4 warnings（既有测试的依赖警告）；验证独立 CLI 进程恢复及写入后故障重试，未调用真实 LLM。
- 学习验收：代码已就绪，待第 21 课完整讲解与本地演示；完成后进入 S8-01 MCP。

## S8-01：MCP 架构、Tool、Resource 与 Prompt

- 新增 lesson22.py、lesson22_server.py、test_lesson22.py 和 S8-01 讲义；复用第 8 课指标目录及工具。
- 功能：Host 启动 stdio Server，MCP Client 协商协议、发现并实际访问 Tool/Resource/Prompt。无需模型或密钥。
- 依赖：requirements.in 新增官方 MCP SDK v2（mcp==2.0.0）；requirements.txt 同步成功 CI 的完整依赖解析快照。
- 自动验证：Python 3.12.16（Linux）下 pip check、compileall 与完整回归通过，301 passed、4 warnings（既有依赖警告）。首次 CI 发现固定 SDK 2.0.0 需显式传入 stdio_client(SERVER_PARAMS)，已修复；两项真实 MCP stdio 测试通过。详见 [GitHub Actions](https://github.com/wan9h5/ai-agent-learn/actions/runs/52988954542)。当前 Windows 环境网络限制未安装 MCP v2，待学习者在本地演示。
- 学习验收：代码及教材先提交，讲解从 Host/Client/Server 角色开始。待完成后进入 S8-02 Server。

## S8-02：使用 Python MCP SDK 编写 MCP Server

- 新增 lesson23_server.py、lesson23.py、test_lesson23.py 和 S8-02 讲义。
- 功能：注册真实只读 SQL Tool、数据库 Schema Resource、分析 Prompt；由真实 stdio Client 发现并调用。显式初始化第 11 课示例数据库；复用第 12 课只读权限、表白名单、结果上限及查询超时。
- 依赖不变，使用第 22 课固定 MCP SDK v2。新增真实 stdio 集成测试覆盖正常查询、发现、参数错误、禁止写入和越权访问、缺失数据库；当前 Windows 环境新增代码语法编译通过，直接运行复用的 SQLite 执行器验证了订单数 5 和销售额 730 元；尚未安装 MCP v2，完整 MCP 集成测试交由 GitHub Actions 验证。
- 学习验收：代码先提交，待完整讲解与运行演示，之后进入 S8-03。

## S8-03：MCP Client 接入 Agent 与安全边界

- 新增 lesson24.py、独立订阅 Client/Server、三份测试和 S8-03 讲义，复用第 23 课数据库 Server 及第 12 课审批和只读执行策略。
- 功能：MCP 工具发现、模型工具定义适配、真实 Schema 注入、异步 Agent Loop、Host 白名单/参数校验/审批、ToolMessage 结果回填；独立真实订阅实验验证工具新增/移除、资源新增、指定资源正文更新和通知过滤。
- 依赖不变；已核对本地 MCP SDK 2.0.0 API。当前 Windows 执行环境的 MCP 通信演示未在预期时间内结束；完整测试交由 CI 验证，未调用真实 LLM。
- 学习验收：待完整讲解、运行及确认；完成后进入第 25 课 Multi-Agent。

## S9-01：Router、Supervisor、Subagent

- 新增 lesson25.py、test_lesson25.py 与 S9-01 讲义；复用第 8/9 课指标 Agent、第 24 课 MCP Database Agent。
- 功能：结构化 Router、确定性 Supervisor、单目标委派、独立角色信息及工具权限、结果返回与失败处理；审批及 Server 只读约束不变。
- 依赖不变；本地语法与模块导入检查通过；离线自动化验证包含真实指标工具、MCP/SQLite 查询及批准拒绝，完整回归由 CI 验证，未调用真实 LLM。
- 学习验收：待完成逐段讲解与演示；下一节讨论并行、任务委派、结果合并与部分失败。
