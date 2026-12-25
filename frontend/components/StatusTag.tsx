import { STATUS_LABELS } from "@/lib/format";
import type { CaseStatus } from "@/lib/types";

const COLORS: Record<CaseStatus, string> = {
  open: "border border-line text-muted",
  investigating: "bg-tint text-link",
  awaiting_approval: "bg-waiting text-waiting-ink",
  needs_manual_review: "bg-problem-soft text-problem",
  resolved: "bg-done-soft text-done",
  rejected: "border border-problem text-problem",
};

export function StatusTag({ status }: { status: CaseStatus }) {
  return (
    <span
      className={`inline-block rounded-md px-2.5 py-1 text-sm font-semibold whitespace-nowrap ${COLORS[status]}`}
    >
      {STATUS_LABELS[status]}
    </span>
  );
}
