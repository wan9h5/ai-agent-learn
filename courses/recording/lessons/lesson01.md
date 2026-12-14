# 第 1 节录制大纲：直接调用模型 API 与 LangChain 的区别

课程编号：S1-01
建议录制时长：约 35–50 分钟，可根据实际讲解深度调整。
对应学习讲义：[S1-01 完整课程](../../week-01/s1-01-model-api-and-langchain.md)
对应代码项目：[projects/database-agent](../../../projects/database-agent/)

## 一、课程目标

本节不是教观众手写 HTTP 请求，而是让观众能读懂一次模型调用的完整代码，理解直接 HTTP 与 LangChain 两种实现的差异。

完成本节后，观众应能：

- 从 CLI 入口追踪一次模型调用的完整链路。
- 解释模型配置、消息构建、请求发送、响应解析分别由哪个模块负责。
- 区分 HTTP 响应 JSON、LangChain AIMessage 和最终文本。
- 解释为什么需要超时、配置校验、空输入检查和响应校验。
- 说明 LangChain 增加了什么抽象，以及它没有替应用完成什么工作。

## 二、录制前准备

### 需要打开的代码

按讲解顺序准备 IDE 标签页：

1. `projects/database-agent/app/config.py`
2. `projects/database-agent/app/messages.py`
3. `projects/database-agent/app/direct_api.py`
4. `projects/database-agent/app/langchain_api.py`
5. `projects/database-agent/app/cli.py`
6. `projects/database-agent/tests/test_model_calls.py`

建议先展示项目目录和这几个文件的关系，不需要先介绍一个具体业务问题。

### 终端准备

工作目录：`projects/database-agent`

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m app.cli --backend direct
.\.venv\Scripts\python.exe -m app.cli --backend langchain
~~~

第一条是离线测试；后两条会调用真实模型服务，可能产生费用。录制前确认本地 .env 已配置，不展示 API Key。真实模型调用失败时，不要伪造成功画面，应展示错误排查或使用已经验证过的录制结果并明确说明。

## 三、视频结构与讲解顺序

### 片段 1：本节代码和整体结构（约 3–5 分钟）

**屏幕展示：** 项目目录及六个代码文件。

**讲解要点：**

- 本节只完成模型接入，不是完整 Agent。
- 同一业务输入有两条模型调用路径：直接 HTTP 和 LangChain。
- 配置、消息、调用实现、命令行入口分开，是为了让职责清楚、减少重复。
- 先给出整体执行链路：

~~~text
CLI main()
  |
  +--> load_dotenv()
  |
  +--> Settings.from_env()
  |
  +--> 选择 direct_api.ask / langchain_api.ask
  |
  +--> 创建 httpx.Client
  |
  +--> 构建 messages
  |
  +--> 发送模型请求
  |
  +--> 解析并校验文本
  |
  +--> 输出结果
~~~

强调：两种后端共享配置、消息构建和 CLI 错误处理，只替换“如何调用模型”。

### 片段 2：config.py——配置为什么要独立管理（约 5–7 分钟）

**先展示完整的 Settings 类和 from_env()，再逐段讲解。**

重点代码：

- `dataclass(frozen=True)`：配置对象创建后不可随意修改，减少运行过程中配置被意外改变。
- `api_key: str = field(repr=False)`：密钥不出现在默认对象 repr 中，降低意外打印泄露的风险；这不是完整的密钥安全机制。
- `model`、`base_url`、`timeout`、`max_completion_tokens`：模型调用所需的配置集中管理。
- `os.getenv()`：从进程环境读取配置；密钥不硬编码进源码。
- `strip()`：清除配置值首尾空白。
- `urlsplit()`：解析 Base URL，检查协议、主机、凭据、查询参数和路径。
- `float()` / `int()`：将环境变量转换成正确类型。
- `math.isfinite()`：拒绝 NaN 和无穷大等非有限数值。
- `return cls(...)`：只有配置全部通过校验，才创建 Settings。

**必须讲清的设计原因：**

1. 为什么模型地址、模型 ID、密钥和超时不能散落在业务函数里。
2. 为什么环境变量读取后仍然要校验。
3. 为什么 Base URL 应是 API 基础地址，而不是已经拼接好的具体 endpoint。
4. 为什么密钥不应该写入 Git，也不应该通过日志打印。
5. 配置校验只能检查配置形式和基本合理性，不能证明密钥真实有效或账号有模型权限。

### 片段 3：messages.py——模型输入如何组织（约 4–5 分钟）

