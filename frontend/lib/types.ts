// These types match backend/app/schemas.py.

export type CaseType =
  | "duplicate_payment"
  | "missing_confirmation"
  | "wrong_amount"
  | "late_settlement"
  | "partial_refund"
  | "missing_order"
  | "unknown";

export type CaseStatus =
  | "open"
  | "investigating"
  | "awaiting_approval"
  | "needs_manual_review"
  | "resolved"
  | "rejected";

export type Session = { email: string | null };

export type Case = {
  id: number;
  order_ref: string;
  gateway_ref: string | null;
  case_type: CaseType;
  status: CaseStatus;
  amount_at_risk_paise: number;
  is_demo: boolean;
  created_at: string;
};

export type CaseList = {
  cases: Case[];
  total: number;
  page: number;
  page_size: number;
};

export type Dashboard = {
  money_at_risk_paise: number;
  open_cases: number;
  awaiting_approval: number;
  not_sure: number;
  by_type: { case_type: CaseType; count: number }[];
  recent: Case[];
};

export type Order = {
  id: string;
  amount_paise: number;
  refunded_paise: number;
  status: string;
  customer_note: string | null;
  created_at: string;
};

export type Transaction = {
  id: string;
  kind: "payment" | "refund";
  amount_paise: number;
  status: "pending" | "captured" | "failed";
  created_at: string;
};

export type Settlement = {
  id: string;
  gateway_ref: string;
  amount_paise: number;
  settled_at: string;
};

export type Proposal = {
  id: number;
  source: "rules" | "agent";
  cause: CaseType;
  evidence_ids: string[];
  action: string;
  target_id: string | null;
  amount_paise: number;
  needs_review: boolean;
  explanation: string;
  decision: "pending" | "approved" | "rejected";
};

export type Run = {
  id: number;
  status: "running" | "completed" | "failed";
  model: string;
  attempts: number;
  llm_calls: number;
  tokens: number;
  cost_micro_usd: number;
  error: string | null;
};

export type Step = {
  step_number: number;
  name: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  duration_ms: number;
};

export type AuditEntry = {
  id: number;
  actor: string;
  event: string;
  created_at: string;
};

export type CaseDetail = {
  case: Case;
  order: Order | null;
  transactions: Transaction[];
  settlements: Settlement[];
  proposal: Proposal | null;
  run: Run | null;
  steps: Step[];
  audit: AuditEntry[];
};

export type Evaluation = {
  method: "rules" | "single_prompt" | "agent";
  split: "dev" | "test";
  model: string;
  case_count: number;
  correct_count: number;
  cost_micro_usd: number;
  duration_ms: number;
  created_at: string;
};
