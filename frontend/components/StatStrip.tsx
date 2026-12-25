import { money } from "@/lib/format";
import type { Dashboard } from "@/lib/types";

export function StatStrip({ dashboard }: { dashboard: Dashboard }) {
  const stats = [
    {
      label: "Money at risk",
      value: money(dashboard.money_at_risk_paise),
      style: "col-span-2 lg:col-span-1 [&_strong]:text-problem",
    },
    { label: "Open cases", value: dashboard.open_cases, style: "" },
    {
      label: "Awaiting approval",
      value: dashboard.awaiting_approval,
      style: "bg-waiting text-waiting-ink",
    },
    {
      label: "Not sure",
      value: dashboard.not_sure,
      style: "col-span-2 lg:col-span-1",
    },
  ];
  return (
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-[10px] border border-t-4 border-line border-t-gold bg-line lg:grid-cols-[1.5fr_1fr_1fr_1fr]">
      {stats.map(({ label, value, style }) => (
        <div key={label} className={`bg-card px-5 py-4 ${style}`}>
          <dt>{label}</dt>
          <dd>
            <strong className="text-3xl tracking-tight">{value}</strong>
          </dd>
        </div>
      ))}
    </dl>
  );
}
