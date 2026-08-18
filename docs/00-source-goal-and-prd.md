这个是我想新做的项目 你在文件夹中 用 git 初始化 然后看一下需求文档 全面评审一下 看有哪些问题 有的话改进优化 写到新的 md 文档  然后创建一个子文件夹  专门放代码  然后就开始写代码 代码都放到里面   一定要优质  有质量 考虑到数据安全问题  你是特专业的文件链接可能有问题，我直接把完整 PRD 贴出来，你可以复制保存。

---

# 风控智能工作台（Risk Copilot）— 产品需求文档（PRD）

> 版本：v1.0  
> 作者：白雪峰  
> 日期：2026-08-19  
> 状态：MVP 开发阶段

---

## 一、产品概述

### 1.1 背景

风控团队日常工作中存在三个核心角色，各自面临大量重复性、低效的劳动：

| 角色 | 核心痛点 | 典型场景 |
|---|---|---|
| **数据开发/提取岗** | 业务需求描述模糊，SQL反复修改；固定口径报表重复制作 | "帮我看一下最近逾期情况" → 反复确认口径 → 改SQL → 再改 |
| **策略分析师** | 80%时间消耗在 Excel 透视表、做图、写 PPT；分析套路固定但每次都手动执行 | 客群分层 → 指标对比 → 归因 → 建议，手动操作耗时数小时 |
| **模型开发工程师** | 特征工程重复劳动（IV、WOE）、调参试验耗时长、评估报告手动画图 | 每次建模都要重新跑一遍 IV → WOE → 训练 → 评估 → 出图 |

### 1.2 产品定位

**风控智能工作台（Risk Copilot）** 是为风控团队三个核心角色分别打造的 AI Copilot 工作台。以 Web 页面为主操作界面，支持多端访问。通过自然语言交互，将每个角色的高频重复工作自动化，策略迭代周期从"数天"压缩到"分钟级"。

### 1.3 核心原则

1. **数据安全优先**：所有数据操作在本地/用户私有环境完成，敏感数据不出域
2. **配置自主可控**：数据库连接、LLM API Key 等核心配置由用户自行管理，产品方零接触
3. **角色隔离**：三个 Agent 独立入口，功能边界清晰，避免越权操作
4. **可验证**：所有 Agent 输出可追溯、可复核、可导出

---

## 二、目标用户与使用场景

### 2.1 用户画像

| 角色 | 技能背景 | 核心诉求 | 使用频率 |
|---|---|---|---|
| 数据提取岗 | SQL、ETL、数据仓库 | 快速准确响应业务取数需求，减少反复沟通 | 每日多次 |
| 策略分析师 | 统计学、业务理解、Excel | 自动化分析套路，聚焦策略决策而非数据处理 | 每周数次 |
| 模型工程师 | 机器学习、Python/R | 加速特征工程到模型部署的全流程 | 每月数次（建模周期） |

### 2.2 典型使用场景

**场景一：数据提取（Data Agent）**
> 策略分析师需要"近3个月各渠道新客审批通过率和首逾率，按利率分层"。传统流程：提需求给数据团队 → 等半天 → 发现口径不对 → 再改 → 再等。使用 Data Agent：自然语言输入 → Agent 自动澄清口径 → 生成 SQL → 执行 → 返回结果 + 可视化。全程 5 分钟。

**场景二：策略诊断（Analytics Agent）**
> 发现某客群逾期率异常升高，需要快速定位原因。传统流程：手动 SQL 取数 → Excel 做透视表 → 逐个维度下钻 → 手动做图 → 写报告。使用 Analytics Agent：输入"分析 24% 利率客群近 3 个月资产质量变化" → Agent 自动取数 → 多维下钻分析 → 生成带图表和结论的诊断报告。全程 10 分钟。

**场景三：模型开发（Model Agent）**
> 需要针对新客群快速训练一个评分卡模型。传统流程：手动做特征工程（IV 计算、WOE 编码）→ 调参训练 → 手动评估（KS、AUC、ROC）→ 手动生成评分卡 → 手动写规则配置。使用 Model Agent：上传数据 → 选择算法 → Agent 自动完成特征工程 → 训练 → 评估 → 生成评分卡 + 导出规则 JSON。全程 15 分钟。

---

## 三、系统架构

### 3.1 整体架构

