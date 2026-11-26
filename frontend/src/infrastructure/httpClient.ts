import type { z } from "zod";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export type FetchFn = (input: string, init?: RequestInit) => Promise<Response>;

export const defaultFetch: FetchFn = (input, init) => fetch(input, init);

/** FastAPI puts a human-readable message in `detail` (string) for HTTPExceptions. */
async function errorMessage(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (typeof body === "object" && body !== null && "detail" in body) {
      const detail = (body as { detail: unknown }).detail;
      if (typeof detail === "string") return detail;
    }
  } catch {
    // body is not JSON: fall through to the generic message
  }
  return `Server responded with status ${response.status}.`;
}

/** Template Method: one place for network errors, HTTP errors and response validation. */
export async function requestJson<T>(
  fetchFn: FetchFn,
  url: string,
  schema: z.ZodType<T, unknown>,
  init?: RequestInit,
): Promise<T> {
  let response: Response;
  try {
    response = await fetchFn(url, init);
  } catch {
    throw new ApiError("Cannot reach the server.");
  }
  if (!response.ok) {
    throw new ApiError(await errorMessage(response), response.status);
  }
  const parsed = schema.safeParse(await response.json());
  if (!parsed.success) {
    throw new ApiError("Server returned an unexpected response format.");
  }
  return parsed.data;
}

export const postJson = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
