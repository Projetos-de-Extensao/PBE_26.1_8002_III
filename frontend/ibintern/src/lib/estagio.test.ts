import { describe, expect, it } from "vitest";
import type { Aluno, NestedContrato, NestedRelatorio, Processo } from "@/lib/api/types";
import { formatarData, precisaDeAcao, proximoPasso, situacaoDoAluno } from "@/lib/estagio";

function processo(parcial: Partial<Processo> = {}): Processo {
  return {
    id: 1,
    nome_empresa: "Empresa X",
    status: "aberto",
    matricula_aluno: "2026001",
    matricula_secretaria: "sec01",
    matricula_coordenacao: "coord01",
    ...parcial,
  } as Processo;
}

function contrato(parcial: Partial<NestedContrato> = {}): NestedContrato {
  return {
    id: 10,
    nome_empresa: "Empresa X",
    data_upload: "2026-11-01",
    status: "pendente",
    conflito_grade: false,
    historico: [],
    ...parcial,
  } as NestedContrato;
}

function relatorio(parcial: Partial<NestedRelatorio> = {}): NestedRelatorio {
  return { id: 20, status: "analise_coord", historico: [], ...parcial } as NestedRelatorio;
}

describe("proximoPasso", () => {
  it("pede o contrato quando ainda não há nenhum", () => {
    const passo = proximoPasso(processo(), null, null);
    expect(passo.tom).toBe("acao");
    expect(passo.acao).toBe("contrato");
  });

  it("indica espera enquanto a Secretaria analisa o contrato", () => {
    const passo = proximoPasso(processo(), contrato({ status: "analise_sec" }), null);
    expect(passo.tom).toBe("aguardando");
    expect(passo.acao).toBeUndefined();
  });

  it("mostra o motivo quando o contrato é reprovado e permite reenviar", () => {
    const reprovado = contrato({
      status: "reprovado",
      historico: [
        {
          id: 1,
          veredito: "reprovado",
          observacoes: "",
          justificativa: "Falta a apólice de seguro",
          data_avaliacao: "2026-11-02",
          avaliador_nome: "Secretaria",
        },
      ],
    } as Partial<NestedContrato>);
    const passo = proximoPasso(processo({ status: "reprovado" }), reprovado, null);
    expect(passo.tom).toBe("problema");
    expect(passo.motivo).toBe("Falta a apólice de seguro");
    expect(passo.acao).toBe("contrato");
  });

  it("pede o relatório depois que o contrato é aprovado", () => {
    const passo = proximoPasso(
      processo({ status: "em_andamento" }),
      contrato({ status: "aprovado" }),
      null,
    );
    expect(passo.acao).toBe("relatorio");
  });

  it("permite reenviar o relatório reprovado", () => {
    const passo = proximoPasso(
      processo({ status: "em_andamento" }),
      contrato({ status: "aprovado" }),
      relatorio({ status: "reprovado" }),
    );
    expect(passo.tom).toBe("problema");
    expect(passo.acao).toBe("relatorio");
  });

  it("informa que não há pendências quando o estágio é concluído", () => {
    const passo = proximoPasso(
      processo({ status: "concluido" }),
      contrato({ status: "aprovado" }),
      relatorio({ status: "aprovado" }),
    );
    expect(passo.tom).toBe("concluido");
    expect(passo.acao).toBeUndefined();
  });
});

describe("precisaDeAcao", () => {
  it("secretaria: contrato pendente precisa de ação", () => {
    expect(
      precisaDeAcao(processo({ contrato: contrato({ status: "pendente" }) }), "secretaria"),
    ).toBe(true);
    expect(
      precisaDeAcao(processo({ contrato: contrato({ status: "aprovado" }) }), "secretaria"),
    ).toBe(false);
  });

  it("coordenação: olha apenas o último relatório", () => {
    const p = processo({
      status: "em_andamento",
      relatorios: [
        relatorio({ id: 1, status: "reprovado" }),
        relatorio({ id: 2, status: "analise_coord" }),
      ],
    });
    expect(precisaDeAcao(p, "coordenador")).toBe(true);
    expect(precisaDeAcao(processo({ relatorios: [] }), "coordenador")).toBe(false);
  });

  it("aluno nunca tem itens na caixa de entrada", () => {
    expect(precisaDeAcao(processo({ contrato: contrato() }), "aluno")).toBe(false);
  });
});

describe("situacaoDoAluno", () => {
  it("usa o processo mais recente", () => {
    const aluno = {
      processos: [
        { id: 1, nome_empresa: "A", status: "reprovado" },
        { id: 2, nome_empresa: "B", status: "em_andamento" },
      ],
    } as unknown as Aluno;
    expect(situacaoDoAluno(aluno)).toBe("em_andamento");
  });

  it("indica quando o aluno não tem processo", () => {
    expect(situacaoDoAluno({ processos: [] } as unknown as Aluno)).toBe("sem_processo");
  });
});

describe("formatarData", () => {
  it("formata datas da API no padrão brasileiro sem erro de fuso", () => {
    expect(formatarData("2026-11-30")).toBe("30/11/2026");
  });
});
