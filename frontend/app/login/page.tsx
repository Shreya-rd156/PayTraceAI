"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { PageHeader } from "@/components/PageHeader";
import { useSession } from "@/components/SessionProvider";
import { api, errorMessage } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const { reload } = useSession();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function logIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api("/auth/login", {
        email: form.get("email"),
        password: form.get("password"),
      });
      reload();
      router.push("/cases");
    } catch (problem) {
      setError(errorMessage(problem));
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <PageHeader
        title="Reviewer login"
        text="Only reviewers can approve or reject a correction"
      />
      <form onSubmit={logIn} className="card space-y-4">
        <label className="block font-medium">
          Email
          <input
            name="email"
            type="email"
            autoComplete="username"
            required
            className="field mt-1 font-normal"
          />
        </label>
        <label className="block font-medium">
          Password
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            required
            className="field mt-1 font-normal"
          />
        </label>
        {error && (
          <p role="alert" className="font-semibold text-problem">
            {error}
          </p>
        )}
        <button disabled={busy} className="button w-full">
          {busy ? "Logging in" : "Log in"}
        </button>
      </form>
    </div>
  );
}
