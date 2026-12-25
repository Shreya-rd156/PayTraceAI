"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";

export function DemoButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const { case_id } = await api<{ case_id: number }>("/demo", {});
      router.push(`/cases/${case_id}`);
    } catch (problem) {
      setError(errorMessage(problem));
      setBusy(false);
    }
  }

  return (
    <div>
      <button onClick={start} disabled={busy} className="button">
        {busy ? "Creating a payment" : "Try a broken payment"}
      </button>
      {error && (
        <p role="alert" className="mt-2 max-w-xs text-sm text-problem">
          {error}
        </p>
      )}
    </div>
  );
}
