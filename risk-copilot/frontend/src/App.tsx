import { FormEvent, useEffect, useMemo, useState } from "react";

import {
  ApiError,
  createDraft,
  executePreview,
  fetchHealth,
  verifyAudit,
} from "./api";
import type {
  AuditVerification,
  DraftResponse,
  Health,
  PreviewView,
  QueryResult,
} from "./types";

const examples = [
  "查询 2025-01-01 到 2025-03-31 各渠道申请量和两年严重逾期率",
  "查询 2025-04-01 到 2025-06-30 各利率分层申请量",
  "查询 2025-01-01 到 2025-12-31 24%利率客群按产品类型的申请量和平均月收入",
];

const labels: Record<string, string> = {
  channel: "渠道",
  product_type: "产品类型",
  interest_rate_tier: "利率分层",
  age_group: "年龄分组",
  application_count: "申请量",
  serious_delinquency_rate: "两年严重逾期率",
  average_monthly_income: "平均月收入",
};

type BusyState = "idle" | "drafting" | "executing" | "verifying";

function ShieldIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 2.5 20 6v5.4c0 5.1-3.4 8.6-8 10.1-4.6-1.5-8-5-8-10.1V6l8-3.5Z" />
      <path d="m8.6 12 2.1 2.1 4.8-5" />
    </svg>
  );
}

function DatabaseIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <ellipse cx="12" cy="5" rx="8" ry="3" />
      <path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5" />
      <path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" />
    </svg>
  );
}

function SparkIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="m12 2 1.5 5.5L19 9l-5.5 1.5L12 16l-1.5-5.5L5 9l5.5-1.5L12 2Z" />
      <path d="m19 15 .7 2.3L22 18l-2.3.7L19 21l-.7-2.3L16 18l2.3-.7L19 15Z" />
    </svg>
  );
}

function ChartIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 20V10h4v10H4Zm6 0V4h4v16h-4Zm6 0v-7h4v7h-4Z" />
    </svg>
  );
}

function ModelIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="6" cy="6" r="2.5" />
      <circle cx="18" cy="6" r="2.5" />
      <circle cx="12" cy="18" r="2.5" />
      <path d="m8.2 7.2 7.6 0M7.3 8l3.5 7.7M16.7 8l-3.5 7.7" />
    </svg>
  );
}

function statusText(health: Health | null): string {
  if (!health) return "连接检查中";
  return health.status === "ok" ? "本地安全链路正常" : "审计完整性异常";
}

function formatValue(column: string, value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (column === "serious_delinquency_rate" && typeof value === "number") {
    return `${(value * 100).toFixed(2)}%`;
  }
  if (column === "average_monthly_income" && typeof value === "number") {
    return `¥${value.toLocaleString("zh-CN", { maximumFractionDigits: 2 })}`;
  }
  if (typeof value === "number") return value.toLocaleString("zh-CN");
  return String(value);
}