**展示完整文件：** SYSTEM_PROMPT、DEFAULT_QUESTION、build_messages()、require_text()。

讲解顺序：

1. `SYSTEM_PROMPT`：应用提供的行为指令。
2. `DEFAULT_QUESTION`：CLI 默认输入。
3. `build_messages(question)`：检查输入是否为空白，再生成 system/user 两条消息。
4. `role`：标记消息角色；`content` 是对应内容。
5. `require_text(content)`：要求本节的输出是非空普通文本。

**必须讲清：**

- 为什么系统指令和用户输入分开，而不是拼成一个没有角色区分的字符串。
- 为什么两种调用实现复用同一个 build_messages()，保证对比公平。
- 为什么在发送网络请求之前就拒绝空问题。
- 为什么本节只接受字符串：工具调用和多模态消息会在后续课程扩展。
- 这段 System Prompt 不能代替数据库权限；当前项目并没有连接数据库。

### 片段 4：direct_api.py——直接 HTTP 调用（约 7–9 分钟）

**先展示完整 ask() 函数，再从上到下拆解。**

讲解顺序：

1. 函数参数：Settings、question、httpx.Client。
2. `client.post()`：发起 POST 请求。
3. URL：Base URL 与 `/chat/completions` endpoint 拼接。
4. `Authorization: Bearer ...`：认证信息放在 HTTP Header，不放入模型消息。
5. `json`：请求体包含 model、messages、max_completion_tokens。
6. `timeout`：限制网络请求等待时间。
7. `raise_for_status()`：HTTP 4xx/5xx 转成异常。
8. `response.json()`：解析服务端 JSON。
9. `choices[0].message.content`：读取第一条候选回答的正文。
10. `finish_reason == "length"`：识别输出因长度预算被截断的情况。
11. 异常捕获：处理响应结构缺字段、索引越界或类型不符。
12. `require_text()`：最终检查正文非空。

**必须讲清：**

- HTTP 请求成功和模型回答正确是两个不同层次。
- HTTP 响应整体是 JSON，JSON 里面的 message.content 才是模型正文。
- `raise_for_status()` 处理 HTTP 状态，不负责验证回答内容。
- `response.json()` 只负责 JSON 解码，不代表业务数据有效。
- 为什么要识别截断，不能把半截内容当成完整答案。
- 直接 HTTP 的优点是请求和响应完全可见；代价是应用需要自己维护协议字段和错误处理。

### 片段 5：langchain_api.py——LangChain 调用（约 6–8 分钟）

**先展示 create_model() 和 ask() 两个完整函数。**

讲解顺序：

1. `ChatOpenAI`：LangChain 的聊天模型集成类。
2. `create_model(settings, client)`：将 Settings 转换为模型客户端配置。
3. `model`、`api_key`、`base_url`：告诉集成类使用哪个模型服务。
4. `timeout`：请求超时配置。
5. `max_retries=0`：关闭 SDK 隐式重试，使本节请求次数和错误路径更容易观察；后续可靠调用课程再统一设计重试。
6. `max_completion_tokens`：生成预算。
7. `use_responses_api=False`：本课明确使用 Chat Completions 路径，便于和直接 HTTP 对照。
8. `http_client=client`：复用外部创建的 HTTP Client。
9. `llm.invoke(messages)`：真正发出模型调用。
10. `AIMessage.content`：从 LangChain 消息对象读取正文。
11. `response_metadata`：检查 finish_reason。
12. `require_text()`：复用相同的输出校验。

**必须讲清：**

- ChatOpenAI 对应用提供统一的对象和调用接口，底层仍然要发 HTTP 请求。
- `invoke()` 是 LangChain 的调用抽象，不意味着模型在本地运行。
- AIMessage 是框架对象，和原始 HTTP JSON 不是同一个层次。
- LangChain 让后续组合 Prompt、Tool、RAG 更方便，但不会自动替应用实现 Agent、数据库访问或权限控制。
- 直接 HTTP 与 LangChain 两条路径使用相同消息和配置，便于比较。

### 片段 6：cli.py——把模块连接起来（约 5–7 分钟）

**展示 main() 完整函数。**

讲解顺序：

