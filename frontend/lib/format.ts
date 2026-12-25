import type { CaseStatus, CaseType } from "./types";

const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
});

/** Money stays an integer everywhere. It becomes rupees only for display. */
export function money(paise: number): string {
  return rupees.format(paise / 100);
}

export function dateTime(value: string): string {
  return new Date(value).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function dollars(micro: number): string {
  return `$${(micro / 1_000_000).toFixed(4)}`;
}

export const TYPE_LABELS: Record<CaseType, string> = {
  duplicate_payment: "Duplicate payment",
  missing_confirmation: "Missing confirmation",
  wrong_amount: "Wrong amount",
  late_settlement: "Late settlement",
  partial_refund: "Partial refund",
  missing_order: "Missing order",
  unknown: "Not identified",
};

export const STATUS_LABELS: Record<CaseStatus, string> = {
  open: "Needs investigation",
  investigating: "Investigating",
  awaiting_approval: "Awaiting approval",
  needs_manual_review: "Not sure",
  resolved: "Resolved",
  rejected: "Rejected",
};

/** Turn "proposal_approved" into "Proposal approved". */
export function sentence(value: string): string {
  const words = value.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