function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [prompt, setPrompt] = useState(examples[0] ?? "");
  const [apiToken, setApiToken] = useState("");
  const [busy, setBusy] = useState<BusyState>("idle");
  const [feedback, setFeedback] = useState<DraftResponse | null>(null);
  const [preview, setPreview] = useState<PreviewView | null>(null);
  const [approvalToken, setApprovalToken] = useState("");
  const [result, setResult] = useState<QueryResult | null>(null);
  const [audit, setAudit] = useState<AuditVerification | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((payload) => {
        if (active) setHealth(payload);
      })
      .catch(() => {
        if (active) setHealthError(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const expiry = useMemo(() => {
    if (!preview) return "";
    return new Intl.DateTimeFormat("zh-CN", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    }).format(new Date(preview.expires_at));
  }, [preview]);

  const handleDraft = async (event: FormEvent) => {
    event.preventDefault();
    if (!prompt.trim() || busy !== "idle") return;
    setBusy("drafting");
    setError("");
    setFeedback(null);
    setPreview(null);
    setApprovalToken("");
    setResult(null);
    try {
      const response = await createDraft(prompt.trim(), apiToken);
      setFeedback(response);
      if (response.preview) {
        const { approval_token, ...safePreview } = response.preview;
        setPreview(safePreview);
        setApprovalToken(approval_token);
      }
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "无法连接本地服务，请确认后端已启动。");
    } finally {
      setBusy("idle");
    }
  };

  const handleExecute = async () => {
    if (!preview || !approvalToken || busy !== "idle") return;
    setBusy("executing");
    setError("");
    setResult(null);
    try {
      const payload = await executePreview(preview.preview_id, approvalToken, apiToken);
      setResult(payload);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "执行结果未知，请重新生成预览后再试。");
    } finally {
      // The approval may have reached the server even if the network response failed.
      // Clear it locally instead of encouraging an unsafe replay.
      setApprovalToken("");
      setBusy("idle");
    }
  };

  const handleVerifyAudit = async () => {
    if (busy !== "idle") return;
    setBusy("verifying");
    setError("");
    try {
      setAudit(await verifyAudit(apiToken));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "审计校验失败。请检查本地服务。 ");
    } finally {
      setBusy("idle");
    }
  };

  const reset = () => {
    setFeedback(null);
    setPreview(null);
    setApprovalToken("");
    setResult(null);
    setError("");
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><ShieldIcon /></div>
          <div>
            <strong>Risk Copilot</strong>
            <span>风控智能工作台</span>
          </div>
        </div>

        <nav aria-label="Agent 导航" className="agent-nav">
          <p className="nav-label">工作空间</p>
          <button type="button" className="agent-item active">
            <span className="agent-icon"><DatabaseIcon /></span>
            <span><b>Data Agent</b><small>安全查询闭环</small></span>
            <i>已实现</i>
          </button>
          <button type="button" className="agent-item" disabled>
            <span className="agent-icon"><ChartIcon /></span>
            <span><b>Analytics Agent</b><small>策略分析模板</small></span>
            <i>规划中</i>
          </button>
          <button type="button" className="agent-item" disabled>
            <span className="agent-icon"><ModelIcon /></span>
            <span><b>Model Agent</b><small>受控建模流程</small></span>
            <i>规划中</i>
          </button>
        </nav>

        <section className="security-card" aria-label="当前安全状态">
          <div className="security-card-title">
            <ShieldIcon />
            <span>安全状态</span>
          </div>
          <ul>
            <li><span className="status-dot good" />外部 LLM 已关闭</li>
            <li><span className="status-dot good" />SQLite 只读执行</li>
            <li><span className="status-dot good" />合成演示数据</li>
            <li>
              <span className={`status-dot ${health?.status === "degraded" ? "bad" : "good"}`} />
              HMAC 审计链
            </li>
          </ul>
          <label className="token-field">
            <span>会话服务令牌（可选）</span>
            <input
              type="password"
              value={apiToken}
              onChange={(event) => setApiToken(event.target.value)}
              autoComplete="off"
              placeholder="仅保存在当前页面内存"
              aria-describedby="token-help"
            />
          </label>
          <small id="token-help">不会写入浏览器存储</small>
        </section>

        <div className="sidebar-footer">
          <span className={`connection-dot ${healthError ? "bad" : ""}`} />
          <span>{healthError ? "本地服务未连接" : statusText(health)}</span>
          <code>v0.1</code>
        </div>
      </aside>

      <main className="workspace">
        <header className="workspace-header">
          <div>
            <div className="eyebrow"><SparkIcon /> DATA AGENT · DETERMINISTIC DEMO</div>
            <h1>先把口径说清，再让数据开口</h1>
            <p>自然语言只负责形成受控计划；真正执行前，你会看到 SQL、参数和数据范围。</p>
          </div>
          <div className="header-badges">
            <span className="badge badge-safe"><ShieldIcon />只读</span>
            <span className="badge">本机</span>
            <span className="badge badge-warn">合成数据</span>
          </div>
        </header>

        <div className="truth-banner" role="note">
          <strong>事实边界</strong>
          <span>当前不是通用 Text-to-SQL，也未连接真实数据库或外部模型。支持范围外会明确拒绝或追问。</span>
        </div>

        <section className="query-panel" aria-labelledby="query-heading">
          <div className="section-heading">
            <div>
              <span className="step-index">01</span>
              <div><h2 id="query-heading">描述你的查询</h2><p>请选择示例，或按公开格式输入。</p></div>
            </div>
            {(feedback || preview || result) && (
              <button type="button" className="text-button" onClick={reset}>重新开始</button>
            )}
          </div>

          <div className="example-row" aria-label="支持的查询示例">
            {examples.map((example, index) => (
              <button
                type="button"
                key={example}
                onClick={() => { setPrompt(example); reset(); }}
                disabled={busy !== "idle"}
              >
                <span>示例 {index + 1}</span>
                {index === 0 ? "渠道质量" : index === 1 ? "利率分层" : "客群筛选"}
              </button>
            ))}
          </div>

          <form className="prompt-form" onSubmit={handleDraft}>
            <label htmlFor="risk-prompt">查询需求</label>
            <div className="prompt-box">
              <textarea
                id="risk-prompt"
                value={prompt}
                onChange={(event) => setPrompt(event.target.value)}
                maxLength={500}
                rows={3}
                disabled={busy !== "idle"}
                placeholder="例如：查询 2025-01-01 到 2025-03-31 各渠道申请量……"
              />
              <div className="prompt-actions">
                <span>{prompt.length}/500</span>
                <button type="submit" className="primary-button" disabled={!prompt.trim() || busy !== "idle"}>
                  {busy === "drafting" ? <span className="spinner" /> : <SparkIcon />}
                  {busy === "drafting" ? "正在验证" : "生成安全预览"}
                </button>
              </div>
            </div>
          </form>

          <div className="message-region" aria-live="polite">
            {error && <div className="message error-message"><b>请求未完成</b><span>{error}</span></div>}
            {feedback && feedback.status !== "preview_ready" && (
              <div className={`message ${feedback.status === "blocked" ? "error-message" : "info-message"}`}>
                <b>{feedback.status === "clarification_required" ? "还需要确认口径" : feedback.status === "blocked" ? "已安全阻断" : "当前不支持"}</b>
                <span>{feedback.message}</span>
                {feedback.questions.map((question) => <em key={question}>{question}</em>)}
              </div>
            )}
          </div>
        </section>

        {preview && (
          <section className="preview-panel" aria-labelledby="preview-heading">
            <div className="section-heading">
              <div>
                <span className="step-index">02</span>
                <div><h2 id="preview-heading">核对查询计划</h2><p>批准凭证在 {expiry} 过期，且只能使用一次。</p></div>
              </div>
              <span className="badge badge-safe"><ShieldIcon />脱敏常开</span>
            </div>

            <div className="plan-grid">
              <div className="plan-card">
                <span>时间范围</span>
                <strong>{preview.plan.date_window.start}</strong>
                <small>至 {preview.plan.date_window.end}</small>
              </div>
              <div className="plan-card">
                <span>分组维度</span>
                <strong>{preview.plan.dimensions.map((item) => labels[item] ?? item).join("、")}</strong>
                <small>来自服务端白名单</small>
              </div>
              <div className="plan-card wide">
                <span>计算指标</span>
                <strong>{preview.plan.metrics.map((item) => labels[item] ?? item).join("、")}</strong>
                <small>由本地确定性代码计算</small>
              </div>
            </div>

            {preview.plan.filters.length > 0 && (
              <div className="filter-strip">
                <b>受控筛选</b>
                {preview.plan.filters.map((filter) => (
                  <span key={`${filter.field}-${filter.value}`}>{labels[filter.field] ?? filter.field} = {filter.value}</span>
                ))}
              </div>
            )}

            <div className="sql-card">
              <div className="sql-title">
                <span>参数化 SQL 预览</span>
                <small>最大返回 {preview.max_rows} 行 · 参数不拼接</small>
              </div>
              <pre><code>{preview.sql}</code></pre>
              <div className="parameter-row">
                <b>绑定参数</b>
                {preview.parameters.map((parameter, index) => <code key={`${String(parameter)}-${index}`}>{String(parameter)}</code>)}
              </div>
            </div>

            <div className="approval-row">
              <div>
                <ShieldIcon />
                <span><b>确认意味着什么？</b><small>仅执行上方精确计划；凭证篡改、过期或重放都会被拒绝。</small></span>
              </div>
              <button
                type="button"
                className="execute-button"
                onClick={handleExecute}
                disabled={!approvalToken || busy !== "idle" || Boolean(result)}
              >
                {busy === "executing" ? <span className="spinner" /> : <ShieldIcon />}
                {result ? "已执行" : busy === "executing" ? "只读执行中" : "我已核对，执行查询"}
              </button>
            </div>
          </section>
        )}

        {result && (
          <section className="result-panel" aria-labelledby="result-heading">
            <div className="section-heading">
              <div>
                <span className="step-index done">✓</span>
                <div><h2 id="result-heading">本地执行结果</h2><p>合成数据 · {result.duration_ms} ms · {result.row_count} 行</p></div>
              </div>
              <span className="hash-pill" title={result.query_hash}>计划 {result.query_hash.slice(0, 10)}…</span>
            </div>
            {result.truncated && <div className="truncate-note">结果达到安全限制，当前仅展示允许范围。</div>}
            <div className="table-wrap">
              <table>
                <thead><tr>{result.columns.map((column) => <th key={column}>{labels[column] ?? column}</th>)}</tr></thead>
                <tbody>
                  {result.rows.map((row, index) => (
                    <tr key={`${result.query_hash}-${index}`}>
                      {result.columns.map((column) => <td key={column}>{formatValue(column, row[column])}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="result-footer">
              <span><ShieldIcon />结果未发送给外部 LLM</span>
              <button type="button" className="secondary-button" onClick={handleVerifyAudit} disabled={busy !== "idle"}>
                {busy === "verifying" ? "正在校验…" : "验证审计完整性"}
              </button>
            </div>
            {audit && (
              <div className={`audit-result ${audit.valid ? "valid" : "invalid"}`} role="status">
                <b>{audit.valid ? "审计链完整" : "审计链异常"}</b>
                <span>已检查 {audit.events_checked} 条事件{audit.first_invalid_sequence ? `，首个异常序号 ${audit.first_invalid_sequence}` : ""}</span>
              </div>
            )}
          </section>
        )}

        <footer className="workspace-footer">
          <span>Risk Copilot v0.1 · 本地合成演示</span>
          <span>不构成信贷决策或生产验证</span>
        </footer>
      </main>
    </div>
  );
}

export default App;
