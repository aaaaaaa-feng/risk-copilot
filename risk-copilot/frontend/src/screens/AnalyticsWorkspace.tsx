import { FormEvent, useEffect, useState } from "react";

import { ApiError, fetchAnalyticsTemplates, runAnalytics } from "../api";
import { HorizontalBars, TrendChart } from "../components/Charts";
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
  fieldLabels,
  formatPercent,
} from "../components/Common";
import { Icon } from "../components/Icons";
import type { AnalyticsResult, AnalyticsTemplate, AnalyticsTemplateId } from "../types";

const dimensions = ["interest_rate_tier", "channel", "product_type", "age_group"];

export function AnalyticsWorkspace({ apiToken }: { apiToken: string }) {
  const [templates, setTemplates] = useState<AnalyticsTemplate[]>([]);
  const [templateId, setTemplateId] = useState<AnalyticsTemplateId>("asset_quality");
  const [start, setStart] = useState("2025-01-01");
  const [end, setEnd] = useState("2025-12-31");
  const [dimension, setDimension] = useState("interest_rate_tier");
  const [result, setResult] = useState<AnalyticsResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetchAnalyticsTemplates(apiToken)
      .then((payload) => { if (active) setTemplates(payload); })
      .catch((caught) => { if (active) setError(caught instanceof ApiError ? caught.message : "无法读取分析模板。"); });
    return () => { active = false; };
  }, [apiToken]);

  const selectedTemplate = templates.find((item) => item.template_id === templateId);

  const handleRun = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await runAnalytics(templateId, { start, end }, dimension, apiToken));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "本地分析未完成。");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="ANALYTICS AGENT · VERSIONED TEMPLATES"
        icon="chart"
        title="把分析套路变成可复核的证据链"
        description="模板、口径、公式与输入哈希都被版本化；结论由确定性代码生成并等待业务人员解释。"
        badges={<><StatusPill tone="safe">2 个模板</StatusPill><StatusPill>95% 区间</StatusPill><StatusPill tone="warn">需人工复核</StatusPill></>}
      />
      <TruthBanner>当前只分析固定种子合成数据。A/B 页面是统计方法演示，不是一次真实随机实验，也不产生策略上线建议。</TruthBanner>

      <section className="panel">
        <PanelHeader index="01" title="选择分析模板" description="先确定目的和口径，再运行本地统计。" />
        <div className="template-grid">
          {templates.map((template) => (
            <button
              type="button"
              key={template.template_id}
              className={`template-card ${templateId === template.template_id ? "selected" : ""}`}
              onClick={() => { setTemplateId(template.template_id); setResult(null); }}
            >
              <span className="template-icon"><Icon name={template.template_id === "asset_quality" ? "chart" : "spark"} /></span>
              <b>{template.title}</b>
              <p>{template.description}</p>
              <small>{template.methodology_version}</small>
            </button>
          ))}
        </div>
        <form className="control-form" onSubmit={handleRun}>
          <label><span>开始日期</span><input type="date" value={start} min="2025-01-01" max="2025-12-31" onChange={(event) => setStart(event.target.value)} required /></label>
          <label><span>结束日期</span><input type="date" value={end} min="2025-01-01" max="2025-12-31" onChange={(event) => setEnd(event.target.value)} required /></label>
          <label className={templateId === "ab_experiment" ? "control-disabled" : ""}>
            <span>分层维度</span>
            <select value={dimension} onChange={(event) => setDimension(event.target.value)} disabled={templateId === "ab_experiment"}>
              {dimensions.map((item) => <option value={item} key={item}>{fieldLabels[item] ?? item}</option>)}
            </select>
          </label>
          <button type="submit" className="primary-button control-submit" disabled={busy || !start || !end || start > end}>
            {busy ? <span className="spinner" /> : <Icon name="spark" />}{busy ? "正在计算" : "运行确定性分析"}
          </button>
        </form>
        {selectedTemplate && <div className="method-strip"><b>方法边界</b><span>{selectedTemplate.limitations.join(" · ")}</span></div>}
        <ErrorBanner message={error} />
        {busy && <LoadingState label="正在计算样本量、率值与置信区间" />}
      </section>

      {result?.asset_quality && (
        <section className="panel">
          <PanelHeader
            index="02"
            done
            title="资产质量监控结果"
            description={`${result.methodology_version} · ${result.sample_size} 条合成样本 · ${result.duration_ms} ms`}
            action={<HashPill value={result.analysis_hash} label="分析" />}
          />
          <div className="metric-grid metric-grid-4">
            <MetricCard label="窗口样本量" value={result.asset_quality.overall.sample_size.toLocaleString("zh-CN")} detail="固定种子合成记录" />
            <MetricCard label="严重逾期率" value={formatPercent(result.asset_quality.overall.rate)} detail={`95% CI ${formatPercent(result.asset_quality.overall.ci_low)}–${formatPercent(result.asset_quality.overall.ci_high)}`} tone="warn" />
            <MetricCard label="分层数量" value={result.asset_quality.segments.length} detail={fieldLabels[dimension] ?? dimension} />
            <MetricCard label="异常标记" value={result.asset_quality.timeline.filter((item) => item.anomaly).length} detail="提示复核，不自动决策" tone="safe" />
          </div>
          <div className="analysis-grid">
            <div className="chart-card span-2">
              <div className="chart-title"><span>月度分层趋势</span><small>圆点仅表示合成样本统计</small></div>
              <TrendChart points={result.asset_quality.timeline.map((item) => ({ period: item.period, segment: item.segment, rate: item.estimate.rate, anomaly: item.anomaly }))} />
            </div>
            <div className="chart-card">
              <div className="chart-title"><span>分层对比</span><small>全窗口率值</small></div>
              <HorizontalBars
                ariaLabel="分层两年严重逾期率对比"
                data={result.asset_quality.segments.map((item) => ({ label: item.segment, value: item.estimate.rate, display: formatPercent(item.estimate.rate) }))}
              />
            </div>
          </div>
          <Findings items={result.findings} />
          <div className="method-strip"><b>异常规则</b><span>{result.asset_quality.anomaly_rule}</span></div>
        </section>
      )}

      {result?.experiment && (
        <section className="panel">
          <PanelHeader
            index="02"
            done
            title="A/B 方法演示结果"
            description={`${result.methodology_version} · ${result.sample_size} 条合成样本 · ${result.duration_ms} ms`}
            action={<HashPill value={result.analysis_hash} label="分析" />}
          />
          <div className="metric-grid metric-grid-4">
            <MetricCard label="绝对率差" value={`${result.experiment.absolute_difference >= 0 ? "+" : ""}${formatPercent(result.experiment.absolute_difference)}`} detail={`95% CI ${formatPercent(result.experiment.difference_ci_low)}–${formatPercent(result.experiment.difference_ci_high)}`} tone="warn" />
            <MetricCard label="双侧 p 值" value={result.experiment.p_value.toFixed(4)} detail={result.experiment.significant_at_5pct ? "5% 阈值下有差异" : "5% 阈值下无差异"} />
            <MetricCard label="80% 功效 MDE" value={formatPercent(result.experiment.estimated_mde_80pct)} detail="可识别的近似最小绝对差" />
            <MetricCard label="随机化" value="未验证" detail="仅按合成 ID 奇偶分组" tone="danger" />
          </div>
          <div className="analysis-grid">
            <div className="chart-card">
              <div className="chart-title"><span>两组率值</span><small>Wilson 95% 区间见下方</small></div>
              <HorizontalBars
                ariaLabel="A/B 演示组严重逾期率对比"
                data={result.experiment.groups.map((group) => ({ label: group.label, value: group.estimate.rate, display: formatPercent(group.estimate.rate) }))}
              />
            </div>
            <div className="experiment-details">
              {result.experiment.groups.map((group) => (
                <div key={group.group}><b>{group.label}</b><span>n={group.estimate.sample_size} · 率值 {formatPercent(group.estimate.rate)}</span><small>95% CI {formatPercent(group.estimate.ci_low)}–{formatPercent(group.estimate.ci_high)}</small></div>
              ))}
              <p>{result.experiment.assignment_rule}</p>
            </div>
          </div>
          <Findings items={result.findings} />
        </section>
      )}
    </>
  );
}