1. argparse 定义 `--backend` 和 `--question`。
2. `load_dotenv(..., override=False)`：加载项目 .env，系统环境变量优先。
3. `Settings.from_env()`：统一校验配置。
4. 根据 backend 选择 direct_api.ask 或 langchain_api.ask。
5. `with httpx.Client(...)`：在本次命令生命周期内创建并关闭 HTTP Client。
6. 调用所选 ask()，接收统一的字符串返回值。
7. HTTP 状态异常映射为状态码和排查提示。
8. Timeout 与连接异常分别处理。
9. ValueError 统一处理配置、输入和响应错误。
10. 成功后输出后端、模型 ID 和回答。
11. `if __name__ == "__main__"`：模块作为命令运行时进入 main。

**必须讲清：**

- CLI 是应用入口，不应该承担底层 HTTP 请求细节。
- 为什么两种实现可以在同一个位置切换。
- 为什么使用 with 管理 Client 生命周期。
- 为什么异常要分类型处理，而不是全部吞掉。
- 为什么不能在错误信息里打印 API Key 或完整敏感请求头。

### 片段 7：测试代码——如何验证这两种实现（约 5–7 分钟）

**展示：** `tests/test_model_calls.py`。

重点讲解：

- `httpx.MockTransport`：替换 HTTP 传输边界，让测试不依赖真实模型服务。
- `test_real_request_contract`：验证 URL、Method、Authorization、model、messages 和 Token 参数。
- `test_empty_or_truncated_response`：验证空正文、空内容和截断响应。
- `test_blank_input_never_calls_api`：验证空输入不会发请求。
- 认证失败与限流测试：验证异常传播和不会自动重复请求。
- Timeout 测试：验证超时能够被识别。
- 配置测试：验证缺失密钥和无效配置。

**必须讲清：**

- Mock 测试证明的是程序如何构造请求、处理固定响应，不证明真实服务可用。
- 真实模型联调证明当前配置可以连通服务，但不能替代自动化回归测试。
- 测试通过不代表生成内容语义正确。
- 为什么测试要检查请求契约，而不只检查函数有没有返回字符串。

### 片段 8：两种方式对比与本节总结（约 3–5 分钟）

对照表：

| 比较点 | 直接 HTTP | LangChain |
|---|---|---|
| 请求构造 | 自己组织 URL、Header、JSON | 集成类根据消息和配置组织请求 |
| 调用入口 | HTTPX client.post | model.invoke |
| 响应读取 | 解析 JSON 字段 | 读取 AIMessage |
| 抽象层 | 较低，细节显式 | 较高，便于组合组件 |
| 错误处理 | 应用自己处理 HTTP 异常 | 处理集成层和底层服务异常 |
| 扩展方式 | 自己实现协议与组合 | 可复用 LangChain 的 Prompt、Tool、Retriever 等组件 |

总结必须落到以下结论：

1. 两种方式最终都是通过网络请求远程模型服务。
2. LangChain 不是模型，也不会自动让模型具备 Agent 能力。
3. 模型配置、消息构建、调用实现和 CLI 入口应保持职责分离。
4. HTTP 200、JSON 解析成功、正文非空和答案正确是不同层次的判断。
5. 当前代码只完成单次模型调用，没有多轮记忆、Tool Calling、RAG 或数据库执行能力。

## 四、运行演示与命令

在 `projects/database-agent` 目录执行：

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m app.cli --backend direct
.\.venv\Scripts\python.exe -m app.cli --backend langchain
.\.venv\Scripts\python.exe -m app.cli --backend langchain --question "解释一下 ChatOpenAI 的 invoke 方法"
~~~

录制注意：

- 先展示 pytest 的离线结果。
- 再分别展示两种后端调用。
- 不要求两个模型回答逐字相同。
- 不展示 .env 内容和真实密钥。
- 若真实 API 暂时不可用，明确说明，不把 Mock 响应伪装成真实模型输出。

## 五、观众需要带走的理解

看完本节，观众应该能不依赖逐行手写，回答：

1. 从 CLI 启动到模型返回，实际经过了哪些模块？
2. Settings 为什么要集中管理并校验？
3. System/User Message 为什么分开？
4. 直接 HTTP 和 LangChain 的调用差别在哪里？
5. AIMessage 与 HTTP JSON 的区别是什么？
6. 为什么需要超时、响应校验和异常分类？
7. MockTransport 测试能证明什么，不能证明什么？
8. 当前项目为什么还不能称为完整 Agent？

## 六、与下一节衔接

下一节 S1-02 将继续沿用本节的模型调用基础，讲解 Message、Prompt、Token 和上下文窗口，并在项目中实现多轮对话历史管理。

本节只完成单次请求；下一节将明确展示：模型不会因为复用了同一个客户端就自动记住上一轮内容，历史消息需要由应用按设计传递。