```css
┌─────────────────────────────────────────────────────────────┐
│                     客户端层（多端）                          │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐     │
│  │  Web 主站 │  │ 桌面端   │  │ 移动端H5 │  │ 浏览器插件│     │
│  │ (React)  │  │ (Electron)│  │ (响应式) │  │ (可选)   │     │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘     │
└───────┼────────────┼────────────┼────────────┼─────────────┘
        │            │            │            │
        └────────────┴────────────┴────────────┘
                              │
                              ▼ HTTPS/WSS
┌─────────────────────────────────────────────────────────────┐
│                     应用服务层（本地/私有部署）                │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              API Gateway / 路由层                      │   │
│  │         (认证鉴权 → 意图路由 → 限流日志)              │   │
│  └─────────────────────────────────────────────────────┘   │
│                              │                             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐   │
│  │  Data Agent │  │ Analytics   │  │   Model Agent   │   │
│  │  数据提取服务 │  │ 策略分析服务 │  │   模型开发服务   │   │
│  └──────┬──────┘  └──────┬──────┘  └────────┬────────┘   │
│         │                │                  │              │
│  ┌──────┴────────┐ ┌────┴────────┐  ┌──────┴────────┐    │
│  │  Text-to-SQL   │ │ 统计分析引擎 │  │  AutoML 引擎  │    │
│  │  Schema 管理   │ │ 可视化生成  │  │  特征工程     │    │
│  │  结果解读      │ │ 报告生成    │  │  模型训练     │    │
│  └────────────────┘ └─────────────┘  └───────────────┘    │
│                                                            │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              共享基础设施层                           │   │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐  │   │
│  │  │ 会话管理  │ │ 配置中心  │ │ 审计日志  │ │ 缓存层 │  │   │
│  │  │ (Memory) │ │ (Config) │ │ (Audit)  │ │(Redis) │  │   │
│  │  └──────────┘ └──────────┘ └──────────┘ └────────┘  │   │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
┌──────────────┐   ┌────────────────┐   ┌──────────────────┐
│   用户私有    │   │   用户私有      │   │   第三方服务      │
│   数据库      │   │   文件存储      │   │   (LLM API)      │
│ (MySQL/PG/   │   │ (本地磁盘/MinIO)│   │ (Claude/OpenAI/  │
│  SQLite/...) │   │                │   │  自托管模型)      │
└──────────────┘   └────────────────┘   └──────────────────┘
```

### 3.2 部署模式

**MVP 阶段：本地私有化部署**
- 服务端部署在本地机器或用户私有服务器
- 数据库连接用户自有数据库（或本地 SQLite + 公开数据集）
- LLM 调用用户自行配置的 API Key，请求直接发往第三方 LLM 服务商
- 所有数据（查询结果、分析报告、模型文件）本地存储，不出域

**未来扩展：团队私有部署**
- 支持 Docker 一键部署到私有服务器
- 支持多用户权限管理（RBAC）
- 支持审计日志集中存储

---

## 四、数据安全设计（核心章节）

### 4.1 安全原则

风控数据属于企业最高敏感等级，产品设计必须遵循以下原则：

| 原则 | 说明 | 实现方式 |
|---|---|---|
| **数据不出域** | 原始数据、查询结果、分析结论、模型文件全部本地存储 | 服务端本地部署，无云端同步 |
| **配置零接触** | 数据库密码、API Key 等产品方不可见 | 本地加密存储，仅用户可见 |
| **最小权限** | 每个 Agent 仅操作其必要的数据范围 | 通过数据库账号权限控制 |
| **全程审计** | 所有数据操作留痕，可追溯 | 本地审计日志 |
| **敏感信息脱敏** | 输出展示时自动脱敏敏感字段 | 配置脱敏规则引擎 |

### 4.2 数据库连接安全

**配置方式**：
- 数据库连接信息（类型、Host、Port、用户名、密码）由用户在 Web 界面配置
- 密码输入框使用掩码（••••），支持"显示/隐藏"切换
- 配置保存时，密码使用 **AES-256-GCM** 加密存储在本地配置文件/数据库中
- 加密密钥由系统自动生成并存储在系统密钥链（Keychain）中，用户不可见

**连接策略**：
- 支持只读账号：强烈建议用户配置只读数据库账号给 Data Agent，避免误操作
- 连接池管理：每个 Agent 独立连接池，超时自动断开
- SQL 注入防护：所有生成的 SQL 经过参数化校验，禁止 DROP/DELETE/UPDATE/INSERT 等 DML/DDL（除非用户显式开启）

### 4.3 LLM API Key 安全

**配置方式**：
- LLM Provider（OpenAI / Claude / 自托管）和 API Key 由用户自行配置
- API Key 同样使用 AES-256-GCM 本地加密存储
- 支持多 Key 管理：可配置主 Key 和备用 Key，自动切换

**数据流向**：
- 发送到 LLM 的数据仅包含**元数据**（Schema 描述、字段名、统计摘要）
- **原始数据行**绝不发送至 LLM
- 用户可在配置中开启"增强模式"（发送更多上下文），但默认关闭

### 4.4 数据脱敏

**自动脱敏规则**：

