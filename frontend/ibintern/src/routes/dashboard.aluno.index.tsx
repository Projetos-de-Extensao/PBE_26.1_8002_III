import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useAppStore } from "@/store/app-store";
import { AppShell, PageHeader, StatusBadge } from "@/components/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
  DialogFooter,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DocumentDropzone } from "@/components/document-dropzone";
import {
  FileText,
  Plus,
  Send,
  Loader2,
  Upload,
  CheckCircle2,
  Clock,
  XCircle,
  ChevronRight,
  AlertCircle,
} from "lucide-react";
import { toast } from "sonner";
import {
  processos as processosApi,
  contratos as contratosApi,
  relatorios as relatoriosApi,
} from "@/lib/api/endpoints";
import {
  STATUS_PROCESSO_LABEL,
  STATUS_CONTRATO_LABEL,
  STATUS_RELATORIO_LABEL,
} from "@/lib/api/types";
import type { Processo, ProcessoDetail, NestedContrato, NestedRelatorio } from "@/lib/api/types";
import { RoadmapTimeline, type EvaluationItem } from "@/components/roadmap-timeline";

export const Route = createFileRoute("/dashboard/aluno/")({
  head: () => ({
    meta: [
      { title: "Painel do Aluno — Ibmec Estágios" },
      {
        name: "description",
        content: "Acompanhe a timeline do seu processo de estágio, envie contratos e relatórios.",
      },
    ],
  }),
  component: DashboardAluno,
});

/* ── Roadmap Steps ──────────────────────────────────────────────── */
const ROADMAP_STEPS = [
  { key: "aberto", label: "Processo Aberto", icon: Clock },
  { key: "contrato_pendente", label: "Contrato Pendente", icon: Upload },
  { key: "em_andamento", label: "Em Andamento", icon: CheckCircle2 },
  { key: "relatorio_pendente", label: "Relatório Pendente", icon: FileText },
  { key: "concluido", label: "Concluído", icon: CheckCircle2 },
] as const;

function getRoadmapIndex(processo: Processo, detalhe?: ProcessoDetail): number {
  if (processo.status === "concluido") {
    return 4;
  }
  if (processo.status === "em_andamento") {
    if (detalhe && detalhe.relatorio && detalhe.relatorio.length > 0) {
      return 3; // Relatório Pendente
    }
    return 2; // Em Andamento
  }
  if (processo.status === "aberto") {
    if (detalhe && detalhe.contrato && detalhe.contrato.length > 0) {
      return 1; // Contrato Pendente
    }
    return 0; // Processo Aberto
  }
  if (processo.status === "reprovado") {
    return 1;
  }
  if (processo.status === "cancelado") {
    return 3;
  }
  return 0;
}

