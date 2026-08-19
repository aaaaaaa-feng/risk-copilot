import { useCallback, useEffect, useState } from "react";

import { ApiError, fetchAuditEvents, fetchCapabilities, fetchPublicSettings } from "../api";
import {
  ErrorBanner,
  LoadingState,
  MetricCard,
  PageHeader,
  PanelHeader,
  StatusPill,
  TruthBanner,
} from "../components/Common";
import { Icon } from "../components/Icons";
import type { AuditEventPage, Capabilities, PublicSettings } from "../types";

const actionLabels: Record<string, string> = {
  "data_agent.draft": "Data · 草稿",
  "data_agent.preview": "Data · 预览",
  "data_agent.execute": "Data · 执行",
  "analytics_agent.run": "Analytics · 分析",
  "model_agent.run": "Model · 训练",
};

export function GovernanceWorkspace({ apiToken }: { apiToken: string }) {
  const [settings, setSettings] = useState<PublicSettings | null>(null);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [audit, setAudit] = useState<AuditEventPage | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const [settingsPayload, capabilitiesPayload, auditPayload] = await Promise.all([
        fetchPublicSettings(apiToken),
        fetchCapabilities(apiToken),
        fetchAuditEvents(apiToken, 80),
      ]);
      setSettings(settingsPayload);
      setCapabilities(capabilitiesPayload);
      setAudit(auditPayload);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "治理状态读取失败。");
    } finally {
      setBusy(false);
    }
  }, [apiToken]);

  useEffect(() => { void load(); }, [load]);

  const capabilityEntries = capabilities ? [
    ["Data Agent", capabilities.data_agent],
    ["Analytics Agent", capabilities.analytics_agent],
    ["Model Agent", capabilities.model_agent],
    ["数据中心", capabilities.data_center],
    ["治理中心", capabilities.governance_center],
    ["外部 LLM", capabilities.external_llm],
    ["生产数据库", capabilities.production_database],
  ] as const : [];

  return (
    <>
      <PageHeader
        eyebrow="GOVERNANCE · SAFE BY DEFAULT"
        icon="settings"
        title="能力、配置和审计放在同一个事实页面"
        description="这里只展示服务端真正强制的策略和安全投影；不会回显请求正文、结果行、批准凭证或密钥。"
        badges={<><StatusPill tone="safe">HMAC 链</StatusPill><StatusPill>本机单用户</StatusPill><StatusPill tone="warn">非生产</StatusPill></>}
      />
      <TruthBanner>页面中的“已实现”只指本地合成演示经过自动化验证，不等于企业级安全、生产部署或真实业务效果。</TruthBanner>
      <ErrorBanner message={error} />
      {busy && !settings && <LoadingState label="正在校验配置、能力和审计链" />}

      {settings && (
        <section className="panel">
          <PanelHeader index="01" title="运行与安全配置" description="只读展示服务端强制值；当前没有保存密钥或连接密码。" />
          <div className="metric-grid metric-grid-4">
            <MetricCard label="访问模式" value={settings.api_access_mode === "loopback_only" ? "仅回环" : "Bearer Token"} detail={settings.deployment_mode} tone="safe" />
            <MetricCard label="数据库" value="SQLite 只读" detail={settings.database_connection} />
            <MetricCard label="外部 LLM" value="关闭" detail="Key 未保存、请求未外发" tone="safe" />
            <MetricCard label="脱敏" value="始终开启" detail={settings.masking_mode} tone="safe" />
          </div>
          <div className="settings-grid">
            <div><span>查询行数上限</span><b>{settings.max_rows}</b><small>服务端强制</small></div>
            <div><span>执行时限</span><b>{settings.query_timeout_ms} ms</b><small>超时主动中止</small></div>
            <div><span>响应体上限</span><b>{(settings.max_response_bytes / 1024).toFixed(0)} KiB</b><small>防止大结果拖库</small></div>
            <div><span>审计模式</span><b>HMAC chain</b><small>本地篡改证据</small></div>
          </div>
          <div className="notice-list">{settings.notices.map((notice) => <div key={notice}><Icon name="lock" /><span>{notice}</span></div>)}</div>
        </section>
      )}

      {capabilities && (
        <section className="panel">
          <PanelHeader index="02" title="能力事实矩阵" description="每项状态来自后端，不由前端按钮外观推断。" />
          <div className="capability-grid">
            {capabilityEntries.map(([label, capability]) => (
              <div key={label} className="capability-card">
                <div><b>{label}</b><StatusPill tone={capability.status === "implemented_demo" ? "safe" : capability.status === "disabled" ? "warn" : "danger"}>{capability.status === "implemented_demo" ? "本地演示" : capability.status === "disabled" ? "已关闭" : "不支持"}</StatusPill></div>
                <p>{capability.detail}</p>
                <small>{capability.interactive ? "可在当前工作台交互" : "当前没有可执行入口"}</small>
              </div>
            ))}
          </div>
        </section>
      )}

      {audit && (
        <section className="panel">
          <PanelHeader
            index="03"
            title="安全审计事件"
            description="仅显示动作、状态、对象、哈希前缀、行数和耗时的安全投影。"
            action={<div className="inline-actions"><StatusPill tone={audit.integrity.valid ? "safe" : "danger"}>{audit.integrity.valid ? `链完整 · ${audit.integrity.events_checked} 条` : "完整性异常"}</StatusPill><button type="button" className="secondary-button" onClick={() => void load()} disabled={busy}><Icon name="refresh" />刷新</button></div>}
          />
          <div className="audit-timeline">
            {audit.events.length === 0 && <div className="empty-state">还没有审计事件。运行一次查询、分析或模型后会在这里出现。</div>}
            {audit.events.map((event) => (
              <div className="audit-event" key={event.sequence}>
                <span className={`status-dot ${event.status === "success" ? "good" : event.status === "blocked" ? "warn" : "bad"}`} />
                <div className="audit-main"><b>#{event.sequence} · {actionLabels[event.action] ?? event.action}</b><small>{new Intl.DateTimeFormat("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(event.occurred_at))}</small></div>
                <div className="audit-meta">
                  <StatusPill tone={event.status === "success" ? "safe" : event.status === "blocked" ? "warn" : "danger"}>{event.status}</StatusPill>
                  {event.rows_returned !== null && <span>{event.rows_returned} 行</span>}
                  {event.duration_ms !== null && <span>{event.duration_ms} ms</span>}
                  {event.plan_hash_prefix && <code>{event.plan_hash_prefix}…</code>}
                  {event.reason_code && <span>{event.reason_code}</span>}
                </div>
              </div>
            ))}
          </div>
          <div className="method-strip"><b>不记录</b><span>API Key、密码、Authorization、批准凭证、完整结果行、原始敏感值和未清洗堆栈。</span></div>
        </section>
      )}
    </>
  );
}
