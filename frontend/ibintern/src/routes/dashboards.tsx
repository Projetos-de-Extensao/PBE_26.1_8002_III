import { createFileRoute } from "@tanstack/react-router";
import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  FileText,
  Inbox,
  Loader2,
  RefreshCw,
  Users,
} from "lucide-react";
import { useAppStore } from "@/store/app-store";
import { AppShell, PageHeader } from "@/components/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { dashboard } from "@/lib/api/endpoints";
import type { ContagemStatus, DashboardIndicadores } from "@/lib/api/types";

export const Route = createFileRoute("/dashboards")({
  head: () => ({
    meta: [
      { title: "Indicadores — Ibmec Estágios" },
      {
        name: "description",
        content: "Indicadores de alunos, processos, contratos e relatórios de estágio.",
      },
    ],
  }),
  component: DashboardsPage,
});

// ── Helpers ────────────────────────────────────────────────────────────────────

const MESES_ABREV = [
  "jan",
  "fev",
  "mar",
  "abr",
  "mai",
  "jun",
  "jul",
  "ago",
  "set",
  "out",
  "nov",
  "dez",
];

function formatMes(chave: string): string {
  const [ano, mes] = chave.split("-").map(Number);
  return `${MESES_ABREV[mes - 1]}/${String(ano).slice(2)}`;
}