function DashboardAluno() {
  const user = useAppStore((s) => s.user);
  const queryClient = useQueryClient();

  // Fetch all processos for the logged-in aluno
  const { data: processosData, isLoading } = useQuery({
    queryKey: ["processos", "meus"],
    queryFn: () => processosApi.listarTodos(),
    enabled: !!user,
  });

  const meus = processosData ?? [];
  // A API só impede um novo processo enquanto houver um em aberto/andamento.
  const temProcessoAtivo = meus.some((p) =>
    ["aberto", "pendente", "em_andamento"].includes(p.status),
  );

  const [iniciarOpen, setIniciarOpen] = useState(false);
  const [empresa, setEmpresa] = useState("");
  const [uploadContratoOpen, setUploadContratoOpen] = useState<number | null>(null);
  const [uploadRelatorioOpen, setUploadRelatorioOpen] = useState<number | null>(null);

  const iniciarProcesso = useMutation({
    mutationFn: (data: { nome_empresa: string }) => processosApi.criar(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["processos"] });
      toast.success("Processo criado com sucesso.");
      setIniciarOpen(false);
      setEmpresa("");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const uploadContrato = useMutation({
    mutationFn: (data: { processoId: number; arquivo: File }) =>
      contratosApi.upload(data.processoId, data.arquivo),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["processos"] });
      toast.success("Contrato enviado e secretaria notificada!");
      setUploadContratoOpen(null);
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const uploadRelatorio = useMutation({
    mutationFn: (data: { processoId: number; arquivo: File }) =>
      relatoriosApi.upload(data.processoId, data.arquivo),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["processos"] });
      toast.success("Relatório enviado e coordenação notificada!");
      setUploadRelatorioOpen(null);
    },
    onError: (err: Error) => toast.error(err.message),
  });

  if (isLoading) {
    return (
      <AppShell roles={["aluno"]}>
        <div className="flex items-center justify-center py-24">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell roles={["aluno"]}>
      <div className="px-6 lg:px-10 py-8 max-w-5xl mx-auto">
        <PageHeader
          title="Meu Estágio"
          description="Acompanhe cada etapa do seu processo e envie documentos quando necessário."
          action={
            !temProcessoAtivo && (
              <Dialog open={iniciarOpen} onOpenChange={setIniciarOpen}>
                <DialogTrigger asChild>
                  <Button className="gap-2">
                    <Plus className="h-4 w-4" /> Iniciar Processo
                  </Button>
                </DialogTrigger>
                <DialogContent>
                  <DialogHeader>
                    <DialogTitle>Iniciar processo de estágio</DialogTitle>
                  </DialogHeader>
                  <div className="space-y-4 py-2">
                    <div>
                      <Label htmlFor="empresa">Nome da empresa concedente</Label>
                      <Input
                        id="empresa"
                        value={empresa}
                        onChange={(e) => setEmpresa(e.target.value)}
                        placeholder="Ex: Petrobras S.A."
                      />
                    </div>
                    <p className="text-xs text-muted-foreground">
                      A coordenação responsável é definida automaticamente pelo seu curso.
                    </p>
                  </div>
                  <DialogFooter>
                    <Button variant="outline" onClick={() => setIniciarOpen(false)}>
                      Cancelar
                    </Button>
                    <Button
                      disabled={iniciarProcesso.isPending}
                      onClick={() => {
                        if (!empresa.trim()) {
                          toast.error("Informe o nome da empresa.");
                          return;
                        }
                        iniciarProcesso.mutate({ nome_empresa: empresa.trim() });
                      }}
                    >
                      {iniciarProcesso.isPending && (
                        <Loader2 className="h-4 w-4 animate-spin mr-2" />
                      )}
                      <Send className="h-4 w-4 mr-2" /> Criar
                    </Button>
                  </DialogFooter>
                </DialogContent>
              </Dialog>
            )
          }
        />

        {meus.length === 0 ? (
          <Card className="p-12 text-center">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-muted">
              <FileText className="h-6 w-6 text-muted-foreground" />
            </div>
            <h3 className="font-display text-lg font-semibold mt-4">
              Você não possui processos de estágio ativos
            </h3>
            <p className="text-sm text-muted-foreground mt-1 mb-6">
              Inicie um novo processo de estágio.
            </p>
            <Button onClick={() => setIniciarOpen(true)} className="gap-2">
              <Plus className="h-4 w-4" /> Iniciar Processo
            </Button>
          </Card>
        ) : (
          <div className="space-y-6">
            {meus.map((proc) => (
              <ProcessoCard
                key={proc.id}
                processo={proc}
                onUploadContrato={() => setUploadContratoOpen(proc.id)}
                onUploadRelatorio={() => setUploadRelatorioOpen(proc.id)}
              />
            ))}
          </div>
        )}

        {/* Upload Contrato Dialog */}
        <Dialog open={uploadContratoOpen !== null} onOpenChange={() => setUploadContratoOpen(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Enviar Contrato (TCE)</DialogTitle>
            </DialogHeader>
            <DocumentDropzone
              onFile={(file) => {
                if (uploadContratoOpen !== null) {
                  uploadContrato.mutate({ processoId: uploadContratoOpen, arquivo: file });
                }
              }}
            />
            {uploadContrato.isPending && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" /> Enviando...
              </div>
            )}
          </DialogContent>
        </Dialog>

        {/* Upload Relatório Dialog */}
        <Dialog
          open={uploadRelatorioOpen !== null}
          onOpenChange={() => setUploadRelatorioOpen(null)}
        >
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Enviar Relatório de Estágio</DialogTitle>
            </DialogHeader>
            <DocumentDropzone
              onFile={(file) => {
                if (uploadRelatorioOpen !== null) {
                  uploadRelatorio.mutate({ processoId: uploadRelatorioOpen, arquivo: file });
                }
              }}
            />
            {uploadRelatorio.isPending && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" /> Enviando...
              </div>
            )}
          </DialogContent>
        </Dialog>
      </div>
    </AppShell>
  );
}

/* ── Processo Card with Detail + Roadmap ─────────────────────── */
function formatarData(valor: string): string {
  const data = new Date(valor.length === 10 ? `${valor}T00:00:00` : valor);
  return Number.isNaN(data.getTime()) ? valor : data.toLocaleDateString("pt-BR");
}