| 字段类型 | 脱敏方式 | 示例 |
|---|---|---|
| 姓名 | 保留姓，名用 * 替代 | 张** |
| 手机号 | 中间 4 位隐藏 | 138****8888 |
| 身份证号 | 保留前 3 后 4 | 110***********1234 |
| 银行卡号 | 保留前 6 后 4 | 622202************1234 |
| 地址 | 保留到区/县，后面隐藏 | 北京市朝阳区*** |
| 邮箱 | 保留前缀首字母和域名 | a***@example.com |

**脱敏控制**：
- 全局开关：用户可在配置中关闭脱敏（仅限管理员）
- 字段级配置：支持自定义哪些字段需要脱敏
- 导出控制：导出文件默认带脱敏，可配置是否导出明文

### 4.5 审计日志

**记录内容**：
- 用户操作（登录、配置修改、Agent 调用）
- 数据查询（SQL 语句、返回行数、执行时间）
- 模型训练（数据集、算法、参数、评估指标）
- 导出行为（导出内容摘要、导出时间）

**存储方式**：
- 本地 SQLite 存储，保留 90 天（可配置）
- 支持导出审计报告（CSV/JSON）

---

## 五、配置系统（用户自主配置）

### 5.1 系统配置中心

Web 界面提供「系统设置」页面，所有敏感配置由用户自行管理：

#### 5.1.1 数据库连接配置

```yaml
# 配置项示例
database_connections:
  - name: "生产风控库（只读）"
    type: "postgresql"        # 支持: mysql, postgresql, sqlite, sqlserver, oracle
    host: "10.0.1.100"
    port: 5432
    database: "risk_db"
    username: "risk_readonly"
    password: "[加密存储]"
    ssl_mode: "require"         # disable, allow, prefer, require, verify-ca, verify-full
    connection_timeout: 30
    query_timeout: 60
    max_rows: 10000           # 单次查询最大返回行数，防止拖库
    readonly: true            # 标记为只读，Agent 拒绝生成写入型 SQL
    
  - name: "本地测试库"
    type: "sqlite"
    path: "/data/risk_sample.db"
    readonly: false
```

**功能说明**：
- 支持多数据库连接，Agent 可选择使用哪个连接
- 连接测试：保存前可点击"测试连接"验证
- 默认连接：可设置某个连接为默认
- 只读标记：标记为只读的连接，Agent 拒绝生成 INSERT/UPDATE/DELETE/DROP 等语句

#### 5.1.2 LLM 配置

```yaml
llm_providers:
  - name: "Claude-主力"
    provider: "anthropic"     # 支持: anthropic, openai, azure_openai, local
    model: "claude-3-5-sonnet-20241022"
    api_key: "[加密存储]"
    api_base: "https://api.anthropic.com"  # 支持自定义 Base URL（代理/私有化部署）
    max_tokens: 4096
    temperature: 0.2          # 风控场景需要确定性，温度调低
    timeout: 60
    
  - name: "GPT-4-备用"
    provider: "openai"
    model: "gpt-4o"
    api_key: "[加密存储]"
    api_base: "https://api.openai.com"
    max_tokens: 4096
    temperature: 0.2
    
  - name: "本地模型"
    provider: "local"
    model: "qwen2-72b"
    api_base: "http://localhost:8000/v1"     # vLLM / Ollama 等本地服务
    api_key: "not-needed"
```

**功能说明**：
- 支持多 Provider 配置，可设置主/备自动切换
- 支持自定义 API Base URL（用于代理或私有化部署）
- 支持本地模型（vLLM、Ollama、Xinference 等）
- Token 用量统计：记录每次调用的 Input/Output Token 和预估成本

#### 5.1.3 安全与脱敏配置

```yaml
security:
  data_masking:
    enabled: true
    default_rules:
      - field_pattern: "name|user_name|customer_name"
        method: "mask_name"
      - field_pattern: "phone|mobile|tel"
        method: "mask_phone"
      - field_pattern: "id_card|idcard|identity"
        method: "mask_idcard"
      - field_pattern: "card_no|bank_card|account"
        method: "mask_bankcard"
    custom_rules:
      - field_name: "internal_id"
        method: "hash_sha256"    # 自定义：哈希处理
        
  audit_log:
    enabled: true
    retention_days: 90
    
  sql_guard:
    enabled: true
    forbidden_keywords:         # SQL 守卫，禁止的关键字
      - "DROP"
      - "DELETE"
      - "TRUNCATE"
      - "ALTER"
      - "GRANT"
    allowed_for_readonly:       # 只读连接只允许这些开头
      - "SELECT"
      - "WITH"
      - "SHOW"
      - "EXPLAIN"
```

### 5.2 配置存储

