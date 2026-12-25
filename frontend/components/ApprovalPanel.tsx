"use client";

import Link from "next/link";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { money, TYPE_LABELS } from "@/lib/format";
import type { CaseDetail, Proposal } from "@/lib/types";
import { useSession } from "./SessionProvider";

function actionTitle({ action, amount_paise }: Proposal): string {
  const amount = money(amount_paise);
  switch (action) {
    case "refund_payment":
      return `Refund ${amount} to the customer`;
    case "mark_order_paid":
      return "Mark this order as paid";
    case "record_refund":
      return `Record the ${amount} refund on this order`;
    case "create_missing_order":
      return `Create the missing order for ${amount}`;
    case "wait_for_settlement":
      return `Wait for the bank to settle ${amount}`;
    default:
      return "A person needs to check this case";
  }
}

export function ApprovalPanel({
  detail,
  onChange,
}: {
  detail: CaseDetail;
  onChange: () => void;
}) {
  const session = useSession();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { proposal } = detail;
  const { id, status } = detail.case;
  const loggedIn = session.email !== null;

  async function send(path: string) {
    setBusy(true);
    setError(null);
    try {
      await api(path, {});
      onChange();
    } catch (problem) {
      setError(errorMessage(problem));
    } finally {
      setBusy(false);
    }
  }

  const canInvestigate = status === "open" || status === "needs_manual_review";
  const canDecide =
    proposal?.decision === "pending" && status !== "investigating";
  const notSure = proposal?.action === "manual_review";

  return (
    <div>
      {proposal ? (
        <>
          <p className="text-xl leading-snug font-semibold">
            {actionTitle(proposal)}
          </p>
          <p className="mt-2">{proposal.explanation}</p>
          <dl className="mt-4 space-y-2">
            <Detail label="Cause">
              {proposal.cause === "unknown"
                ? "Not sure, the evidence is weak"
                : TYPE_LABELS[proposal.cause]}
            </Detail>
            <Detail label="Found by">
              {proposal.source === "rules" ? "SQL rules" : "AI agent"}
            </Detail>
            {proposal.needs_review && (
              <Detail label="Attention">
                Please review this one carefully
              </Detail>
            )}
          </dl>
          <h3 className="mt-4 mb-1.5 text-muted">Evidence</h3>
          <ul className="flex flex-wrap gap-2">
            {proposal.evidence_ids.map((item) => (
              <li
                key={item}
                className="rounded-md bg-tint px-2.5 py-1 font-mono text-[13px] font-semibold break-all text-link"
              >
                {item}
              </li>
            ))}
            {proposal.evidence_ids.length === 0 && <li>None</li>}
          </ul>
        </>
      ) : (
        <p>
          {status === "investigating"
            ? "The agent is looking at the records. This page updates by itself."
            : "The SQL rules could not explain this case, so it needs the agent."}
        </p>
      )}

      {proposal?.decision === "approved" && (
        <p className="mt-5 font-semibold text-done">Approved and applied.</p>
      )}
      {proposal?.decision === "rejected" && (
        <p className="mt-5 font-semibold text-problem">
          Closed without a correction.
        </p>
      )}

      {(canDecide || canInvestigate) &&
        (loggedIn ? (
          <div className="mt-5 flex flex-wrap gap-3">
            {canDecide && !notSure && (
              <button
                disabled={busy}
                onClick={() => send(`/proposals/${proposal.id}/approve`)}
                className="button"
              >
                Approve correction
              </button>
            )}
            {canInvestigate && (
              <button
                disabled={busy}
                onClick={() => send(`/cases/${id}/investigate`)}
                className="button"
              >
                {proposal ? "Investigate again" : "Investigate with the agent"}
              </button>
            )}
            {canDecide && (
              <button
                disabled={busy}
                onClick={() => send(`/proposals/${proposal.id}/reject`)}
                className="button button-reject"
              >
                {notSure ? "Close without a correction" : "Reject"}
              </button>
            )}
          </div>
        ) : (
          !session.loading && (
            <p className="mt-5 text-muted">
              Nothing changes until a reviewer approves it.{" "}
              <Link
                href="/login"
                className="font-semibold text-link underline underline-offset-4"
              >
                Log in to decide
              </Link>
            </p>
          )
        ))}
      {error && (
        <p role="alert" className="mt-3 font-semibold text-problem">
          {error}
        </p>
      )}
    </div>
  );
}

function Detail({ label, children }: { label: string; children: string }) {
  return (
    <div className="flex gap-3">
      <dt className="w-24 shrink-0 text-muted">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}
