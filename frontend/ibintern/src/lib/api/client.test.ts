import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiRequestError, apiFetch, getAccessToken, mensagemDeErro, setTokens } from "./client";

function resposta(status: number, corpo: unknown = {}, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("mensagemDeErro", () => {
  it("usa o detail da API", () => {
    expect(mensagemDeErro({ detail: "Acesso negado." }, 403)).toBe("Acesso negado.");
  });

  it("usa o primeiro erro de campo do DRF", () => {
    expect(mensagemDeErro({ cpf: ["CPF inválido."] }, 400)).toBe("CPF inválido.");
  });

  it("usa non_field_errors", () => {
    expect(mensagemDeErro({ non_field_errors: ["Dados inconsistentes."] }, 400)).toBe(
      "Dados inconsistentes.",
    );
  });

  it("cai no código HTTP quando não há mensagem", () => {
    expect(mensagemDeErro({}, 502)).toBe("Erro 502");
  });
});

describe("apiFetch", () => {
  it("renova o token uma única vez quando várias requisições expiram juntas", async () => {
    setTokens("access-antigo", "refresh-1");
    let renovacoes = 0;
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/auth/token/refresh/")) {
        renovacoes += 1;
        await new Promise((r) => setTimeout(r, 10));
        return resposta(200, { access: "access-novo", refresh: "refresh-2" });
      }
      const auth = new Headers(init?.headers).get("Authorization");
      return auth === "Bearer access-novo" ? resposta(200, { ok: true }) : resposta(401);
    });
    vi.stubGlobal("fetch", fetchMock);

    const resultados = await Promise.all([apiFetch("/a/"), apiFetch("/b/"), apiFetch("/c/")]);

    expect(resultados).toEqual([{ ok: true }, { ok: true }, { ok: true }]);
    expect(renovacoes).toBe(1);
    expect(getAccessToken()).toBe("access-novo");
  });

  it("senha errada no login não é tratada como sessão expirada", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        resposta(401, { detail: "Matrícula ou senha inválidos.", code: "invalid_credentials" }),
      ),
    );
    const erro = (await apiFetch("/auth/login/", { method: "POST", body: {} }).catch(
      (e) => e,
    )) as ApiRequestError;
    expect(erro).toBeInstanceOf(ApiRequestError);
    expect(erro.message).toBe("Matrícula ou senha inválidos.");
  });

  it("expõe o código especial do primeiro acesso", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => resposta(403, { detail: "Redefina sua senha.", code: "primeiro_acesso" })),
    );
    const erro = (await apiFetch("/auth/login/", { method: "POST", body: {} }).catch(
      (e) => e,
    )) as ApiRequestError;
    expect(erro.detail).toBe("primeiro_acesso");
  });

  it("mostra o código da requisição em erro interno", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => resposta(500, { detail: "Erro interno.", request_id: "abcdef1234567890" })),
    );
    const erro = (await apiFetch("/x/").catch((e) => e)) as ApiRequestError;
    expect(erro.message).toContain("código: abcdef12");
  });
});
