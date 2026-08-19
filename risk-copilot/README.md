# Risk Copilot v0.4 Local Demo

本目录包含 Risk Copilot 的全部应用代码。v0.4 是一个**本机、合成数据、外部 LLM 关闭**的三 Agent 风控研发工作台。

## 已实现

- 固定种子的合成消费信贷演示库，所有记录都标记为合成数据。
- 有限中文意图的确定性 Demo Planner；未知或模糊输入安全失败。
- 强类型 QueryPlan、服务端 Schema 白名单和参数化 SQL 编译。
- SQL 与数据范围预览、短时单次批准、防篡改和防重放。
- SQLite 只读 URI、`query_only`、authorizer、超时、最大行数和响应大小限制。
- 默认且不可由客户端关闭的字段脱敏。
- 不记录结果行或凭据的 HMAC 链式审计，以及独立封存的审计头。
- Data Agent 结果图表、可排序结果表和安全审计验证。
- Analytics Agent 两个版本化模板：资产质量监控与 A/B 统计方法演示。
- Model Agent 受控流程：七项门禁、固定 WOE、LR、Train/Validation/OOT、AUC/KS/PSI、阈值情景和带哈希 JSON 草稿。
- 数据中心：来源哈希、质量概览、分布、字段等级与脱敏预览。
- 治理中心：真实能力矩阵、运行配置与不含敏感正文的审计事件。

## 仍未实现

- 生产数据库、任意原始 SQL、在线 LLM、API Key 保存、文件上传。
- 多用户 RBAC、远程部署、外部不可抵赖审计、真实 A/B 随机实验。
- AutoML、树模型、独立模型验证、人工签署、生产评分卡或策略上线。

这里通过的测试只能证明当前代码在本地合成场景中的行为，不能证明生产安全或业务效果。

## 目录

```text
backend/app/       FastAPI、计划编译、只读执行、批准、脱敏和审计
backend/tests/     单元、接口和安全 Bad Case
frontend/src/      React + TypeScript 工作台
runtime/           本地生成的数据、审计和密钥（不进入 Git）
```

## 环境要求

- Python 3.11+
- Node.js 20+
- pnpm 9+

## 本地运行

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
pnpm --dir frontend install
pnpm --dir frontend build
.venv/bin/python -m backend.run
```

浏览器访问 `http://127.0.0.1:8000`。后端只监听回环地址；未配置服务令牌时，业务 API 也只接受回环客户端。

前端独立开发：

```bash
pnpm --dir frontend dev
```

## 验证

```bash
make check
```

该命令依次执行 Ruff、Python 编译、Pytest 覆盖率、前端 TypeScript 检查和生产构建。

联网检查当前依赖的已知漏洞：

```bash
make audit
```

## 安全配置

参考 `.env.example`。如果要允许非回环访问，必须配置至少 24 字符的 `RISK_COPILOT_API_TOKEN`，并由反向代理提供 TLS。当前版本不应暴露到公网。

本地运行时会在 `runtime/secrets/audit_hmac.key` 生成 32 字节审计密钥，文件权限为 `0600`，整个 `runtime/` 被 Git 忽略。团队或生产环境应改用部署平台的 Secret Manager，并另行完成威胁建模。

当前版本只支持单个服务进程。审计链用于发现本地日志的常规篡改或截断，不是外部不可抵赖账本，也不能抵御拥有同一系统账户和密钥权限的攻击者。

## 演示问题

- `查询 2025-01-01 到 2025-03-31 各渠道申请量和两年严重逾期率`
- `查询 2025-04-01 到 2025-06-30 各利率分层申请量`
- `查询 2025-01-01 到 2025-12-31 24%利率客群按产品类型的申请量和平均月收入`
