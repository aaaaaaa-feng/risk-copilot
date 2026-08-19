import { useEffect, useState } from "react";

import { fetchAuditEvents, fetchHealth } from "./api";
import { Icon, type IconName } from "./components/Icons";
import { AnalyticsWorkspace } from "./screens/AnalyticsWorkspace";
import { DataWorkspace } from "./screens/DataWorkspace";
import { DatasetWorkspace } from "./screens/DatasetWorkspace";
import { GovernanceWorkspace } from "./screens/GovernanceWorkspace";
import { ModelWorkspace } from "./screens/ModelWorkspace";
import type { AuditEvent, Health, ViewKey } from "./types";

type NavigationItem = {
  key: ViewKey;
  label: string;
  description: string;
  icon: IconName;
  badge: string;
};

const agentItems: NavigationItem[] = [
  { key: "data", label: "Data Agent", description: "安全查询闭环", icon: "database", badge: "LIVE" },
  { key: "analytics", label: "Analytics", description: "确定性分析模板", icon: "chart", badge: "LIVE" },
  { key: "model", label: "Model Agent", description: "受控建模流程", icon: "model", badge: "LAB" },
];

const resourceItems: NavigationItem[] = [
  { key: "datasets", label: "数据中心", description: "来源、字典与预览", icon: "dataset", badge: "LOCAL" },
  { key: "governance", label: "治理中心", description: "配置、能力与审计", icon: "settings", badge: "SAFE" },
];

const actionLabels: Record<string, string> = {
  "data_agent.preview": "查询计划已预览",
  "data_agent.execute": "只读查询已执行",
  "analytics_agent.run": "分析模板已运行",
  "model_agent.run": "模型草稿已生成",
};

function NavigationButton({ item, active, onClick }: { item: NavigationItem; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      className={`nav-item ${active ? "active" : ""}`}
      onClick={onClick}
      aria-label={item.label}
      aria-current={active ? "page" : undefined}
      title={`${item.label} · ${item.description}`}
    >
      <span className="nav-icon"><Icon name={item.icon} /></span>
      <span className="nav-copy"><b>{item.label}</b><small>{item.description}</small></span>
      <i>{item.badge}</i>
    </button>
  );
}

function App() {
  const [activeView, setActiveView] = useState<ViewKey>("data");
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [apiToken, setApiToken] = useState("");
  const [recentEvents, setRecentEvents] = useState<AuditEvent[]>([]);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((payload) => { if (active) setHealth(payload); })
      .catch(() => { if (active) setHealthError(true); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    fetchAuditEvents(apiToken, 4)
      .then((payload) => { if (active) setRecentEvents(payload.events); })
      .catch(() => { if (active) setRecentEvents([]); });
    return () => { active = false; };
  }, [activeView, apiToken]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Icon name="shield" /></div>
          <div><strong>Risk Copilot</strong><span>风控智能工作台</span></div>
        </div>

        <nav aria-label="工作台导航" className="main-nav">
          <p className="nav-label">AGENTS</p>
          {agentItems.map((item) => <NavigationButton key={item.key} item={item} active={activeView === item.key} onClick={() => setActiveView(item.key)} />)}
          <p className="nav-label resource-label">RESOURCES</p>
          {resourceItems.map((item) => <NavigationButton key={item.key} item={item} active={activeView === item.key} onClick={() => setActiveView(item.key)} />)}
        </nav>

        <section className="sidebar-activity" aria-label="最近活动">
          <div className="sidebar-section-title"><Icon name="history" /><span>最近活动</span></div>
          {recentEvents.length === 0 && <p>运行查询、分析或模型后，这里会出现安全投影。</p>}
          {recentEvents.map((event) => (
            <div className="mini-event" key={event.sequence}>
              <span className={`status-dot ${event.status === "success" ? "good" : event.status === "blocked" ? "warn" : "bad"}`} />
              <div><b>{actionLabels[event.action] ?? event.action}</b><small>#{event.sequence} · {event.status}</small></div>
            </div>
          ))}
        </section>

        <section className="security-card" aria-label="当前安全状态">
          <div className="sidebar-section-title"><Icon name="shield" /><span>安全状态</span></div>
          <ul>
            <li><span className="status-dot good" />外部 LLM 已关闭</li>
            <li><span className="status-dot good" />SQLite 只读执行</li>
            <li><span className="status-dot good" />合成演示数据</li>
            <li><span className={`status-dot ${health?.status === "degraded" ? "bad" : "good"}`} />HMAC 审计链</li>
          </ul>
          <label className="token-field">
            <span>会话服务令牌（可选）</span>
            <input type="password" value={apiToken} onChange={(event) => setApiToken(event.target.value)} autoComplete="off" placeholder="仅保存在页面内存" />
          </label>
          <small>不会写入浏览器存储</small>
        </section>

        <div className="sidebar-footer">
          <span className={`connection-dot ${healthError || health?.status === "degraded" ? "bad" : ""}`} />
          <span>{healthError ? "本地服务未连接" : health?.status === "degraded" ? "审计异常 · 已停止" : health ? "本地链路正常" : "连接检查中"}</span>
          <code>v{health?.version ?? "0.4"}</code>
        </div>
      </aside>

      <main className="workspace">
        {activeView === "data" && <DataWorkspace apiToken={apiToken} />}
        {activeView === "analytics" && <AnalyticsWorkspace apiToken={apiToken} />}
        {activeView === "model" && <ModelWorkspace apiToken={apiToken} />}
        {activeView === "datasets" && <DatasetWorkspace apiToken={apiToken} />}
        {activeView === "governance" && <GovernanceWorkspace apiToken={apiToken} />}
        <footer className="workspace-footer"><span>Risk Copilot v0.4 · 本地三 Agent 合成演示</span><span>不构成信贷决策、业务效果或生产安全验证</span></footer>
      </main>
    </div>
  );
}

export default App;
