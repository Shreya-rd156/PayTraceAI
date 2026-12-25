"use client";

import Link from "next/link";
import { CaseTable } from "@/components/CaseTable";
import { CaseTypeChart } from "@/components/CaseTypeChart";
import { DemoButton } from "@/components/DemoButton";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorMessage, Loading } from "@/components/States";
import { StatStrip } from "@/components/StatStrip";
import type { Dashboard } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function DashboardPage() {
  const { data, error, reload } = useApi<Dashboard>("/dashboard");

  return (
    <>
      <PageHeader
        title="Dashboard"
        text="Orders, gateway payments and bank settlements that don't match"
      >
        <DemoButton />
      </PageHeader>
      {error && <ErrorMessage message={error} onRetry={reload} />}
      {!data && !error && <Loading />}
      {data && (
        <div className="space-y-5">
          <StatStrip dashboard={data} />
          <div className="grid items-start gap-5 xl:grid-cols-[2fr_3fr]">
            <section className="card">
              <h2 className="mb-3 text-lg font-bold">Open cases by type</h2>
              {data.by_type.length ? (
                <CaseTypeChart rows={data.by_type} />
              ) : (
                <EmptyState
                  title="No open cases"
                  text="Every payment matches, or the data is not loaded yet."
                />
              )}
            </section>
            <section className="card">
              <div className="mb-3 flex items-baseline justify-between">
                <h2 className="text-lg font-bold">Recent cases</h2>
                <Link href="/cases" className="font-semibold text-link">
                  View all cases
                </Link>
              </div>
              {data.recent.length ? (
                <CaseTable cases={data.recent} />
              ) : (
                <EmptyState
                  title="No cases yet"
                  text="Load the sample data, or try a broken payment."
                />
              )}
            </section>
          </div>
        </div>
      )}
    </>
  );
}
