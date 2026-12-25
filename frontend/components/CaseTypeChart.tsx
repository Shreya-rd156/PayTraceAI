import { TYPE_LABELS } from "@/lib/format";
import type { Dashboard } from "@/lib/types";

/** A bar chart made of plain HTML, so it needs no chart library. */
export function CaseTypeChart({ rows }: { rows: Dashboard["by_type"] }) {
  const largest = Math.max(...rows.map((row) => row.count));
  return (
    <ul className="space-y-3.5">
      {rows.map(({ case_type, count }) => (
        <li key={case_type}>
          <div className="mb-1 flex justify-between">
            <span>{TYPE_LABELS[case_type]}</span>
            <strong>{count}</strong>
          </div>
          <div
            className="h-3 rounded-r-[3px] bg-gold-deep"
            style={{ width: `${(count / largest) * 100}%` }}
          />
        </li>
      ))}
    </ul>
  );
}
