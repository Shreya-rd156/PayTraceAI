"use client";

import { useState } from "react";
import { CaseFilters, NO_FILTERS } from "@/components/CaseFilters";
import { CaseTable } from "@/components/CaseTable";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorMessage, Loading } from "@/components/States";
import type { CaseList } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function CasesPage() {
  const [filters, setFilters] = useState(NO_FILTERS);
  const [page, setPage] = useState(1);

  // Leave out empty filters: the backend rejects an empty status.
  const query = new URLSearchParams({ page: String(page) });
  for (const [key, value] of Object.entries(filters)) {
    if (value) query.set(key, value);
  }
  const { data, error, reload } = useApi<CaseList>(`/cases?${query}`);
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <>
      <PageHeader
        title="Cases"
        text="Every payment that needed a closer look"
      />
      <CaseFilters
        filters={filters}
        onChange={(next) => {
          setFilters(next);
          setPage(1);
        }}
      />
      {error && <ErrorMessage message={error} onRetry={reload} />}
      {!data && !error && <Loading />}
      {data && (
        <section className="card">
          <p role="status" className="mb-3 text-muted">
            {data.total} {data.total === 1 ? "case" : "cases"}
          </p>
          {data.cases.length ? (
            <CaseTable cases={data.cases} />
          ) : (
            <EmptyState
              title="No cases found"
              text="Try a different search, or clear the filters."
            />
          )}
          {pages > 1 && (
            <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-4">
              <button
                disabled={page === 1}
                onClick={() => setPage(page - 1)}
                className="button"
              >
                Previous
              </button>
              <span>
                Page {page} of {pages}
              </span>
              <button
                disabled={page >= pages}
                onClick={() => setPage(page + 1)}
                className="button"
              >
                Next
              </button>
            </div>
          )}
        </section>
      )}
    </>
  );
}
