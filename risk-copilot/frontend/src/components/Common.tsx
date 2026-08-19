import { ReactNode, useMemo, useState } from "react";

import { Icon, type IconName } from "./Icons";

export const fieldLabels: Record<string, string> = {
  id: "记录 ID",
  application_date: "申请日期",
  channel: "渠道",
  product_type: "产品类型",
  interest_rate_tier: "利率分层",
  age: "年龄",
  age_group: "年龄分组",
  monthly_income: "月收入",
  serious_dlqin_2yrs: "两年严重逾期",
  customer_name: "姓名（脱敏）",
  phone: "手机号（脱敏）",
  email: "邮箱（脱敏）",
  application_count: "申请量",
  serious_delinquency_rate: "两年严重逾期率",
  average_monthly_income: "平均月收入",
};

export function formatPercent(value: number, digits = 2): string {
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatValue(column: string, value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (
    column.includes("rate") ||
    column.includes("auc") ||
    column.includes("ks") ||
    column.includes("psi")
  ) {
    return typeof value === "number" ? formatPercent(value) : String(value);
  }
  if (column.includes("income") && typeof value === "number") {
    return `¥${value.toLocaleString("zh-CN", { maximumFractionDigits: 2 })}`;
  }
  if (typeof value === "number") return value.toLocaleString("zh-CN", { maximumFractionDigits: 6 });
  return String(value);
}

export function PageHeader({
  eyebrow,
  icon,
  title,
  description,
  badges,
}: {
  eyebrow: string;
  icon: IconName;
  title: string;
  description: string;
  badges?: ReactNode;
}) {
  return (
    <header className="workspace-header">
      <div>
        <div className="eyebrow"><Icon name={icon} />{eyebrow}</div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {badges && <div className="header-badges">{badges}</div>}
    </header>
  );
}

export function TruthBanner({ children, label = "事实边界" }: { children: ReactNode; label?: string }) {
  return (
    <div className="truth-banner" role="note">
      <strong>{label}</strong>
      <span>{children}</span>
    </div>
  );
}

export function PanelHeader({
  index,
  title,
  description,
  action,
  done = false,
}: {
  index: string;
  title: string;
  description: string;
  action?: ReactNode;
  done?: boolean;
}) {
  return (
    <div className="section-heading">
      <div>
        <span className={`step-index ${done ? "done" : ""}`}>{done ? "✓" : index}</span>
        <div><h2>{title}</h2><p>{description}</p></div>
      </div>
      {action}
    </div>
  );
}

export function MetricCard({
  label,
  value,
  detail,
  tone = "default",
}: {
  label: string;
  value: ReactNode;
  detail?: ReactNode;
  tone?: "default" | "safe" | "warn" | "danger";
}) {
  return (
    <div className={`metric-card metric-${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      {detail && <small>{detail}</small>}
    </div>
  );
}

export function StatusPill({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "safe" | "warn" | "danger" | "neutral";
}) {
  return <span className={`status-pill status-${tone}`}>{children}</span>;
}

export function ErrorBanner({ message }: { message: string }) {
  if (!message) return null;
  return <div className="message error-message" role="alert"><b>请求未完成</b><span>{message}</span></div>;
}

export function LoadingState({ label = "正在运行本地计算" }: { label?: string }) {
  return <div className="loading-state"><span className="spinner" />{label}</div>;
}

export function HashPill({ value, label = "HASH" }: { value: string; label?: string }) {
  return <span className="hash-pill" title={value}>{label} {value.slice(0, 12)}…</span>;
}

export function Findings({ items, title = "确定性结论" }: { items: string[]; title?: string }) {
  return (
    <div className="findings-card">
      <div className="findings-title"><Icon name="spark" />{title}</div>
      <ol>{items.map((item) => <li key={item}>{item}</li>)}</ol>
    </div>
  );
}

export function DataTable({
  columns,
  rows,
  labels = fieldLabels,
}: {
  columns: string[];
  rows: Array<Record<string, unknown>>;
  labels?: Record<string, string>;
}) {
  const [sortColumn, setSortColumn] = useState(columns[0] ?? "");
  const [descending, setDescending] = useState(false);
  const sortedRows = useMemo(() => {
    const copy = [...rows];
    copy.sort((left, right) => {
      const a = left[sortColumn];
      const b = right[sortColumn];
      const value = typeof a === "number" && typeof b === "number"
        ? a - b
        : String(a ?? "").localeCompare(String(b ?? ""), "zh-CN");
      return descending ? -value : value;
    });
    return copy;
  }, [descending, rows, sortColumn]);

  const sort = (column: string) => {
    if (column === sortColumn) setDescending((value) => !value);
    else {
      setSortColumn(column);
      setDescending(false);
    }
  };

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column}>
                <button type="button" onClick={() => sort(column)}>
                  {labels[column] ?? column}
                  {sortColumn === column ? (descending ? " ↓" : " ↑") : ""}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sortedRows.map((row, index) => (
            <tr key={`${String(row.id ?? row[columns[0] ?? ""])}-${index}`}>
              {columns.map((column) => <td key={column}>{formatValue(column, row[column])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