- 所有配置存储在本地 `config/` 目录下的 YAML/JSON 文件中
- 敏感字段（密码、API Key）使用 AES-256-GCM 加密
- 支持配置导出/导入（导出时敏感字段脱敏）
- 支持环境变量覆盖（便于 Docker 部署）

---

## 六、Agent 功能详细设计

### 6.1 Data Agent（数据提取助手）

#### 6.1.1 功能清单

| 功能 ID | 功能名称 | 说明 | 优先级 |
|---|---|---|---|
| D-01 | 自然语言转 SQL | 用户用自然语言描述需求，Agent 生成可执行 SQL | P0 |
| D-02 | 口径智能澄清 | 需求模糊时，Agent 自动反问确认 | P0 |
| D-03 | 多轮对话修改 | 支持"再加一列""换个维度"等追问 | P0 |
| D-04 | Schema 自动发现 | 自动读取数据库表结构，用于 SQL 生成 | P0 |
| D-05 | 结果可视化 | 自动判断图表类型（趋势→折线、对比→柱状、占比→饼图） | P1 |
| D-06 | 报表定时任务 | 保存查询为定时报表，自动生成并推送 | P2 |
| D-07 | SQL 纠错 | 粘贴报错 SQL，Agent 诊断并修复 | P1 |

#### 6.1.2 交互流程

```scss
用户输入自然语言需求
        │
        ▼
┌───────────────┐
│ 意图识别：数据查询 │
└───────────────┘
        │
        ▼
┌───────────────┐     是      ┌───────────────┐
│ 需求是否完整？  │ ──否────→ │ 口径澄清反问   │
└───────────────┘            │ （M1还是M3？   │
        │ 是                │  自然月还是放款月？）│
        ▼                  └───────────────┘
┌───────────────┐                  │
│ 提取实体       │                  │
│ (时间/客群/指标)│                  │
└───────────────┘                  │
        │                          │
        ▼                          │
┌───────────────┐                  │
│ 匹配 Schema   │                  │
│ (表/字段/关系) │                  │
└───────────────┘                  │
        │                          │
        ▼                          │
┌───────────────┐                  │
│ 生成 SQL      │                  │
│ (参数化/防注入)│                  │
└───────────────┘                  │
        │                          │
        ▼                          │
┌───────────────┐                  │
│ SQL 守卫检查   │                  │
│ (只读/关键字)  │                  │
└───────────────┘                  │
        │                          │
        ▼                          │
┌───────────────┐                  │
│ 执行查询       │                  │
│ (超时/行数限制)│                  │
└───────────────┘                  │
        │                          │
        ▼                          │
┌───────────────┐                  │
│ 结果脱敏       │                  │
│ (按配置规则)   │                  │
└───────────────┘                  │
        │                          │
        ▼                          │
┌───────────────┐                  │
│ 结果解读 + 可视化│                 │
│ (文字摘要+图表) │                 │
└───────────────┘                  │
        │                          │
        ▼                          │
   返回给用户 ◄────────────────────┘
```

#### 6.1.3 Prompt 设计要点（System Prompt）

```markdown
你是一位资深风控数据开发工程师，擅长将业务需求转化为精确的 SQL 查询。

工作原则：
1. 安全优先：只生成 SELECT 查询，绝不生成 DROP/DELETE/UPDATE/INSERT/ALTER/TRUNCATE
2. 口径严谨：遇到模糊需求必须反问确认，不可猜测
3. 性能意识：避免 SELECT *，必须带 LIMIT（默认 1000，用户要求除外）
4. 注释清晰：生成的 SQL 必须带中文注释说明每段逻辑

数据库 Schema：
{schema_description}  # 动态注入当前连接的表结构

当前连接：{connection_name}（{readonly_status}）
```

### 6.2 Analytics Agent（策略分析助手）

#### 6.2.1 功能清单

| 功能 ID | 功能名称 | 说明 | 优先级 |
|---|---|---|---|
| A-01 | 客群画像分析 | 自动计算指定客群的多维分布 | P0 |
| A-02 | 策略效果诊断 | 规则拦截率、误杀率、漏损率分析 | P0 |
| A-03 | A/B 测试分析 | 实验组/对照组显著性检验、置信区间 | P0 |
| A-04 | 策略衰减监控 | PSI、KS 值变化趋势、预警 | P1 |
| A-05 | 异常归因分析 | 指标突变时自动下钻定位原因 | P1 |
| A-06 | 一键报告生成 | 输出完整分析报告（Markdown/PDF） | P1 |

#### 6.2.2 分析模板（内置）

Agent 内置风控分析常用模板，用户可直接调用：