type Tom = "acao" | "aguardando" | "problema" | "concluido";

interface Passo {
  tom: Tom;
  titulo: string;
  texto: string;
  motivo?: string;
  acao?: "contrato" | "relatorio";
}

function ultimaJustificativa(
  doc: { historico?: { justificativa?: string; observacoes?: string }[] } | null,
) {
  const historico = doc?.historico ?? [];
  const ultimo = historico[historico.length - 1];
  return ultimo?.justificativa || ultimo?.observacoes || undefined;
}

/** Traduz a situação do processo em uma orientação simples do que o aluno precisa fazer agora. */
function proximoPasso(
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

const TOM_ESTILO: Record<Tom, { caixa: string; icone: typeof Upload }> = {
  acao: { caixa: "border-primary/30 bg-primary/5", icone: Upload },
  aguardando: { caixa: "border-border bg-card-alt/50", icone: Clock },
  problema: { caixa: "border-destructive/30 bg-destructive/5", icone: AlertCircle },
  concluido: { caixa: "border-success-foreground/20 bg-success/40", icone: CheckCircle2 },
};

function ProximoPasso({
  passo,
  onUploadContrato,
  onUploadRelatorio,
}: {
  passo: Passo;
  onUploadContrato: () => void;
  onUploadRelatorio: () => void;
}) {
  const estilo = TOM_ESTILO[passo.tom];
  const Icone = estilo.icone;
  return (
    <section aria-label="Próximo passo" className={`rounded-md border p-4 ${estilo.caixa}`}>
      <div className="flex gap-3">
        <Icone className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Próximo passo
          </p>
          <p className="mt-0.5 font-medium text-foreground">{passo.titulo}</p>
          <p className="mt-1 text-sm text-foreground/80">{passo.texto}</p>
          {passo.motivo && (
            <p className="mt-2 rounded border-l-2 border-destructive/60 bg-card px-3 py-2 text-sm">
              <span className="font-medium">Motivo: </span>
              {passo.motivo}
            </p>
          )}
          {passo.acao && (
            <Button
              size="sm"
              className="mt-3 gap-2"
              onClick={passo.acao === "contrato" ? onUploadContrato : onUploadRelatorio}
            >
              <Upload className="h-3.5 w-3.5" />
              {passo.acao === "contrato" ? "Enviar contrato (PDF)" : "Enviar relatório (PDF)"}
            </Button>
          )}
        </div>
      </div>
    </section>
  );
}

function ProcessoCard({
  processo,
  onUploadContrato,
  onUploadRelatorio,
}: {
  processo: Processo;
  onUploadContrato: () => void;
  onUploadRelatorio: () => void;
}) {
  const [showHistorico, setShowHistorico] = useState(false);
  const { data: detalhe } = useQuery({
    queryKey: ["processos", "detalhe", processo.id],
    queryFn: () => processosApi.detalhe(processo.id),
  });

  const roadmapIdx = getRoadmapIndex(processo, detalhe);
  const isReprovado = processo.status === "reprovado" || processo.status === "cancelado";

  const ultimoContrato =
    detalhe?.contrato && detalhe.contrato.length > 0
      ? detalhe.contrato[detalhe.contrato.length - 1]
      : null;
  const canUploadContrato = !ultimoContrato || ultimoContrato.status === "reprovado";

  const ultimoRelatorio =
    detalhe?.relatorio && detalhe.relatorio.length > 0
      ? detalhe.relatorio[detalhe.relatorio.length - 1]
      : null;
  const canUploadRelatorio = !ultimoRelatorio || ultimoRelatorio.status === "reprovado";

  return (
    <Card className="overflow-hidden">
      {/* Cabeçalho */}
      <div className="border-b border-l-4 border-l-primary px-6 py-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-brand-gold-strong">
              Estágio
            </p>
            <h2 className="font-display text-xl font-semibold text-primary mt-1">
              {processo.nome_empresa}
            </h2>
            {processo.criado_em && (
              <p className="text-sm text-muted-foreground mt-0.5">
                Iniciado em {formatarData(processo.criado_em)}
              </p>
            )}
          </div>
          <StatusBadge status={processo.status} />
        </div>
      </div>

      {/* Roadmap */}
      <p className="px-6 pt-3 text-xs text-muted-foreground sm:hidden">
        Etapa atual:{" "}
        <span className="font-medium text-foreground">
          {isReprovado
            ? processo.status === "reprovado"
              ? "Reprovado"
              : "Cancelado"
            : (ROADMAP_STEPS[roadmapIdx]?.label ?? "—")}
        </span>
      </p>
      <div className="px-6 py-4 border-b bg-card-alt/30 overflow-x-auto">
        <div className="flex min-w-[560px] items-center gap-1">
          {ROADMAP_STEPS.map((step, idx) => {
            const Icon = step.icon;
            const done = !isReprovado && idx <= roadmapIdx;
            const current = !isReprovado && idx === roadmapIdx;
            return (
              <div key={step.key} className="flex items-center gap-1 flex-1">
                <div
                  className={`flex items-center gap-1.5 text-xs font-medium ${
                    done
                      ? "text-primary"
                      : isReprovado
                        ? "text-destructive/50"
                        : "text-muted-foreground/50"
                  }`}
                >
                  <div
                    className={`flex h-6 w-6 items-center justify-center rounded-full shrink-0 ${
                      current
                        ? "bg-primary text-primary-foreground"
                        : done
                          ? "bg-primary/15 text-primary"
                          : "bg-muted text-muted-foreground/50"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                  </div>
                  <span className="hidden sm:inline whitespace-nowrap">{step.label}</span>
                </div>
                {idx < ROADMAP_STEPS.length - 1 && (
                  <div
                    className={`flex-1 h-0.5 mx-1 rounded-full ${
                      done && idx < roadmapIdx ? "bg-primary" : "bg-muted"
                    }`}
                  />
                )}
              </div>
            );
          })}
          {isReprovado && (
            <div className="flex items-center gap-1.5 text-xs font-medium text-destructive">
              <div className="flex h-6 w-6 items-center justify-center rounded-full bg-destructive/15 text-destructive shrink-0">
                <XCircle className="h-3.5 w-3.5" />
              </div>
              <span className="hidden sm:inline">
                {processo.status === "reprovado" ? "Reprovado" : "Cancelado"}
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Body */}
      <div className="p-6">
        <ProximoPasso
          passo={proximoPasso(processo, ultimoContrato, ultimoRelatorio)}
          onUploadContrato={onUploadContrato}
          onUploadRelatorio={onUploadRelatorio}
        />

        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm my-5">
          <div>
            <dt className="text-xs text-muted-foreground">Secretaria responsável</dt>
            <dd className="font-medium">
              {processo.secretaria_nome ?? processo.matricula_secretaria}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Coordenação do curso</dt>
            <dd className="font-medium">
              {processo.coordenacao_nome ?? processo.matricula_coordenacao}
            </dd>
          </div>
        </dl>

        {/* Contratos */}
        {detalhe && detalhe.contrato.length > 0 && (
          <div className="mb-4">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">
              Contratos
            </h4>
            <div className="space-y-2">
              {detalhe.contrato.map((c, i) => (
                <Link
                  key={c.id}
                  to="/dashboard/aluno/contrato/$processoId"
                  params={{ processoId: String(processo.id) }}
                  search={{ contrato: c.id }}
                  className="flex items-center justify-between p-3 rounded-lg border hover:border-primary/40 hover:bg-muted/40 transition-colors"
                >
                  <div className="flex items-center gap-3">
                    <FileText className="h-4 w-4 text-primary/60" />
                    <div>
                      <p className="text-sm font-medium">
                        Versão {i + 1} · {c.nome_empresa ?? processo.nome_empresa}
                      </p>
                      <p className="text-xs text-muted-foreground">{c.data_upload}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={c.status} />
                    <ChevronRight className="h-4 w-4 text-muted-foreground" />
                  </div>
                </Link>
              ))}
            </div>
          </div>
        )}

        {/* Relatórios */}
        {detalhe && detalhe.relatorio.length > 0 && (
          <div className="mb-4">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">
              Relatórios
            </h4>
            <div className="space-y-2">
              {detalhe.relatorio.map((r, idx) => (
                <Link
                  key={r.id}
                  to="/dashboard/aluno/relatorio/$processoId/$relatorioId"
                  params={{ processoId: String(processo.id), relatorioId: String(r.id) }}
                  className="flex items-center justify-between p-3 rounded-lg border hover:border-primary/40 hover:bg-muted/40 transition-colors"
                >
                  <div className="flex items-center gap-3">
                    <FileText className="h-4 w-4 text-primary/60" />
                    <div>
                      <p className="text-sm font-medium">{r.titulo ?? `Relatório ${idx + 1}`}</p>
                      <p className="text-xs text-muted-foreground">{r.data_upload}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={r.status} />
                    <ChevronRight className="h-4 w-4 text-muted-foreground" />
                  </div>
                </Link>
              ))}
            </div>
          </div>
        )}

        {/* Histórico Geral do Processo (Roadmap) */}
        {(() => {
          const allEvaluations = [
            ...(detalhe?.contrato ?? []).flatMap((c) => {
              const evals: EvaluationItem[] = (c.historico ?? []).map((h) => ({
                id: h.id,
                type: "contrato" as const,
                title: `Contrato: ${c.nome_empresa ?? processo.nome_empresa}`,
                data_avaliacao: h.data_avaliacao,
                veredito: h.veredito,
                avaliador_nome: h.avaliador_nome,
                observacoes: h.observacoes,
                justificativa: h.justificativa,
              }));
              evals.push({
                id: -c.id,
                type: "contrato" as const,
                title: `Contrato: ${c.nome_empresa ?? processo.nome_empresa}`,
                data_avaliacao: c.data_upload
                  ? new Date(c.data_upload).toISOString()
                  : new Date().toISOString(),
                veredito: "sob_analise" as const,
                avaliador_nome: "Secretaria",
                observacoes:
                  c.status === "pendente" || c.status === "analise_sec"
                    ? "O contrato foi enviado e está aguardando validação manual da Secretaria."
                    : "O contrato foi enviado para análise.",
                justificativa: "",
              });
              if (c.status === "aprovado") {
                const approvalEval = c.historico?.find((h) => h.veredito === "aprovado");
                const baseDate =
                  approvalEval?.data_avaliacao ??
                  (c.data_upload
                    ? new Date(c.data_upload).toISOString()
                    : new Date().toISOString());
                const emAndamentoDate = new Date(new Date(baseDate).getTime() + 1000).toISOString();
                evals.push({
                  id: 100000 + c.id,
                  type: "contrato" as const,
                  title: "Em Andamento",
                  data_avaliacao: emAndamentoDate,
                  veredito: "aprovado" as const,
                  avaliador_nome: approvalEval?.avaliador_nome ?? "Secretaria",
                  observacoes: "O contrato foi homologado. O estágio agora está em andamento.",
                  justificativa: "",
                });
              }
              return evals;
            }),
            ...(detalhe?.relatorio ?? []).flatMap((r, idx) => {
              const evals: EvaluationItem[] = (r.historico ?? []).map((h) => ({
                id: h.id,
                type: "relatorio" as const,
                title: `Relatório: ${r.titulo ?? `Relatório ${idx + 1}`}`,
                data_avaliacao: h.data_avaliacao,
                veredito: h.veredito,
                avaliador_nome: h.avaliador_nome,
                observacoes: h.observacoes,
                justificativa: h.justificativa,
              }));
              const isPending =
                r.status === "aguardando_validacao" ||
                r.status === "pendente" ||
                r.status === "analise_coord";
              evals.push({
                id: -r.id,
                type: "relatorio" as const,
                title: isPending
                  ? "Análise Pendente de Relatório"
                  : `Relatório Enviado: ${r.titulo ?? `Relatório ${idx + 1}`}`,
                data_avaliacao: r.data_upload
                  ? new Date(r.data_upload).toISOString()
                  : new Date().toISOString(),
                veredito: "sob_analise" as const,
                avaliador_nome: "Coordenação",
                observacoes: isPending
                  ? "O relatório foi enviado e está aguardando validação da Coordenação."
                  : "O relatório foi enviado para análise.",
                justificativa: "",
              });
              return evals;
            }),
          ].sort(
            (a, b) => new Date(b.data_avaliacao).getTime() - new Date(a.data_avaliacao).getTime(),
          );

          if (allEvaluations.length === 0) return null;

          return (
            <div className="mt-6 border-t pt-4">
              <button
                type="button"
                onClick={() => setShowHistorico(!showHistorico)}
                className="flex items-center justify-between w-full text-left font-display font-semibold text-sm text-foreground/90 py-2 hover:text-primary transition-colors"
              >
                <span>Histórico de Avaliações Geral ({allEvaluations.length})</span>
                <span className="text-xs text-muted-foreground">
                  {showHistorico ? "Ocultar" : "Visualizar"}
                </span>
              </button>

              {showHistorico && (
                <div className="mt-4 pt-2">
                  <RoadmapTimeline items={allEvaluations} />
                </div>
              )}
            </div>
          );
        })()}
      </div>
    </Card>
  );
}
