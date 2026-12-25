"use client";

import { EvaluationTable } from "@/components/EvaluationTable";
import { PageHeader } from "@/components/PageHeader";
import { ErrorMessage, Loading } from "@/components/States";
import type { Evaluation } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const SPLITS = [
  {
    key: "test",
    title: "Final test",
    text: "40 cases held back until the end. These are the numbers to trust.",
  },
  {
    key: "dev",
    title: "Development",
    text: "60 cases used while improving the prompt, so expect higher scores.",
  },
] as const;

export default function EvaluationPage() {
  const { data, error, reload } = useApi<Evaluation[]>("/evaluation");

  return (
    <>
      <PageHeader
        title="Evaluation"
        text="Three methods on the same cases, compared on accuracy, cost and time"
      />
      {error && <ErrorMessage message={error} onRetry={reload} />}
      {!data && !error && <Loading />}
      {data && (
        <div className="grid items-start gap-5 lg:grid-cols-2">
          {SPLITS.map(({ key, title, text }) => (
            <section key={key} className="card">
              <h2 className="text-lg font-bold">{title}</h2>
              <p className="mb-4 text-muted">{text}</p>
              <EvaluationTable
                results={data.filter((item) => item.split === key)}
              />
            </section>
          ))}
          <p className="text-muted lg:col-span-2">
            An answer counts as correct only if the cause and the action are
            both right. With 40 test cases, one case is worth 2.5 points, so
            small differences prove little. Runs with the free fake model are
            never shown here.
          </p>
        </div>
      )}
    </>
  );
}