| 模板名称 | 输入参数 | 输出内容 |
|---|---|---|
| **新客质量分析** | 时间范围、渠道 | 各渠道审批通过率、首逾率、欺诈率对比 |
| **策略效果复盘** | 策略版本、时间范围 | 规则命中率、 lift 值、收益测算 |
| **A/B 实验报告** | 实验 ID、指标列表 | 显著性检验、样本量、功效分析 |
| **资产质量监控** | 时间范围、分层维度 | 逾期率、不良率、迁徙率趋势 |
| **客群下钻分析** | 目标客群、下钻维度 | 多维度交叉分析、定位异常子客群 |

#### 6.2.3 交互流程

```swift
用户输入分析需求（自然语言或选择模板）
        │
        ▼
┌───────────────┐
│ 意图识别：策略分析 │
│ 匹配分析模板     │
└───────────────┘
        │
        ▼
┌───────────────┐
│ 参数提取/确认   │
│ (时间/客群/维度) │
└───────────────┘
        │
        ▼
┌───────────────┐
│ 调用 Data Agent │
│ 获取分析所需数据 │
└───────────────┘
        │
        ▼
┌───────────────┐
│ 选择分析算法    │
│ (分组/交叉/回归/时序)│
└───────────────┘
        │
        ▼
┌───────────────┐
│ 执行统计分析    │
│ (Python pandas) │
└───────────────┘
        │
        ▼
┌───────────────┐
│ 生成洞察结论    │
│ (异常标注/归因/建议)│
└───────────────┘
        │
        ▼
┌───────────────┐
│ 生成可视化图表   │
│ (matplotlib/plotly)│
└───────────────┘
        │
        ▼
┌───────────────┐
│ 组装分析报告    │
│ (文字+图表+结论) │
└───────────────┘
        │
        ▼
   返回给用户（支持导出 PDF/PNG）
```

### 6.3 Model Agent（模型开发助手）

#### 6.3.1 功能清单

| 功能 ID | 功能名称 | 说明 | 优先级 |
|---|---|---|---|
| M-01 | 智能特征工程 | IV 计算、WOE 编码、缺失值处理、特征筛选 | P0 |
| M-02 | 自动模型训练 | 支持 LR（评分卡）、XGBoost、LightGBM | P0 |
| M-03 | 模型评估报告 | KS、AUC、PSI、混淆矩阵、ROC/PR 曲线、Lift 图 | P0 |
| M-04 | 评分卡生成 | 标准评分卡（基准分 + 特征分箱权重） | P0 |
| M-05 | 策略阈值推荐 | 基于模型分数分布，推荐多档阈值方案 | P1 |
| M-06 | 规则配置导出 | 导出决策引擎可执行的 JSON/规则表达式 | P1 |
| M-07 | 模型对比 | 多模型效果对比（KS/AUC/稳定性） | P2 |

#### 6.3.2 模型训练流程

```swift
用户上传数据集（或选择数据库表）
        │
        ▼
┌───────────────┐
│ 数据质量检查   │
│ (缺失率/异常值/分布)│
└───────────────┘
        │
        ▼
┌───────────────┐
│ 目标变量确认   │
│ (用户指定 Y 列) │
└───────────────┘
        │
        ▼
┌───────────────┐
│ 特征工程       │
│ ├─ IV 计算（自动）│
│ ├─ WOE 编码（自动）│
│ ├─ 缺失值填充    │
│ └─ 特征筛选（IV>0.02）│
└───────────────┘
        │
        ▼
┌───────────────┐
│ 用户选择算法   │
│ LR(评分卡) / XGB / LGB │
└───────────────┘
        │
        ▼
┌───────────────┐
│ 超参数调优     │
│ (Grid Search / 贝叶斯优化)│
└───────────────┘
        │
        ▼
┌───────────────┐
│ 模型训练       │
│ (Train/Val/Test 划分)│
└───────────────┘
        │
        ▼
┌───────────────┐
│ 模型评估       │
│ ├─ KS 值        │
│ ├─ AUC          │
│ ├─ PSI（跨时间稳定性）│
│ ├─ 混淆矩阵      │
│ ├─ ROC / PR 曲线 │
│ └─ Lift 图       │
└───────────────┘
        │
        ▼
┌───────────────┐
│ 生成评分卡（如 LR）│
│ 或特征重要性（如 XGB）│
└───────────────┘
        │
        ▼
┌───────────────┐
│ 策略阈值推荐   │
│ (保守/均衡/激进三档)│
└───────────────┘
        │
        ▼
┌───────────────┐
│ 导出模型文件   │
│ ├─ 模型文件 (.pkl/.joblib)│
│ ├─ 评分卡 Excel       │
│ └─ 决策引擎规则 JSON   │
└───────────────┘
        │
        ▼
   返回给用户（所有文件本地保存）
```

---

## 七、Web 界面设计（多端适配）

### 7.1 整体布局

