/**
 * Regras de apresentação do processo de estágio, compartilhadas entre as telas.
 * Funções puras (sem React), cobertas por testes em src/lib/estagio.test.ts.
 */
import type { Aluno, NestedContrato, NestedRelatorio, Processo } from "@/lib/api/types";
import type { Role } from "@/store/app-store";

export function formatarData(valor: string): string {
  const data = new Date(valor.length === 10 ? `${valor}T00:00:00` : valor);
  return Number.isNaN(data.getTime()) ? valor : data.toLocaleDateString("pt-BR");
}

export type Tom = "acao" | "aguardando" | "problema" | "concluido";

export interface Passo {
  tom: Tom;
  titulo: string;
  texto: string;
  motivo?: string;
  acao?: "contrato" | "relatorio";
}

export function ultimaJustificativa(
  doc: { historico?: { justificativa?: string; observacoes?: string }[] } | null,
) {
  const historico = doc?.historico ?? [];
  const ultimo = historico[historico.length - 1];
  return ultimo?.justificativa || ultimo?.observacoes || undefined;
}

/** Traduz a situação do processo em uma orientação simples do que o aluno precisa fazer agora. */
export function proximoPasso(
  processo: Processo,
  contrato: NestedContrato | null,
  relatorio: NestedRelatorio | null,
): Passo {
  if (processo.status === "concluido") {
    return {
      tom: "concluido",
      titulo: "Estágio concluído",
      texto: "Seu relatório foi aprovado e o processo está encerrado. Não há nada pendente.",
    };
  }
  if (processo.status === "cancelado") {
    return {
      tom: "problema",
      titulo: "Processo cancelado",
      texto:
        "Este processo foi encerrado. Se você vai estagiar em outra empresa, inicie um novo processo.",
    };
  }
  if (!contrato) {
    return {
      tom: "acao",
      titulo: "Envie o contrato de estágio (TCE)",
      texto:
        "Envie o PDF do Termo de Compromisso de Estágio assinado por você e pela empresa, com o plano de atividades e a apólice de seguro. O Ibmec assina por último.",
      acao: "contrato",
    };
  }
  if (contrato.status === "reprovado") {
    return {
      tom: "problema",
      titulo: "Contrato reprovado: corrija e envie de novo",
      texto: "Veja o motivo abaixo, ajuste o documento com a empresa e envie a nova versão.",
      motivo: ultimaJustificativa(contrato),
      acao: "contrato",
    };
  }
  if (contrato.status !== "aprovado") {
    return {
      tom: "aguardando",
      titulo: "Contrato em análise pela Secretaria",
      texto:
        "Você não precisa fazer nada agora. Você receberá um e-mail quando a análise terminar.",
    };
  }
  if (!relatorio) {
    return {
      tom: "acao",
      titulo: "Contrato aprovado: envie o relatório de estágio",
      texto:
        "Envie o relatório em PDF em até 30 dias após a aprovação do contrato. Depois desse prazo, ele é marcado como fora do prazo.",
      acao: "relatorio",
    };
  }
  if (relatorio.status === "reprovado") {
    return {
      tom: "problema",
      titulo: "Relatório reprovado: ajuste e envie de novo",
      texto: "Veja o motivo abaixo, faça os ajustes e envie a nova versão do relatório.",
      motivo: ultimaJustificativa(relatorio),
      acao: "relatorio",
    };
  }
  return {
    tom: "aguardando",
    titulo: "Relatório em avaliação pela Coordenação",
    texto: "Você não precisa fazer nada agora. Você receberá um e-mail com o resultado.",
  };
}

export const CONTRATO_AGUARDANDO = ["pendente", "analise_sec"];
export const RELATORIO_AGUARDANDO = ["aguardando_validacao", "pendente", "analise_coord"];

/** O processo depende de uma ação de quem está logado? */
export function precisaDeAcao(p: Processo, role: Role | undefined): boolean {
  if (role === "secretaria") {
    return (
      p.status === "pendente" || (!!p.contrato && CONTRATO_AGUARDANDO.includes(p.contrato.status))
    );
  }
  if (role === "coordenador") {
    const relatorios = p.relatorios ?? [];
    const ultimo = relatorios[relatorios.length - 1];
    return !!ultimo && RELATORIO_AGUARDANDO.includes(ultimo.status);
  }
  return false;
}

export function descricaoPendencia(p: Processo, role: Role | undefined): string | null {
  if (!precisaDeAcao(p, role)) return null;
  return role === "secretaria"
    ? "Contrato aguardando sua análise"
    : "Relatório aguardando sua avaliação";
}

/** Situação do estágio do aluno, pelo processo mais recente. */
export function situacaoDoAluno(aluno: Aluno): string {
  const processos = aluno.processos ?? [];
  if (processos.length === 0) return "sem_processo";
  return [...processos].sort((x, y) => y.id - x.id)[0].status;
}
