/**
 * Typed client for the placement API (types generated from the OpenAPI schema).
 *
 * - Every error is an {@link ApiError} carrying the RFC 7807 problem `code`.
 * - Requests time out; network failures, 502-504 and 429 are retried with
 *   exponential backoff, but only for requests the server treats as
 *   idempotent (GETs, answers and finishing are idempotent by design).
 */
import type { components } from "./api-schema";

type Schemas = components["schemas"];
export type Session = Schemas["SessionOut"];
export type StartResult = Schemas["StartResponse"];
export type Question = Schemas["QuestionOut"];
export type ResultResponse = Schemas["ResultResponse"];
export type ResultData = Schemas["ResultOut"];
export type Card = Schemas["CardOut"];
export type Meta = Schemas["MetaResponse"];
export type AdminSessions = Schemas["AdminSessionsResponse"];
export type Exposure = Schemas["ExposureOut"];
export type Token = Schemas["TokenResponse"];
export type Share = Schemas["ShareOut"];
export type Verified = Schemas["VerifyOut"];
export type ErrorCard = Schemas["ErrorCardOut"];
export type DomainScore = Schemas["DomainScoreOut"];
export type Lang = "tr" | "en";

export interface Problem {
  type?: string;
  title?: string;
  status: number;
  code: string;
  detail?: string;
  request_id?: string;
  [extension: string]: unknown;
}

export class ApiError extends Error {
  readonly problem: Problem;

  constructor(problem: Problem) {
    super(problem.detail ?? problem.title ?? problem.code);
    this.name = "ApiError";
    this.problem = problem;
  }

  get code(): string {
    return this.problem.code;
  }

  get status(): number {
    return this.problem.status;
  }
}

export const NETWORK_ERROR = "network-error";
const RETRYABLE_STATUS = new Set([429, 502, 503, 504]);

export interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  token?: string | null;
  body?: unknown;
  headers?: Record<string, string>;
  retries?: number;
  timeoutMs?: number;
  signal?: AbortSignal;
}

export interface ClientConfig {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  sleep?: (ms: number) => Promise<void>;
}

const defaultSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

function newRequestId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID().replaceAll("-", "")
    : Math.random().toString(16).slice(2).padEnd(16, "0");
}

async function toProblem(response: Response): Promise<Problem> {
  try {
    const body = (await response.json()) as Partial<Problem>;
    if (typeof body.code === "string") return { ...body, status: response.status, code: body.code };
  } catch {
    /* not JSON */
  }
  return { status: response.status, code: `http-${response.status}`, title: response.statusText };
}

export function createClient(config: ClientConfig = {}) {
  const baseUrl = config.baseUrl ?? "";
  const fetchImpl = config.fetchImpl ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
  const sleep = config.sleep ?? defaultSleep;

  async function raw(path: string, options: RequestOptions = {}): Promise<Response> {
    const { method = "GET", token, body, retries = method === "GET" ? 2 : 0, timeoutMs = 15_000 } = options;
    const headers: Record<string, string> = {
      Accept: "application/json",
      "X-Request-ID": newRequestId(),
      ...options.headers,
    };
    if (token) headers.Authorization = `Bearer ${token}`;
    if (body !== undefined) headers["Content-Type"] = "application/json";

    for (let attempt = 0; ; attempt += 1) {
      const timeout = AbortSignal.timeout(timeoutMs);
      const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
      let response: Response | null = null;
      try {
        response = await fetchImpl(baseUrl + path, {
          method,
          headers,
          body: body === undefined ? undefined : JSON.stringify(body),
          signal,
          cache: "no-store",
        });
      } catch (error) {
        if (options.signal?.aborted) throw error;
        if (attempt >= retries) throw new ApiError({ status: 0, code: NETWORK_ERROR, title: String(error) });
      }
      if (response !== null) {
        if (response.ok) return response;
        if (!RETRYABLE_STATUS.has(response.status) || attempt >= retries) {
          throw new ApiError(await toProblem(response));
        }
        const retryAfter = Number(response.headers.get("retry-after"));
        if (Number.isFinite(retryAfter) && retryAfter > 0) {
          await sleep(Math.min(retryAfter, 10) * 1000);
          continue;
        }
      }
      await sleep(Math.min(250 * 2 ** attempt, 4000) + Math.random() * 100);
    }
  }

  async function json<T>(path: string, options?: RequestOptions): Promise<T> {
    const response = await raw(path, options);
    return (await response.json()) as T;
  }

  return {
    raw,
    meta: () => json<Meta>("/api/meta"),
    start: (body: {
      device_id?: string;
      google_credential?: string;
      mode?: "adaptive" | "fixed";
      resume?: boolean;
      force_new?: boolean;
      resume_token?: string | null;
    }) => json<StartResult>("/api/test/start", { method: "POST", body }),
    session: (token: string, sessionId: string) =>
      json<Session>(`/api/test/session/${encodeURIComponent(sessionId)}`, { token }),
    question: (token: string, itemId: string) =>
      json<Question>(`/api/test/question/${encodeURIComponent(itemId)}`, { token }),
    answer: (
      token: string,
      body: {
        position: number;
        item_id: string;
        option_id: string;
        response_time_ms: number;
        confirm_stage_end?: boolean;
        play_count?: number | null;
      },
    ) => json<Session>("/api/test/answer", { method: "POST", token, body, retries: 2 }),
    finish: (token: string, abandon: boolean) =>
      json<Session>("/api/test/finish", { method: "POST", token, body: { abandon }, retries: 2 }),
    result: (token: string, sessionId: string, lang: Lang) =>
      json<ResultResponse>(`/api/test/result/${encodeURIComponent(sessionId)}?lang=${lang}`, { token }),
    resultFile: async (token: string, sessionId: string, lang: Lang, kind: "pdf" | "markdown") => {
      const response = await raw(`/api/test/result/${encodeURIComponent(sessionId)}/${kind}?lang=${lang}`, { token });
      return response.blob();
    },
    audio: async (token: string, itemId: string) =>
      (await raw(`/api/test/audio/${encodeURIComponent(itemId)}`, { token, headers: { Accept: "audio/*" } })).blob(),
    share: (token: string, sessionId: string) =>
      json<Share>(`/api/results/${encodeURIComponent(sessionId)}/share`, { method: "POST", token, body: { consent: true } }),
    revokeShare: async (token: string, sessionId: string) => {
      await raw(`/api/results/${encodeURIComponent(sessionId)}/share`, { method: "DELETE", token, retries: 2 });
    },
    adminLogin: (password: string) => json<Token>("/api/admin/login", { method: "POST", body: { password } }),
    adminSessions: (token: string, limit: number, offset: number) =>
      json<AdminSessions>(`/api/admin/sessions?limit=${limit}&offset=${offset}`, { token }),
    adminExposure: (token: string) => json<Exposure[]>("/api/admin/exposure", { token }),
    adminExport: async (token: string, kind: "sessions" | "responses") =>
      (await raw(`/api/admin/export/${kind}.csv`, { token })).blob(),
  };
}

export type ApiClient = ReturnType<typeof createClient>;
export const api = createClient();
