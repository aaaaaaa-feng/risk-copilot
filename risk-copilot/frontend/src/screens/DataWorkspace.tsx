import { FormEvent, useMemo, useState } from "react";

import { ApiError, createDraft, executePreview, verifyAudit } from "../api";
import { QueryResultChart } from "../components/Charts";
import {
  DataTable,
  ErrorBanner,
  HashPill,
  PageHeader,
  PanelHeader,
  StatusPill,
  TruthBanner,
  fieldLabels,
} from "../components/Common";
import { Icon } from "../components/Icons";
import type { AuditVerification, DraftResponse, PreviewView, QueryResult } from "../types";

const examples = [
  "查询 2025-01-01 到 2025-03-31 各渠道申请量和两年严重逾期率",
  "查询 2025-04-01 到 2025-06-30 各利率分层申请量",
  "查询 2025-01-01 到 2025-12-31 24%利率客群按产品类型的申请量和平均月收入",
];

type BusyState = "idle" | "drafting" | "executing" | "verifying";

export function DataWorkspace({ apiToken }: { apiToken: string }) {
  const [prompt, setPrompt] = useState(examples[0] ?? "");
  const [busy, setBusy] = useState<BusyState>("idle");
  const [feedback, setFeedback] = useState<DraftResponse | null>(null);
  const [preview, setPreview] = useState<PreviewView | null>(null);
  const [approvalToken, setApprovalToken] = useState("");
  const [result, setResult] = useState<QueryResult | null>(null);
  const [audit, setAudit] = useState<AuditVerification | null>(null);
  const [error, setError] = useState("");

  const expiry = useMemo(() => preview
    ? new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(preview.expires_at))
    : "", [preview]);

  const reset = () => {
    setFeedback(null);
    setPreview(null);
    setApprovalToken("");
    setResult(null);
    setAudit(null);
    setError("");
  };

  const handleDraft = async (event: FormEvent) => {
    event.preventDefault();
    if (!prompt.trim() || busy !== "idle") return;
    setBusy("drafting");
    reset();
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
    try {
      setResult(await executePreview(preview.preview_id, approvalToken, apiToken));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "执行结果未知，请重新生成预览后再试。");
    } finally {
      setApprovalToken("");
      setBusy("idle");
    }
  };

  const handleVerify = async () => {
    if (busy !== "idle") return;
    setBusy("verifying");
    try {
      setAudit(await verifyAudit(apiToken));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "审计校验失败。");
    } finally {
      setBusy("idle");
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="DATA AGENT · CONTROLLED QUERY"
        icon="database"
        title="先把口径说清，再让数据开口"
        description="自然语言只形成受控计划；执行前展示 SQL、绑定参数、数据范围与一次性批准。"
        badges={<><StatusPill tone="safe">只读执行</StatusPill><StatusPill>单次批准</StatusPill><StatusPill tone="warn">合成数据</StatusPill></>}
      />
      <TruthBanner>不是通用 Text-to-SQL；支持范围外会澄清或拒绝，原始 SQL 永不进入执行入口。</TruthBanner>

      <section className="panel">
        <PanelHeader
          index="01"
          title="描述查询"
          description="选择公开示例，或按相同格式说明时间、维度和指标。"
          action={(feedback || preview || result) && <button type="button" className="text-button" onClick={reset}>重新开始</button>}
        />
        <div className="example-row" aria-label="支持的查询示例">
          {examples.map((example, index) => (
            <button
              type="button"
              key={example}
              onClick={() => { setPrompt(example); reset(); }}
              disabled={busy !== "idle"}
            >
              <span>示例 {index + 1}</span>{index === 0 ? "渠道质量" : index === 1 ? "利率分层" : "受控客群"}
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
            />
            <div className="prompt-actions">
              <span>{prompt.length}/500</span>
              <button type="submit" className="primary-button" disabled={!prompt.trim() || busy !== "idle"}>
                {busy === "drafting" ? <span className="spinner" /> : <Icon name="spark" />}
                {busy === "drafting" ? "正在验证" : "生成安全预览"}
              </button>
            </div>
          </div>
        </form>
        <ErrorBanner message={error} />
        {feedback && feedback.status !== "preview_ready" && (
          <div className={`message ${feedback.status === "blocked" ? "error-message" : "info-message"}`} role="status">
            <b>{feedback.status === "clarification_required" ? "还需要确认口径" : feedback.status === "blocked" ? "已安全阻断" : "当前不支持"}</b>
            <span>{feedback.message}</span>
            {feedback.questions.map((question) => <em key={question}>{question}</em>)}
          </div>
        )}
      </section>

      {preview && (
        <section className="panel">
          <PanelHeader
            index="02"
            title="核对查询计划"
            description={`批准凭证在 ${expiry} 过期，并且只能使用一次。`}
            action={<StatusPill tone="safe"><Icon name="shield" />脱敏常开</StatusPill>}
          />
          <div className="metric-grid metric-grid-4">
            <div className="plan-card"><span>时间范围</span><strong>{preview.plan.date_window.start}</strong><small>至 {preview.plan.date_window.end}</small></div>
            <div className="plan-card"><span>分组维度</span><strong>{preview.plan.dimensions.map((item) => fieldLabels[item] ?? item).join("、")}</strong><small>服务端白名单</small></div>
            <div className="plan-card span-2"><span>计算指标</span><strong>{preview.plan.metrics.map((item) => fieldLabels[item] ?? item).join("、")}</strong><small>本地确定性代码</small></div>
          </div>
          {preview.plan.filters.length > 0 && (
            <div className="filter-strip"><b>受控筛选</b>{preview.plan.filters.map((filter) => <span key={`${filter.field}-${filter.value}`}>{fieldLabels[filter.field] ?? filter.field} = {filter.value}</span>)}</div>
          )}
          <div className="sql-card">
            <div className="sql-title"><span>参数化 SQL 预览</span><small>最大 {preview.max_rows} 行 · 参数不拼接</small></div>
            <pre><code>{preview.sql}</code></pre>
            <div className="parameter-row"><b>绑定参数</b>{preview.parameters.map((parameter, index) => <code key={`${String(parameter)}-${index}`}>{String(parameter)}</code>)}</div>
          </div>
          <div className="approval-row">
            <div><Icon name="shield" /><span><b>仅批准上方精确计划</b><small>篡改、过期或重放都会被服务端拒绝。</small></span></div>
            <button type="button" className="execute-button" onClick={handleExecute} disabled={!approvalToken || busy !== "idle" || Boolean(result)}>
              {busy === "executing" ? <span className="spinner" /> : <Icon name="lock" />}
              {result ? "已执行" : busy === "executing" ? "只读执行中" : "我已核对，执行查询"}
            </button>
          </div>
        </section>
      )}

      {result && (
        <section className="panel">
          <PanelHeader
            index="03"
            done
            title="本地执行结果"
            description={`合成数据 · ${result.duration_ms} ms · ${result.row_count} 行`}
            action={<HashPill value={result.query_hash} label="计划" />}
          />
          {result.truncated && <div className="notice-warn">结果达到安全限制，当前仅展示允许范围。</div>}
          <div className="split-result-grid">
            <QueryResultChart columns={result.columns} rows={result.rows} />
            <DataTable columns={result.columns} rows={result.rows} />
          </div>
          <div className="result-footer">
            <span><Icon name="shield" />结果未发送给外部 LLM</span>
            <button type="button" className="secondary-button" onClick={handleVerify} disabled={busy !== "idle"}>
              {busy === "verifying" ? "正在校验…" : "验证审计完整性"}
            </button>
          </div>
          {audit && <div className={`audit-result ${audit.valid ? "valid" : "invalid"}`}><b>{audit.valid ? "审计链完整" : "审计链异常"}</b><span>已检查 {audit.events_checked} 条事件</span></div>}
        </section>
      )}
    </>
  );
}
