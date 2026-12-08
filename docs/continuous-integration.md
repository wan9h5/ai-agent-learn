# GitHub Actions 自动测试

项目使用 GitHub Actions 为 Database Agent 运行自动化回归测试。

## 触发时机

- 向 main 分支推送代码（push）。
- 创建或更新目标分支为 main 的 Pull Request。
- 在 GitHub Actions 页面手动执行（workflow_dispatch）。

## 自动执行的检查

工作流位于 .github/workflows/python-ci.yml，运行环境为 Ubuntu + Python 3.12。

1. 安装 projects/database-agent/requirements.in 中声明的依赖。
2. 执行 python -m pip check，检查依赖是否存在冲突。
3. 执行 python -m compileall -q app tests，检查 Python 文件语法。
4. 执行 python -m pytest -q，运行 Database Agent 全部离线测试。

测试不需要模型 API Key，也不会调用聊天模型或硅基流动 Embedding API。模型调用测试使用 MockTransport / FakeModel / FakeEmbeddings，避免在 CI 中产生费用或依赖外部服务。

## 本地复现

在 Windows PowerShell 中：

~~~powershell
cd projects/database-agent
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.in
python -m pip check
python -m compileall -q app tests
python -m pytest -q
~~~

## 查看执行结果

打开仓库 GitHub 页面，进入 Actions -> Python CI。每次 push 或 Pull Request 都会生成一次运行记录：

- 绿色勾号：工作流全部步骤通过。
- 红色叉号：至少一个步骤失败，展开对应步骤查看错误日志。
- 黄色状态：工作流仍在运行或等待执行。

CI 通过只表示当前自动化测试通过，不代表真实模型服务、Embedding 服务或生产环境已经完成联调。


## 首次自动运行记录

- 日期：2026-12-08
- Python：3.12
- 结果：**183 passed，4 warnings**
- pip check：通过
- compileall：通过
- 真实模型 / Embedding API：未调用；CI 使用离线测试替身。
- 运行详情：[Python CI #11](https://github.com/wan9h5/ai-agent-learn/actions/runs/48041399868)
