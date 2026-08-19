import { useEffect, useState } from "react";

import { ApiError, fetchModelSpec, runModel } from "../api";
import { HorizontalBars } from "../components/Charts";
import {
  ErrorBanner,
  Findings,
  HashPill,
  LoadingState,
  MetricCard,
  PageHeader,
  PanelHeader,
  StatusPill,
  TruthBanner,
  formatPercent,
} from "../components/Common";
import { Icon } from "../components/Icons";
import type { ModelGateKey, ModelReport, ModelSpec } from "../types";

const gateCopy: Record<ModelGateKey, { label: string; description: string }> = {
  sample: { label: "样本", description: "固定数据哈希，接受 Train / Validation / OOT 时间切分。" },
  target: { label: "目标", description: "确认这里只使用合成两年严重逾期标签，不冒充真实业务口径。" },
  leakage: { label: "泄漏", description: "ID、日期、PII 和目标列均不能作为特征。" },
  oot: { label: "OOT", description: "2025 年 11–12 月只用于时间外验证，不参与训练。" },
  stability: { label: "稳定性", description: "PSI 是复核证据，不自动决定模型能否上线。" },
  calibration: { label: "校准", description: "Brier / LogLoss 已计算，但真实校准尚未验证。" },
  delivery: { label: "交付", description: "只生成 JSON 草稿；禁止直接上线与二进制模型加载。" },
};

const splitLabels = { train: "Train", validation: "Validation", oot: "OOT" };

