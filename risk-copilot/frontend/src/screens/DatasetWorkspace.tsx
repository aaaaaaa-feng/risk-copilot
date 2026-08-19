import { useEffect, useState } from "react";

import { ApiError, fetchDatasetOverview } from "../api";
import { HorizontalBars } from "../components/Charts";
import {
  DataTable,
  ErrorBanner,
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
import type { DatasetOverview } from "../types";

export function DatasetWorkspace({ apiToken }: { apiToken: string }) {
  const [overview, setOverview] = useState<DatasetOverview | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetchDatasetOverview(apiToken)
      .then((payload) => { if (active) setOverview(payload); })
      .catch((caught) => { if (active) setError(caught instanceof ApiError ? caught.message : "无法读取数据概览。"); });
    return () => { active = false; };
  }, [apiToken]);

  return (
    <>
      <PageHeader
        eyebrow="DATA CENTER · PROVENANCE FIRST"
        icon="dataset"
        title="先看来源、质量和字段，再使用数据"
        description="数据中心展示固定种子、文件哈希、字段用途、分布与脱敏预览；没有隐式上传或生产连接。"
        badges={<><StatusPill tone="safe">只读</StatusPill><StatusPill>SHA-256</StatusPill><StatusPill tone="warn">合成数据</StatusPill></>}
      />
      <TruthBanner>当前唯一数据源是内置合成库。文件上传和生产数据库连接需要单独完成文件安全与连接威胁建模，因此仍保持关闭。</TruthBanner>
      <ErrorBanner message={error} />
      {!overview && !error && <LoadingState label="正在校验本地数据来源与完整性" />}

      {overview && (
        <>
          <section className="panel">
            <PanelHeader index="01" title="数据资产概览" description={`${overview.name} · ${overview.generator_version} · seed=${overview.seed}`} action={<HashPill value={overview.data_hash} label="数据" />} />
            <div className="metric-grid metric-grid-4">
              <MetricCard label="记录数" value={overview.profile.row_count.toLocaleString("zh-CN")} detail={`${overview.profile.date_start} 至 ${overview.profile.date_end}`} />
              <MetricCard label="标签率" value={formatPercent(overview.profile.positive_rate)} detail={`${overview.profile.positive_count} 个合成正样本`} tone="warn" />
              <MetricCard label="平均月收入" value={`¥${overview.profile.average_monthly_income.toLocaleString("zh-CN", { maximumFractionDigits: 0 })}`} detail="合成统计，不代表客群" />
              <MetricCard label="关键字段缺失" value={overview.profile.missing_cells} detail="由数据库约束与启动校验保证" tone="safe" />
            </div>
            <div className="distribution-grid">
              {Object.entries(overview.distributions).map(([dimension, items]) => (
                <div className="chart-card" key={dimension}>
                  <div className="chart-title"><span>{fieldLabels[dimension] ?? dimension}</span><small>样本分布</small></div>
                  <HorizontalBars ariaLabel={`${fieldLabels[dimension] ?? dimension}分布`} data={items.map((item) => ({ label: item.key, value: item.count, display: formatPercent(item.share, 1) }))} />
                </div>
              ))}
            </div>
          </section>

          <section className="panel">
            <PanelHeader index="02" title="字段字典与数据等级" description="字段用途由服务端目录定义；L3 标识只用于脱敏验证。" action={<StatusPill tone="safe"><Icon name="shield" />PII 不进模型</StatusPill>} />
            <div className="table-wrap schema-table">
              <table>
                <thead><tr><th>字段</th><th>名称</th><th>类型</th><th>等级</th><th>允许用途</th><th>预览</th></tr></thead>
                <tbody>{overview.schema_fields.map((field) => (
                  <tr key={field.key}>
                    <td><code>{field.key}</code></td><td>{field.label}</td><td>{field.data_type}</td>
                    <td><StatusPill tone={field.classification === "L3_identifier" ? "warn" : "safe"}>{field.classification}</StatusPill></td>
                    <td className="wrap-cell">{field.usage}</td><td>{field.masked_in_preview ? "强制脱敏" : "可见"}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </section>

          <section className="panel">
            <PanelHeader index="03" title="脱敏数据预览" description="仅展示 8 行；姓名、手机号与邮箱由服务端处理后返回。" action={<button type="button" className="secondary-button" disabled><Icon name="download" />明文导出已禁用</button>} />
            <DataTable columns={overview.preview_columns} rows={overview.preview_rows} />
            <div className="notice-list">{overview.notices.map((notice) => <div key={notice}><Icon name="shield" /><span>{notice}</span></div>)}</div>
          </section>
        </>
      )}
    </>
  );
}
