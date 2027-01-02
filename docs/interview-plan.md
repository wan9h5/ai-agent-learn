# AI Agent 岗位与面试计划

## 面试准备目标

不仅能解释概念，还要能够：

- 画出系统架构并说明组件职责。
- 比较不同实现方案的取舍。
- 讲清工具调用、状态更新和任务恢复的执行链路。
- 排查失败、延迟、成本和质量问题。
- 解释项目中的安全边界、测试策略和生产部署方式。
- 诚实说明项目中亲自实现的部分、取舍和不足。

## 面试题覆盖范围

### LLM 应用基础
- 直接调用模型 API 与使用 LangChain 有什么区别？
- Token 与上下文窗口是什么？
- 为什么结构化输出仍然需要校验？
- Pydantic 与 JSON Schema 有什么区别？
- model_json_schema()、with_structured_output() 和 invoke() 分别做什么？
- field_validator 与 model_validator 分别适合什么场景？
- 如何处理流式响应、超时和模型输出异常？
- 为什么不能对所有模型调用异常进行重试？
- 指数退避和随机抖动分别解决什么问题？
- 单次 Timeout 与整个业务请求的 Deadline 有什么区别？
- SDK 重试与应用层重试叠加会产生什么问题？
- Model Adapter 如何降低模型供应商耦合？

### Tool Calling
- Tool Calling 的完整执行链路是什么？
- 模型是否直接执行工具？
- 如何定义工具 Schema 并验证参数？
- 工具失败时如何决定重试、返回错误或终止？
- 单轮 Tool Calling 与 Agent Loop 有什么区别？
- 为什么每轮都要把 AIMessage 和 ToolMessage 追加到消息历史？
- 一个 AIMessage 包含多个 tool_calls 时，应该如何计算迭代轮次？
- Agent 为什么必须由应用程序设置最大工具调用轮次，而不能只依赖 Prompt？
- 达到最大工具调用轮次后，如何安全地生成最终回答？

### RAG
- RAG 为什么需要切分文档？
- Embedding、召回、重排序各自解决什么问题？
- 如何评估检索质量和最终答案质量？
- 何时直接查询数据库更合适，何时需要 RAG？

### LangGraph 与 Memory
- State、Node、Edge 分别是什么？
- Workflow 和 Agent 有什么区别？
- 模型路由与多轮 Agent Loop 有什么区别？哪些步骤应保留为确定性 Workflow？
- 为什么 LLM 决策节点、条件路由函数、业务执行节点和结果校验节点要分离？
- 如何处理循环与终止条件？
- add_edge 与 add_conditional_edges 有什么区别？路由函数何时读取 State？
- 业务尝试次数与 recursion_limit 有什么区别？
- 为什么证据不足和模型调用错误不能采用相同的循环策略？
- 对话历史、短期记忆、长期记忆、任务 State 和 RAG 知识库有什么区别？
- 如何根据 user_id 和 session_id 隔离数据，为什么本地标识不等于鉴权？
- 记忆存储、检索和上下文注入各自负责什么？为什么不自动保存每条对话？
- 如何从用户原文自动提取长期记忆？为什么模型候选还要验证和控制写入？
- 如何结合按用户/槽位的精确检索与语义向量检索？为什么要检查 Embedding 模型和维度？
- 如何处理同槽位重复、冲突、显式更新、删除和 TTL？为什么不能把语义检索结果当成已验证事实？
- Checkpoint、短期记忆和长期记忆有什么区别？
- thread_id 与 checkpoint_id 有什么区别，get_state 与 get_state_history 分别返回什么？
- 如何恢复已持久化的静态断点？为什么不能直接用原输入重新 invoke？
- Checkpointer 为什么不能保证外部副作用恰好执行一次？如何实现幂等？
- interrupt_before 与 interrupt() 的区别？如何利用 Command(resume=...) 传入外部审核决策？
- 恢复时哪些节点需要重跑？为什么不能在 interrupt() 之前随意产生副作用？
- 如何把人工批准、执行权限和模型计划区分开？真实写入后发生故障时如何借助业务幂等键避免重复创建？

### MCP 与 Multi-Agent
- MCP 解决什么问题？与 Tool Calling 有什么区别？
- MCP Host、Client 和 Server 分别承担什么职责？
- MCP Tool、Resource、Prompt 的发现与访问分别有哪些区别？
- 能力发现、协议协商、实际工具调用和业务授权为什么必须区分？
- 什么时候需要 Multi-Agent？
- Supervisor、Router 和独立 Agent 有什么取舍？
- 多 Agent 如何共享状态、处理失败和控制成本？

### 评测与生产工程
- 如何定义 Agent 的任务成功率？
- 如何建立可重复的评测集？
- 如何追踪一次 Agent 执行？
- 如何防范 Prompt Injection？
- 如何保证团队权限隔离？
- 如何处理幂等性、重复执行、超时和重试？
- 如何控制 Token 成本和延迟？

## 每节面试练习要求

每节 3–5 道题，至少覆盖：
1. 一道基础原理题。
2. 一道机制或代码执行题。
3. 一道比较/设计题。
4. 视主题增加一道故障排查或安全题。

参考答案需说明原理、适用场景、取舍和常见误区。重要问题可追加追问与项目化答案。

### MCP 接入 Agent 与订阅
- MCP Tool 如何转换为模型工具定义？谁执行调用，谁校验权限？
- 为什么发现能力、认证、授权和审批不能互相替代？
- `listChanged`、`subscribe`、订阅确认、真实通知有何区别？如何刷新缓存和处理断线？
