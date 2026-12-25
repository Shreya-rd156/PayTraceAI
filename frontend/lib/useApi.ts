"use client";

import { useCallback, useEffect, useState } from "react";
import { api, errorMessage } from "./api";

type Result<T> = { path: string; data: T | null; error: string | null };

/**
 * Load data when a component appears, and again when the path changes.
 * If pollWhile returns true for the data, it loads again every 1.5 seconds.
 */
export function useApi<T>(path: string, pollWhile?: (data: T) => boolean) {
  const [result, setResult] = useState<Result<T> | null>(null);
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);

  useEffect(() => {
    // Ignore an answer that arrives after the user has moved on.
    let active = true;
    api<T>(path).then(
      (data) => active && setResult({ path, data, error: null }),
      (error) =>
        active && setResult({ path, data: null, error: errorMessage(error) }),
    );
    return () => {
      active = false;
    };
  }, [path, version]);

  const data = result?.data ?? null;
  const shouldPoll = data !== null && (pollWhile?.(data) ?? false);
  useEffect(() => {
    if (!shouldPoll) return;
    const timer = setInterval(reload, 1500);
    return () => clearInterval(timer);
  }, [shouldPoll, reload]);

  return {
    data,
    error: result?.error ?? null,
    loading: result === null || result.path !== path,
    reload,
  };
}
