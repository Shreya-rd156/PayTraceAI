"use client";

import { ErrorMessage } from "@/components/States";

/** Next.js shows this page if a component crashes. */
export default function ErrorPage() {
  return (
    <ErrorMessage
      message="This page could not be shown."
      onRetry={() => window.location.reload()}
    />
  );
}