export function ModelWorkspace({ apiToken }: { apiToken: string }) {
  const [spec, setSpec] = useState<ModelSpec | null>(null);
  const [confirmed, setConfirmed] = useState<ModelGateKey[]>([]);
  const [report, setReport] = useState<ModelReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetchModelSpec(apiToken)
      .then((payload) => { if (active) setSpec(payload); })
      .catch((caught) => { if (active) setError(caught instanceof ApiError ? caught.message : "无法读取模型规格。"); });
    return () => { active = false; };
  }, [apiToken]);

  const toggleGate = (gate: ModelGateKey) => {
    setConfirmed((current) => current.includes(gate) ? current.filter((item) => item !== gate) : [...current, gate]);
    setReport(null);
  };

  const handleRun = async () => {
    if (!spec || confirmed.length !== spec.required_confirmations.length || busy) return;
    setBusy(true);
    setError("");
    setReport(null);
    try {
      setReport(await runModel(spec.spec_hash, confirmed, apiToken));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "受控模型运行未完成。");
    } finally {
      setBusy(false);
    }
  };

  const downloadArtifact = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report.export_artifact, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${report.run_id}-scorecard-draft.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  return (
    <>
      <PageHeader
        eyebrow="MODEL AGENT · GOVERNED LOCAL PIPELINE"
        icon="model"
        title="先冻结样本与口径，再讨论模型效果"
        description="固定 WOE 分箱、LR 训练、时间外验证和 JSON 评分草稿都在本地可复现；上游规格改变会使运行失效。"
        badges={<><StatusPill tone="safe">WOE + LR</StatusPill><StatusPill>时间外验证</StatusPill><StatusPill tone="warn">仅草稿</StatusPill></>}
      />
      <TruthBanner>这是合成数据上的工程演示，不是生产评分卡。拒绝样本、公平性、业务成本、独立验证和人工签署均未完成。</TruthBanner>

      <section className="panel">
        <PanelHeader index="01" title="冻结模型规格" description="逐项理解七道门禁后，服务端才允许启动可复现训练。" action={spec && <HashPill value={spec.spec_hash} label="规格" />} />
        <ErrorBanner message={error} />
        {!spec && !error && <LoadingState label="正在读取本地模型规格" />}
        {spec && (
          <>
            <div className="spec-grid">
              <div><span>数据集</span><b>{spec.dataset_id}</b><small>{spec.observation_period}</small></div>
              <div><span>算法</span><b>WOE + Logistic Regression</b><small>{spec.algorithm}</small></div>
              <div><span>目标</span><b>{spec.target}</b><small>合成二分类标签</small></div>
              <div><span>时间切分</span><b>Train → Validation → OOT</b><small>{spec.oot_window}</small></div>
            </div>
            <div className="gate-list">
              {spec.required_confirmations.map((gate) => (
                <label key={gate} className={`gate-item ${confirmed.includes(gate) ? "checked" : ""}`}>
                  <input type="checkbox" checked={confirmed.includes(gate)} onChange={() => toggleGate(gate)} />
                  <span className="gate-check"><Icon name="check" /></span>
                  <span><b>{gateCopy[gate].label}</b><small>{gateCopy[gate].description}</small></span>
                </label>
              ))}
            </div>
            <div className="approval-row model-approval">
              <div><Icon name="lock" /><span><b>{confirmed.length}/7 门禁已确认</b><small>确认只授权本次合成数据本地运行，不代表人工验证签署。</small></span></div>
              <button type="button" className="execute-button" onClick={handleRun} disabled={confirmed.length !== 7 || busy}>
                {busy ? <span className="spinner" /> : <Icon name="model" />}{busy ? "本地训练中" : "运行受控模型"}
              </button>
            </div>
            {busy && <LoadingState label="正在执行 WOE、LR、AUC / KS / PSI 与评分映射" />}
          </>
        )}
      </section>

      {report && (
        <section className="panel">
          <PanelHeader
            index="02"
            done
            title="模型评估草稿"
            description={`${report.model_version} · ${report.duration_ms} ms · human_approved=false`}
            action={<div className="inline-actions"><HashPill value={String(report.export_artifact.artifact_hash)} label="产物" /><button type="button" className="secondary-button" onClick={downloadArtifact}><Icon name="download" />下载 JSON 草稿</button></div>}
          />
          <div className="metric-grid metric-grid-4">
            <MetricCard label="OOT AUC" value={report.splits.find((item) => item.split === "oot")?.auc.toFixed(3) ?? "—"} detail="合成时间外样本" tone="safe" />
            <MetricCard label="OOT KS" value={report.splits.find((item) => item.split === "oot")?.ks.toFixed(3) ?? "—"} detail="确定性本地实现" />
            <MetricCard label="Train→OOT PSI" value={report.psi_train_to_oot.toFixed(3)} detail={report.psi_train_to_oot < 0.1 ? "演示阈值下较低" : "需要人工复核"} tone={report.psi_train_to_oot < 0.1 ? "safe" : "warn"} />
            <MetricCard label="生产状态" value="不可上线" detail="未签署、未独立验证" tone="danger" />
          </div>

          <div className="model-grid">
            <div className="chart-card">
              <div className="chart-title"><span>IV 特征筛选证据</span><small>不能单独证明因果或合规</small></div>
              <HorizontalBars
                ariaLabel="模型特征信息价值 IV 对比"
                data={report.features.map((feature) => ({ label: feature.label, value: feature.information_value, display: feature.information_value.toFixed(3) }))}
              />
            </div>
            <div className="metrics-table-card">
              <div className="chart-title"><span>时间切分评估</span><small>同一版本确定性计算</small></div>
              <div className="table-wrap compact-table">
                <table>
                  <thead><tr><th>样本</th><th>n</th><th>标签率</th><th>AUC</th><th>KS</th><th>Brier</th></tr></thead>
                  <tbody>{report.splits.map((split) => <tr key={split.split}><td>{splitLabels[split.split]}</td><td>{split.sample_size}</td><td>{formatPercent(split.positive_rate)}</td><td>{split.auc.toFixed(3)}</td><td>{split.ks.toFixed(3)}</td><td>{split.brier_score.toFixed(3)}</td></tr>)}</tbody>
                </table>
              </div>
            </div>
          </div>

          <div className="subsection-heading"><div><Icon name="chart" /><span><b>阈值候选情景</b><small>只比较通过、复核与拒绝容量，不写入决策引擎</small></span></div></div>
          <div className="scenario-grid">
            {report.threshold_scenarios.map((scenario) => (
              <div className="scenario-card" key={scenario.scenario}>
                <div><b>{scenario.label}</b><StatusPill tone={scenario.scenario === "balanced" ? "safe" : "neutral"}>{scenario.scenario}</StatusPill></div>
                <strong>{formatPercent(scenario.approval_rate)}</strong>
                <span>候选通过率</span>
                <ul><li>复核 {formatPercent(scenario.review_rate)}</li><li>拒绝 {formatPercent(scenario.rejection_rate)}</li><li>通过样本标签率 {formatPercent(scenario.approved_positive_rate)}</li></ul>
              </div>
            ))}
          </div>

          <div className="subsection-heading"><div><Icon name="shield" /><span><b>治理复核</b><small>系统检查不替代模型负责人签署</small></span></div></div>
          <div className="governance-grid">
            {report.governance_checks.map((check) => (
              <div className="governance-item" key={check.key}>
                <span className={`status-dot ${check.status === "checked_demo" ? "good" : "warn"}`} />
                <div><b>{check.label}</b><p>{check.evidence}</p></div>
                <StatusPill tone={check.status === "checked_demo" ? "safe" : "warn"}>{check.status === "checked_demo" ? "演示检查" : "人工复核"}</StatusPill>
              </div>
            ))}
          </div>
          <Findings items={report.findings} title="实验结果摘要" />
          <div className="notice-danger"><b>禁止直接上线</b><span>{report.limitations.join(" · ")}</span></div>
        </section>
      )}
    </>
  );
}
