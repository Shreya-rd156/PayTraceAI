export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

/** Send one request to the backend and return its JSON answer. */
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const options: RequestInit =
    body === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        };

  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new ApiError("Cannot reach the server. Check your connection.", 0);
  }

  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    const message =
      typeof problem?.detail === "string"
        ? problem.detail
        : "The server is not ready. It may be waking up, so try again soon.";
    throw new ApiError(message, response.status);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

/** Turn any error into a message a person can read. */
export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}
