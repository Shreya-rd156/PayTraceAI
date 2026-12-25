"use client";

import { useParams } from "next/navigation";
import { AgentTimeline } from "@/components/AgentTimeline";
import { ApprovalPanel } from "@/components/ApprovalPanel";
import { PageHeader } from "@/components/PageHeader";
import { RecordComparison } from "@/components/RecordComparison";
import { ErrorMessage, Loading } from "@/components/States";
import { StatusTag } from "@/components/StatusTag";
import { dateTime, money, sentence, TYPE_LABELS } from "@/lib/format";
import type { CaseDetail } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const isInvestigating = (detail: CaseDetail) =>
  detail.case.status === "investigating";

export default function CasePage() {
  const { id } = useParams<{ id: string }>();
  const { data, error, reload } = useApi<CaseDetail>(
    `/cases/${encodeURIComponent(id)}`,
    isInvestigating,
  );

  if (error) return <ErrorMessage message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading case" />;

  return (
    <>
      <PageHeader
        title={
          <>
            {TYPE_LABELS[data.case.case_type]}{" "}
            <span className="font-mono text-[22px] break-all">
              {data.case.order_ref}
            </span>
          </>
        }
        text={`${money(data.case.amount_at_risk_paise)} at risk`}
      >
        <StatusTag status={data.case.status} />
      </PageHeader>
      <div className="space-y-5">
        <RecordComparison detail={data} />
        <div className="grid items-start gap-5 xl:grid-cols-2">
          <section className="card xl:order-2">
            <h2 className="mb-3 text-lg font-bold">Proposed correction</h2>
            <ApprovalPanel detail={data} onChange={reload} />
          </section>
          <section className="card">
            <h2 className="mb-3 text-lg font-bold">Agent steps</h2>
            <AgentTimeline run={data.run} steps={data.steps} />
          </section>
        </div>
        <section className="card">
          <h2 className="mb-3 text-lg font-bold">Audit log</h2>
          <ul className="space-y-2">
            {data.audit.map((entry) => (
              <li key={entry.id} className="flex flex-wrap gap-x-3">
                <span className="w-36 text-muted">
                  {dateTime(entry.created_at)}
                </span>
                <span className="font-semibold">{sentence(entry.event)}</span>
                <span className="text-muted">by {entry.actor}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}