```less
┌─────────────────────────────────────────────────────────┐
│  [Logo] 风控智能工作台    [Agent切换]  [设置]  [用户]     │  ← 顶部导航
├──────────┬──────────────────────────────────────────────┤
│          │                                              │
│  历史会话  │           对话主区域                          │
│  ├─ 会话1  │                                              │
│  ├─ 会话2  │    ┌─────────────────────────────┐          │
│  ├─ 会话3  │    │  Agent: 您好，我是 Data...   │          │
│  │        │    │  用户: 帮我查一下...          │          │
│  │        │    │  Agent: [SQL] [结果表格] [图] │          │
│  │        │    └─────────────────────────────┘          │
│  │        │                                              │
│  │        │    [输入框: 请输入需求...]  [发送]          │
│  │        │                                              │
├──────────┴──────────────────────────────────────────────┤
│  状态栏: 当前连接: 生产风控库(只读) | LLM: Claude-主力 |  │
└─────────────────────────────────────────────────────────┘
```

### 7.2 核心页面

| 页面 | 说明 |
|---|---|
| **工作台首页** | Agent 选择入口（Data / Analytics / Model），最近会话列表 |
| **对话页面** | 类似 ChatGPT 的对话界面，支持 Markdown、代码块、表格、图表渲染 |
| **结果查看页** | 查询结果表格（支持排序、筛选、分页）、图表展示 |
| **模型报告页** | 模型评估报告（KS/AUC/PSI 指标卡片 + 图表 + 详细表格） |
| **系统设置页** | 数据库连接配置、LLM 配置、安全与脱敏配置、审计日志查看 |
| **数据管理页** | 本地数据集上传（CSV/Excel）、Schema 查看、数据预览 |

### 7.3 多端适配策略

| 端 | 技术方案 | 适配策略 |
|---|---|---|
| **Web 主站** | React + Tailwind CSS | 桌面端完整功能，响应式布局 |
| **桌面端** | Electron 封装 Web 站 | 本地文件系统访问、系统托盘、离线提醒 |
| **移动端 H5** | 响应式 Web 适配 | 精简布局，聚焦对话和结果查看，隐藏复杂配置 |
| **平板** | 响应式 Web 适配 | 侧边栏可折叠，图表区域放大 |

---

## 八、数据 Schema 设计（基于 Give Me Some Credit）

### 8.1 主数据表

```sql
-- 主数据集：信贷申请与表现
CREATE TABLE loan_applications (
    id INTEGER PRIMARY KEY,
    
    -- 基础特征（用于建模）
    revolving_utilization REAL,     -- 信用卡额度使用率
    age INTEGER,                   -- 年龄
    number_of_time_30_59_days_past_due INTEGER,  -- 30-59天逾期次数
    debt_ratio REAL,               -- 负债比率
    monthly_income REAL,           -- 月收入
    number_of_open_credit_lines INTEGER,         --  open credit lines数量
    number_of_times_90_days_late INTEGER,          -- 90天逾期次数
    number_real_estate_loans INTEGER,              -- 房产贷款数量
    number_of_time_60_89_days_past_due INTEGER,    -- 60-89天逾期次数
    number_of_dependents INTEGER,                  -- 家属数量
    
    -- 目标变量
    serious_dlqin_2yrs INTEGER,    -- 是否严重逾期（0/1，建模目标）
    
    -- 业务标签（用于分析）
    application_date DATE,           -- 申请日期
    channel VARCHAR(50),             -- 申请渠道
    product_type VARCHAR(50),        -- 产品类型
    interest_rate_tier VARCHAR(20),  -- 利率分层（如: 12%/18%/24%）
    
    -- 衍生字段（预计算，用于加速查询）
    age_group VARCHAR(20),           -- 年龄分箱（22-30, 31-40...）
    income_group VARCHAR(20),        -- 收入分箱
    risk_score_original REAL,      -- 原始风险评分（如有）
    
    -- 元数据
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 索引（加速查询）
CREATE INDEX idx_application_date ON loan_applications(application_date);
CREATE INDEX idx_channel ON loan_applications(channel);
CREATE INDEX idx_interest_rate ON loan_applications(interest_rate_tier);
CREATE INDEX idx_age_group ON loan_applications(age_group);
CREATE INDEX idx_target ON loan_applications(serious_dlqin_2yrs);

-- 策略配置表（用于 Model Agent 导出规则）
CREATE TABLE strategy_rules (
    id INTEGER PRIMARY KEY,
    rule_name VARCHAR(100),
    rule_type VARCHAR(50),           -- 'scorecard_threshold', 'hard_rule', 'combo'
    rule_expression TEXT,            -- 规则表达式（JSON 或伪代码）
    threshold_min REAL,
    threshold_max REAL,
    action VARCHAR(50),              -- 'pass', 'reject', 'review', 'reduce_limit'
    expected_approval_rate REAL,
    expected_default_rate REAL,
    created_at TIMESTAMP,
    version INTEGER
);

-- 审计日志表
CREATE TABLE audit_logs (
    id INTEGER PRIMARY KEY,
    session_id VARCHAR(100),
    agent_type VARCHAR(50),          -- 'data', 'analytics', 'model'
    user_action VARCHAR(100),        -- 'query', 'analysis', 'train', 'export'
    request_summary TEXT,            -- 请求摘要（脱敏）
    sql_statement TEXT,              -- SQL 语句（如适用）
    rows_returned INTEGER,           -- 返回行数
    execution_time_ms INTEGER,       -- 执行时间
    llm_tokens_input INTEGER,        -- LLM Input Token
    llm_tokens_output INTEGER,       -- LLM Output Token
    status VARCHAR(20),              -- 'success', 'error', 'blocked'
    error_message TEXT,              -- 错误信息
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 8.2 数据导入脚本

```python
# data_import.py - 用于初始化导入 Give Me Some Credit 数据集
import pandas as pd
import sqlite3