function formatPercent(valor: number): string {
  return `${valor.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;
}

function formatDuracao(dias: number | null): string {
  if (!dias || dias <= 0) return "—";
  const meses = Math.floor(dias / 30);
  const resto = dias % 30;
  if (meses === 0) return `${resto} dias`;
  const rotuloMeses = `${meses} ${meses === 1 ? "mês" : "meses"}`;
  return resto === 0 ? rotuloMeses : `${rotuloMeses} e ${resto} d`;
}

function plural(n: number, singular: string, pluralForm: string): string {
  return `${n.toLocaleString("pt-BR")} ${n === 1 ? singular : pluralForm}`;
}

const barraConfig = {
  total: { label: "Processos", color: "var(--primary)" },
  estagiando: { label: "Alunos estagiando", color: "var(--primary)" },
} satisfies ChartConfig;

// ── Página ─────────────────────────────────────────────────────────────────────

function DashboardsPage() {
  const user = useAppStore((s) => s.user);
  const [meses, setMeses] = useState("12");

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["dashboard", "indicadores", meses],
    queryFn: () => dashboard.indicadores(Number(meses)),
    enabled: !!user,
    placeholderData: (anterior) => anterior,
  });

  const descricao =
    data?.escopo === "area"
      ? "Indicadores dos alunos dos cursos da sua área."
      : "Indicadores de todos os alunos e processos de estágio.";

  return (
    <AppShell roles={["secretaria", "coordenador"]}>
      <div className="px-4 sm:px-6 lg:px-10 py-8 max-w-6xl mx-auto">
        <PageHeader
          title="Indicadores"
          description={descricao}
          action={
            <div className="flex items-center gap-2">
              <Select value={meses} onValueChange={setMeses}>
                <SelectTrigger className="w-[170px]" aria-label="Período da série de processos">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="6">Últimos 6 meses</SelectItem>
                  <SelectItem value="12">Últimos 12 meses</SelectItem>
                  <SelectItem value="24">Últimos 24 meses</SelectItem>
                </SelectContent>
              </Select>
              <Button
                variant="outline"
                size="icon"
                onClick={() => refetch()}
                disabled={isFetching}
                title="Atualizar indicadores"
                aria-label="Atualizar indicadores"
              >
                <RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} />
              </Button>
            </div>
          }
        />

        {isLoading ? (
          <div className="flex items-center justify-center py-32">
            <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
          </div>
        ) : isError || !data ? (
          <Card className="p-8 text-center">
            <AlertTriangle className="mx-auto h-6 w-6 text-destructive" />
            <p className="mt-3 font-medium">Não foi possível carregar os indicadores.</p>
            <p className="mt-1 text-sm text-muted-foreground">
              {error instanceof Error ? error.message : "Tente novamente em instantes."}
            </p>
            <Button className="mt-4" variant="outline" onClick={() => refetch()}>
              Tentar novamente
            </Button>
          </Card>
        ) : (
          <DashboardConteudo data={data} />
        )}
      </div>
    </AppShell>
  );
}

function DashboardConteudo({ data }: { data: DashboardIndicadores }) {
  const { alunos, processos, contratos, relatorios } = data;

  return (
    <div className="space-y-6">
      {/* ── KPIs ───────────────────────────────────────────────────────── */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          icon={<Users className="h-4 w-4" />}
          label="Alunos estagiando"
          valor={formatPercent(alunos.percentual_estagiando)}
          detalhe={`${alunos.elegiveis_estagiando} de ${plural(alunos.elegiveis, "aluno elegível", "alunos elegíveis")} (a partir do ${alunos.periodo_minimo}º período)`}
          progresso={alunos.percentual_estagiando}
        />
        <KpiCard
          icon={<Inbox className="h-4 w-4" />}
          label="Contratos aguardando análise"
          valor={contratos.em_fila.toLocaleString("pt-BR")}
          detalhe={
            contratos.com_conflito_grade > 0
              ? `${plural(contratos.com_conflito_grade, "contrato", "contratos")} com conflito de grade`
              : "nenhum contrato com conflito de grade"
          }
        />
        <KpiCard
          icon={<FileText className="h-4 w-4" />}
          label="Relatórios aguardando análise"
          valor={relatorios.em_fila.toLocaleString("pt-BR")}
          detalhe={
            relatorios.fora_do_prazo > 0
              ? `${plural(relatorios.fora_do_prazo, "relatório entregue", "relatórios entregues")} fora do prazo`
              : "nenhum relatório fora do prazo"
          }
        />
        <KpiCard
          icon={<Clock className="h-4 w-4" />}
          label="Duração média de contrato"
          valor={formatDuracao(contratos.duracao_media_dias)}
          detalhe={
            contratos.contratos_com_vigencia > 0
              ? `com base em ${plural(contratos.contratos_com_vigencia, "contrato aprovado", "contratos aprovados")} com vigência`
              : "sem contratos aprovados com vigência registrada"
          }
        />
      </div>

      {/* ── Séries ─────────────────────────────────────────────────────── */}
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard
          titulo="Processos abertos por mês"
          subtitulo={`${plural(processos.total, "processo", "processos")} no total`}
        >
          <ChartContainer config={barraConfig} className="aspect-auto h-[240px] w-full">
            <BarChart data={processos.por_mes} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis
                dataKey="mes"
                tickFormatter={formatMes}
                tickLine={false}
                axisLine={false}
                interval="preserveStartEnd"
                minTickGap={12}
              />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} width={40} />
              <ChartTooltip
                cursor={{ fillOpacity: 0.4 }}
                content={<ChartTooltipContent labelFormatter={(v) => formatMes(String(v))} />}
              />
              <Bar
                dataKey="total"
                fill="var(--color-total)"
                radius={[4, 4, 0, 0]}
                maxBarSize={28}
              />
            </BarChart>
          </ChartContainer>
        </ChartCard>

        <ChartCard
          titulo="Alunos estagiando por período"
          subtitulo="período em que o aluno está matriculado hoje"
        >
          {alunos.estagiando > 0 ? (
            <ChartContainer config={barraConfig} className="aspect-auto h-[240px] w-full">
              <BarChart
                data={alunos.por_periodo}
                margin={{ top: 8, right: 8, left: -16, bottom: 0 }}
              >
                <CartesianGrid vertical={false} strokeDasharray="3 3" />
                <XAxis
                  dataKey="periodo"
                  tickFormatter={(p) => `${p}º`}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis allowDecimals={false} tickLine={false} axisLine={false} width={40} />
                <ChartTooltip
                  cursor={{ fillOpacity: 0.4 }}
                  content={<ChartTooltipContent labelFormatter={(p) => `${p}º período`} />}
                />
                <Bar
                  dataKey="estagiando"
                  fill="var(--color-estagiando)"
                  radius={[4, 4, 0, 0]}
                  maxBarSize={28}
                />
              </BarChart>
            </ChartContainer>
          ) : (
            <SemDados texto="Nenhum aluno com estágio em andamento." />
          )}
        </ChartCard>
      </div>

      {/* ── Status ─────────────────────────────────────────────────────── */}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <StatusCard
          titulo="Processos por status"
          itens={processos.por_status}
          total={processos.total}
        />
        <StatusCard
          titulo="Contratos por status"
          itens={contratos.por_status}
          total={contratos.total}
          rodape={<ResumoAvaliacao rotulo="Avaliações de contrato" {...contratos.avaliacoes} />}
        />
        <StatusCard
          titulo="Relatórios por status"
          itens={relatorios.por_status}
          total={relatorios.total}
          rodape={<ResumoAvaliacao rotulo="Avaliações de relatório" {...relatorios.avaliacoes} />}
        />
      </div>

      {/* ── Tabelas ────────────────────────────────────────────────────── */}
      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="p-6 xl:col-span-2">
          <CardTitulo
            titulo="Alunos por curso"
            subtitulo={`alunos ativos a partir do ${alunos.periodo_minimo}º período`}
          />
          {alunos.por_curso.length > 0 ? (
            <div className="mt-4 overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Curso</TableHead>
                    <TableHead className="text-right">Elegíveis</TableHead>
                    <TableHead className="text-right">Estagiando</TableHead>
                    <TableHead className="w-[35%]">% estagiando</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {alunos.por_curso.map((c) => (
                    <TableRow key={c.curso}>
                      <TableCell className="font-medium">{c.curso}</TableCell>
                      <TableCell className="text-right tabular-nums">{c.alunos}</TableCell>
                      <TableCell className="text-right tabular-nums">{c.estagiando}</TableCell>
                      <TableCell>
                        <BarraPercentual valor={c.percentual_estagiando} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : (
            <SemDados texto="Nenhum aluno elegível cadastrado." />
          )}

          <div className="mt-6 grid gap-3 sm:grid-cols-2">
            {alunos.por_unidade.map((u) => (
              <div key={u.unidade} className="rounded-md border p-4">
                <p className="text-sm text-muted-foreground">Unidade {u.label}</p>
                <p className="mt-1 text-lg font-semibold tabular-nums">
                  {u.estagiando}
                  <span className="text-sm font-normal text-muted-foreground">
                    {" "}
                    de {u.alunos} estagiando
                  </span>
                </p>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-6">
          <CardTitulo titulo="Empresas com mais estagiários" subtitulo="processos em andamento" />
          {processos.top_empresas.length > 0 ? (
            <ol className="mt-4 space-y-3">
              {processos.top_empresas.map((e, i) => (
                <li key={e.empresa} className="flex items-center gap-3">
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-muted text-xs font-medium">
                    {i + 1}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-sm" title={e.empresa}>
                    {e.empresa}
                  </span>
                  <span className="text-sm font-medium tabular-nums">{e.total}</span>
                </li>
              ))}
            </ol>
          ) : (
            <SemDados
              texto="Nenhum estágio em andamento."
              icone={<Building2 className="h-5 w-5" />}
            />
          )}
        </Card>
      </div>

      <p className="text-xs text-muted-foreground">
        Indicadores calculados pela API em{" "}
        {new Date(`${data.gerado_em}T00:00:00`).toLocaleDateString("pt-BR")}, com os dados
        cadastrados no sistema.
      </p>
    </div>
  );
}

// ── Componentes ────────────────────────────────────────────────────────────────

function CardTitulo({ titulo, subtitulo }: { titulo: string; subtitulo?: string }) {
  return (
    <div>
      <p className="text-sm font-medium text-foreground leading-tight">{titulo}</p>
      {subtitulo && <p className="mt-0.5 text-xs text-muted-foreground">{subtitulo}</p>}
    </div>
  );
}

function KpiCard({
  icon,
  label,
  valor,
  detalhe,
  progresso,
}: {
  icon: ReactNode;
  label: string;
  valor: string;
  detalhe: string;
  progresso?: number;
}) {
  return (
    <Card className="p-5">
      <div className="flex items-center gap-2 text-muted-foreground">
        <span className="flex h-7 w-7 items-center justify-center rounded-md bg-muted">{icon}</span>
        <p className="text-sm font-medium text-foreground leading-tight">{label}</p>
      </div>
      <p className="mt-4 font-display text-3xl font-semibold tracking-tight tabular-nums">
        {valor}
      </p>
      {progresso !== undefined && (
        <div className="mt-3">
          <BarraPercentual valor={progresso} semRotulo />
        </div>
      )}
      <p className="mt-2 text-xs text-muted-foreground">{detalhe}</p>
    </Card>
  );
}

function ChartCard({
  titulo,
  subtitulo,
  children,
}: {
  titulo: string;
  subtitulo?: string;
  children: ReactNode;
}) {
  return (
    <Card className="p-6">
      <CardTitulo titulo={titulo} subtitulo={subtitulo} />
      <div className="mt-4">{children}</div>
    </Card>
  );
}

function StatusCard({
  titulo,
  itens,
  total,
  rodape,
}: {
  titulo: string;
  itens: ContagemStatus[];
  total: number;
  rodape?: ReactNode;
}) {
  const maior = Math.max(1, ...itens.map((i) => i.total));
  return (
    <Card className="p-6 flex flex-col">
      <CardTitulo titulo={titulo} subtitulo={plural(total, "registro", "registros")} />
      <ul className="mt-4 space-y-2.5 flex-1">
        {itens.map((item) => (
          <li key={item.status} className="text-sm" title={`${item.label}: ${item.total}`}>
            <div className="flex items-center justify-between gap-2">
              <span className="text-foreground/80">{item.label}</span>
              <span className="font-medium tabular-nums">{item.total}</span>
            </div>
            <div className="mt-1 h-1.5 w-full rounded-full bg-muted overflow-hidden">
              <div
                className="h-full rounded-full bg-primary transition-all duration-500"
                style={{ width: `${(item.total / maior) * 100}%` }}
              />
            </div>
          </li>
        ))}
      </ul>
      {rodape && <div className="mt-4 border-t pt-4">{rodape}</div>}
    </Card>
  );
}

function ResumoAvaliacao({
  rotulo,
  avaliacoes,
  aprovados,
  reprovados,
  taxa_aprovacao,
}: {
  rotulo: string;
  avaliacoes: number;
  aprovados: number;
  reprovados: number;
  taxa_aprovacao: number;
}) {
  if (avaliacoes === 0) {
    return <p className="text-xs text-muted-foreground">{rotulo}: nenhuma registrada.</p>;
  }
  return (
    <div className="flex items-start gap-2 text-xs text-muted-foreground">
      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <p>
        {rotulo}:{" "}
        <span className="font-medium text-foreground">{formatPercent(taxa_aprovacao)}</span>{" "}
        aprovadas ({aprovados} aprovadas, {reprovados} reprovadas).
      </p>
    </div>
  );
}

function BarraPercentual({ valor, semRotulo = false }: { valor: number; semRotulo?: boolean }) {
  const largura = Math.min(100, Math.max(0, valor));
  return (
    <div className="flex items-center gap-2">
      <div
        className="h-1.5 flex-1 rounded-full bg-muted overflow-hidden"
        role="progressbar"
        aria-valuenow={largura}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className="h-full rounded-full bg-primary transition-all duration-700"
          style={{ width: `${largura}%` }}
        />
      </div>
      {!semRotulo && (
        <span className="w-12 text-right text-xs tabular-nums">{formatPercent(valor)}</span>
      )}
    </div>
  );
}

function SemDados({ texto, icone }: { texto: string; icone?: ReactNode }) {
  return (
    <div className="flex h-[200px] flex-col items-center justify-center gap-2 text-sm text-muted-foreground">
      {icone}
      {texto}
    </div>
  );
}
