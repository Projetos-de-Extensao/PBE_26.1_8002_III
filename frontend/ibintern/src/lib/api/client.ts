import type { ApiError } from "./types";

// ── Configuration ───────────────────────────────────────────────────
// Django dev server runs at 8000 by default
const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

// ── Token management (JWT access + refresh) ─────────────────────────
const ACCESS_KEY = "ibintern-access-token";
const REFRESH_KEY = "ibintern-refresh-token";

export function getAccessToken(): string | null {
  if (typeof window === "undefined" || typeof localStorage === "undefined") {
    return null;
  }
  return localStorage.getItem(ACCESS_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined" || typeof localStorage === "undefined") {
    return null;
  }
  return localStorage.getItem(REFRESH_KEY);
}

export function setTokens(access: string, refresh: string): void {
  if (typeof localStorage !== "undefined") {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  }
}

export function clearTokens(): void {
  if (typeof localStorage !== "undefined") {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
    // Also clear legacy store data
    localStorage.removeItem("ibmec-estagios-store");
  }
}

// ── Fetch wrapper ───────────────────────────────────────────────────
export class ApiRequestError extends Error {
  status: number;
  detail?: string;

  constructor({ status, message, detail }: ApiError) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.detail = detail;
  }
}

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
}

// Um único refresh em andamento por vez: a API gira e invalida o refresh token
// (ROTATE + BLACKLIST), então requisições simultâneas não podem renovar em paralelo.
let refreshEmAndamento: Promise<boolean> | null = null;

function tryRefreshToken(): Promise<boolean> {
  if (refreshEmAndamento) return refreshEmAndamento;

  const refresh = getRefreshToken();
  if (!refresh) return Promise.resolve(false);

  refreshEmAndamento = (async () => {
    try {
      const response = await fetch(`${BASE_URL}/auth/token/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
      });
      if (!response.ok) return false;
      const data = await response.json();
      setTokens(data.access, data.refresh ?? refresh);
      return true;
    } catch {
      return false;
    } finally {
      refreshEmAndamento = null;
    }
  })();
  return refreshEmAndamento;
}

/**
 * Monta uma mensagem legível a partir dos formatos de erro do DRF:
 * {detail}, {campo: ["msg"]}, {non_field_errors: [...]}, {campo: "msg"}.
 */
export function mensagemDeErro(body: Record<string, unknown>, status: number): string {
  const texto = (v: unknown): string | undefined => {
    if (typeof v === "string") return v;
    if (Array.isArray(v) && v.length > 0) return texto(v[0]);
    return undefined;
  };
  const direta =
    texto(body.detail) ?? texto(body.error) ?? texto(body.message) ?? texto(body.non_field_errors);
  if (direta) return direta;
  for (const [campo, valor] of Object.entries(body)) {
    const msg = texto(valor);
    if (msg && campo !== "code") return msg;
  }
  return `Erro ${status}`;
}

/** Faz a requisição com o token atual e, se receber 401, tenta renovar o token uma vez. */
async function requisitar(path: string, init: RequestInit): Promise<Response> {
  const comToken = (): RequestInit => {
    const token = getAccessToken();
    const headers = new Headers(init.headers);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return { ...init, headers };
  };

  const tinhaToken = !!getAccessToken();
  let response = await fetch(`${BASE_URL}${path}`, comToken());

  if (response.status === 401 && tinhaToken) {
    if (await tryRefreshToken()) {
      response = await fetch(`${BASE_URL}${path}`, comToken());
    }
    if (response.status === 401) {
      // Sessão expirada de verdade: limpa e volta para o login.
      clearTokens();
      if (typeof window !== "undefined") window.location.href = "/";
      throw new ApiRequestError({ status: 401, message: "Sessão expirada. Faça login novamente." });
    }
  }
  return response;
}

async function tratarResposta<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let body: Record<string, unknown> = {};
    try {
      body = await response.json();
    } catch {
      /* corpo não-JSON */
    }
    let message = mensagemDeErro(body, response.status);
    // Em erro interno, mostra o código da requisição para o suporte localizar no log.
    const requestId =
      (typeof body.request_id === "string" && body.request_id) ||
      response.headers.get("X-Request-ID");
    if (response.status >= 500 && requestId)
      message = `${message} (código: ${requestId.slice(0, 8)})`;
    throw new ApiRequestError({
      status: response.status,
      message,
      // `code` identifica fluxos especiais (ex.: "primeiro_acesso", "account_locked").
      detail: typeof body.code === "string" ? body.code : JSON.stringify(body),
    });
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, headers, ...rest } = options;
  const response = await requisitar(path, {
    ...rest,
    headers: { "Content-Type": "application/json", ...((headers as Record<string, string>) ?? {}) },
    body: body != null ? JSON.stringify(body) : undefined,
  });
  return tratarResposta<T>(response);
}

/** Percorre todas as páginas de um endpoint paginado do DRF e devolve a lista completa. */
export async function apiFetchAll<T>(path: string, maxPaginas = 50): Promise<T[]> {
  const resultados: T[] = [];
  const separador = path.includes("?") ? "&" : "?";
  for (let pagina = 1; pagina <= maxPaginas; pagina++) {
    const data = await apiFetch<{ results?: T[]; next?: string | null }>(
      `${path}${separador}page=${pagina}`,
    );
    resultados.push(...(data.results ?? []));
    if (!data.next) break;
  }
  return resultados;
}

// ── Upload helper (multipart/form-data) ─────────────────────────────
export async function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  // Sem Content-Type: o navegador define o boundary do multipart.
  const response = await requisitar(path, { method: "POST", body: formData });
  return tratarResposta<T>(response);
}

// ── Download helper (returns blob URL) ──────────────────────────────
/** Devolve uma URL de blob; quem chama deve liberar com URL.revokeObjectURL quando não precisar mais. */
export async function apiDownloadUrl(path: string): Promise<string> {
  const response = await requisitar(path, { method: "GET" });
  if (!response.ok) {
    throw new ApiRequestError({
      status: response.status,
      message: `Erro ao baixar arquivo (${response.status})`,
    });
  }
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}