# 读取 CSV
df = pd.read_csv('cs-training.csv')

# 数据清洗
df['monthly_income'].fillna(df['monthly_income'].median(), inplace=True)
df['number_of_dependents'].fillna(0, inplace=True)

# 衍生字段
df['age_group'] = pd.cut(df['age'], bins=[0, 30, 40, 50, 60, 100], 
                          labels=['22-30', '31-40', '41-50', '51-60', '60+'])
df['income_group'] = pd.cut(df['monthly_income'], bins=5, 
                             labels=['低', '中低', '中', '中高', '高'])

# 添加业务标签（模拟）
import numpy as np
np.random.seed(42)
df['application_date'] = pd.date_range(start='2023-01-01', periods=len(df), freq='H')
df['channel'] = np.random.choice(['APP', 'Web', '小程序', '线下'], size=len(df))
df['product_type'] = np.random.choice(['现金贷', '消费分期', '信用卡'], size=len(df))
df['interest_rate_tier'] = np.random.choice(['12%', '18%', '24%'], size=len(df), 
                                               p=[0.3, 0.5, 0.2])

# 写入 SQLite
conn = sqlite3.connect('risk_copilot.db')
df.to_sql('loan_applications', conn, if_exists='replace', index=False)
conn.close()
```

---

## 九、技术栈选型

### 9.1 后端

| 组件 | 选型 | 说明 |
|---|---|---|
| 框架 | FastAPI (Python) | 高性能异步框架，自动 API 文档 |
| 数据库 | SQLite（MVP）/ PostgreSQL（生产） | SQLite 零配置，适合本地部署 |
| ORM | SQLAlchemy | 统一数据库操作 |
| 数据分析 | pandas, numpy, scipy, statsmodels | 策略分析核心 |
| 可视化 | matplotlib, plotly | 图表生成 |
| 机器学习 | scikit-learn, xgboost, lightgbm | 评分卡、XGB、LGB |
| 特征工程 | optbinning（WOE/IV） | 专业评分卡特征工程 |
| 任务队列 | Celery + Redis（可选） | 模型训练异步化 |
| 配置管理 | Pydantic Settings | 类型安全的配置管理 |

### 9.2 前端

| 组件 | 选型 | 说明 |
|---|---|---|
| 框架 | React 18 + TypeScript | 类型安全，生态成熟 |
| UI 组件 | Ant Design / shadcn/ui | 企业级组件库 |
| 状态管理 | Zustand | 轻量状态管理 |
| 图表 | ECharts / Plotly.js | 交互式图表 |
| 表格 | Ag-Grid | 高性能数据表格 |
| 构建 | Vite | 快速构建 |
| 桌面端 | Electron | 封装 Web 为桌面应用 |

### 9.3 LLM 集成

| 组件 | 选型 | 说明 |
|---|---|---|
| 统一接口 | LiteLLM / 自封装 | 统一封装多 Provider |
| 支持模型 | Claude 3.5 Sonnet, GPT-4o, 本地模型 | 用户自行配置 |
| Prompt 管理 | 本地 YAML 文件 | 版本化管理 System Prompt |
| 上下文 | 本地 SQLite 存储 | 对话历史本地保存 |

---

## 十、开发执行计划

### 10.1 里程碑

| 阶段 | 周期 | 目标 | 交付物 |
|---|---|---|---|
| **MVP v0.1** | Week 1-2 | Data Agent 完整功能 + 系统配置 + Web 界面 | 可演示的 Data Agent |
| **MVP v0.2** | Week 3-4 | Analytics Agent + Model Agent 核心功能 | 三 Agent 完整工作台 |
| **MVP v0.3** | Week 5 | 数据安全加固 + 审计日志 + 多端适配 | 可对外展示的完整产品 |
| **优化期** | Week 6-8 | Prompt 优化、效果指标跑测、案例整理 | 作品集 + 上线 Demo |

### 10.2 Week 1-2 详细任务（Data Agent）

| 天数 | 任务 | 产出 |
|---|---|---|
| Day 1 | 项目初始化，FastAPI + React 脚手架搭建 | 可运行的空项目 |
| Day 2 | 数据库配置系统（连接管理、加密存储、Schema 发现） | 配置页面可交互 |
| Day 3 | LLM 配置系统（多 Provider、Key 加密、调用封装） | 可测试 LLM 调用 |
| Day 4 | Data Agent 核心：Text-to-SQL Prompt 设计 + 开发 | 可生成 SQL |
| Day 5 | SQL 守卫 + 执行引擎 + 结果返回 | 端到端可运行 |
| Day 6 | 结果可视化（自动图表选择）+ 多轮对话 | 完整对话体验 |
| Day 7 | 口径澄清 + 脱敏规则 + 审计日志 | 安全功能完备 |
| Day 8-10 | 前端界面打磨（对话 UI、结果展示、设置页面） | 视觉可用 |
| Day 11-12 | 导入公开数据集，测试调优 | 有真实数据演示 |
| Day 13-14 | 整理 Data Agent 文档和演示案例 | 可对外展示 |

### 10.3 关键效果指标（需记录）

| 指标 | 目标 | 验证方式 |
|---|---|---|
| Text-to-SQL 准确率 | > 85% | 准备 20 个典型查询，人工判断 SQL 正确性 |
| 口径澄清覆盖率 | 模糊需求 100% 反问 | 准备 10 个模糊需求，测试是否反问 |
| SQL 执行成功率 | > 95% | 统计执行报错率 |
| 查询响应时间 | < 10s（含 LLM 生成） | 计时测试 |
| 数据脱敏正确率 | 100% | 检查敏感字段是否全部脱敏 |

---

## 十一、面试展示建议

### 11.1 项目介绍话术（2 分钟版）

> "我在风控团队工作 4 年，深知数据安全是生命线。所以我设计的风控智能工作台，**核心原则就是数据不出域**——所有数据库连接、LLM API Key 都是用户自己配置、本地加密存储，产品方完全不接触敏感信息。
>
> 产品有三个 Agent，分别服务风控团队的三个核心角色：
> 1. **Data Agent**：数据提取的同事用自然语言查数，Agent 自动澄清口径、生成 SQL、返回结果。我内置了 SQL 守卫，只读连接绝不可能执行 DROP/DELETE。
> 2. **Analytics Agent**：策略分析师做客群画像、策略诊断、A/B 测试分析，原来半天的工作现在 10 分钟出报告。
> 3. **Model Agent**：模型工程师做特征工程、训练评分卡、生成规则配置单，全流程自动化。
>
> 技术上是本地部署的，数据库密码和 API Key 用 AES-256 加密，审计日志全程留痕。我用公开数据集做了测试，Data Agent 的 SQL 准确率 92%，模型 Agent 跑的评分卡 KS 0.38、AUC 0.74。"

### 11.2 演示流程（5 分钟）

1. **展示配置页面**："先看设置，数据库连接和 LLM Key 都是用户自己配，密码是加密存储的"
2. **演示 Data Agent**：输入一个模糊查询，展示口径澄清 → 生成 SQL → 执行 → 可视化
3. **演示 Analytics Agent**：输入"分析 24% 利率客群资产质量"，展示自动分析 + 报告
4. **演示 Model Agent**：上传数据 → 自动特征工程 → 训练评分卡 → 展示 KS/AUC → 导出规则 JSON
5. **展示审计日志**："所有操作都有记录，风控审计必备"

---

## 十二、附录

### 12.1 参考资源

- **数据集**：Kaggle - Give Me Some Credit / Home Credit Default Risk
- **评分卡工程**：`optbinning` 库（Python）
- **Text-to-SQL 参考**：Vanna.ai, SQLCoder, DuckDB-NSQL
- **LLM 安全**：OWASP Top 10 for LLM Applications

### 12.2 风险与应对

| 风险 | 应对 |
|---|---|
| LLM 生成 SQL 错误 | SQL 守卫 + 只读连接 + 用户确认后执行 |
| 敏感数据泄露 | 数据不出域 + 脱敏规则 + 审计日志 |
| 模型效果不佳 | 明确标注"初版方案，需人工复核"，不提供一键上线 |
| 配置泄露 | 本地加密存储，不支持云端同步 |

---

> **文档结束**
>
> 本 PRD 为 MVP 阶段需求文档，后续根据开发进度和用户反馈迭代更新。