export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

export const SIGNED_OUT = "reliefops:signed-out";

function csrfToken(): string {
  return /(?:^|;\s*)reliefops_csrf=([^;]*)/.exec(document.cookie)?.[1] ?? "";
}

export async function api<T>(
  path: string,
  { method = "GET", body, headers = {} }: {
    method?: string; body?: unknown; headers?: Record<string, string>;
  } = {},
): Promise<T> {
  const isForm = body instanceof FormData;
  if (method !== "GET") headers = { ...headers, "X-CSRF-Token": csrfToken() };
  if (body !== undefined && !isForm) headers = { ...headers, "Content-Type": "application/json" };
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      credentials: "same-origin",
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && path !== "/auth/login") {
      window.dispatchEvent(new Event(SIGNED_OUT));
    }
    const error = data?.error ?? {};
    const fields = (error.fields as { field: string[]; message: string }[] | undefined)
      ?.map((f) => `${f.field.slice(1).join(".")}: ${f.message}`)
      .join("; ");
    throw new ApiError(
      response.status,
      [error.message ?? "Something went wrong.", fields].filter(Boolean).join(" "),
      error,
    );
  }
  return data as T;
}
