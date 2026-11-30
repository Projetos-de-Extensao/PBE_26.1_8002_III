import { createFileRoute, useNavigate } from "@tanstack/react-router";
import type { ReactNode } from "react";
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
  X,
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { dashboard } from "@/lib/api/endpoints";
import type { ContagemStatus, DashboardIndicadores } from "@/lib/api/types";

export const Route = createFileRoute("/dashboards")({
  validateSearch: (search: Record<string, unknown>) => validarBusca(search),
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

// ── Filtros e abas (guardados no endereço da página) ───────────────────────────

const ABAS = [
  { id: "resumo", label: "Resumo" },
  { id: "alunos", label: "Alunos" },
  { id: "processos", label: "Processos" },
  { id: "documentos", label: "Contratos e relatórios" },
] as const;

type Aba = (typeof ABAS)[number]["id"];
const MESES_PERMITIDOS = [6, 12, 24] as const;

interface BuscaIndicadores {
  aba: Aba;
  meses: number;
  curso?: number;
  unidade?: string;
}

function validarBusca(search: Record<string, unknown>): BuscaIndicadores {
  const aba = ABAS.some((a) => a.id === search.aba) ? (search.aba as Aba) : "resumo";
  const meses = Number(search.meses);
  const curso = Number(search.curso);
  const unidade = typeof search.unidade === "string" && search.unidade ? search.unidade : undefined;
  return {
    aba,
    meses: (MESES_PERMITIDOS as readonly number[]).includes(meses) ? meses : 12,
    ...(Number.isInteger(curso) && curso > 0 ? { curso } : {}),
    ...(unidade ? { unidade } : {}),
  };
}

const TODOS = "todos";

// ── Página ─────────────────────────────────────────────────────────────────────

function DashboardsPage() {
  const user = useAppStore((s) => s.user);
  const busca = Route.useSearch();
  const navigate = useNavigate({ from: "/dashboards" });

  const atualizar = (parcial: Partial<BuscaIndicadores>) =>
    navigate({ search: (anterior) => ({ ...anterior, ...parcial }), replace: true });

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["dashboard", "indicadores", busca.meses, busca.curso ?? null, busca.unidade ?? null],
    queryFn: () =>
      dashboard.indicadores({ meses: busca.meses, curso: busca.curso, unidade: busca.unidade }),
    enabled: !!user,
    placeholderData: (anterior) => anterior,
  });

  const descricao =
    data?.escopo === "area"
      ? "Números dos alunos dos cursos da sua área."
      : "Números de todos os alunos e processos de estágio.";

  return (
    <AppShell roles={["secretaria", "coordenador"]}>
      <div className="px-4 sm:px-6 lg:px-10 py-8 max-w-6xl mx-auto">
        <PageHeader
          title="Indicadores"
          description={descricao}
          action={
            <Button
              variant="outline"
              size="sm"
              className="gap-2"
              onClick={() => refetch()}
              disabled={isFetching}
            >
              <RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} />
              Atualizar
            </Button>
          }
        />

        <BarraDeFiltros busca={busca} data={data} onChange={atualizar} />

        <Tabs value={busca.aba} onValueChange={(aba) => atualizar({ aba: aba as Aba })}>
          <TabsList className="mb-6 h-auto w-full justify-start overflow-x-auto sm:w-auto">
            {ABAS.map((aba) => (
              <TabsTrigger key={aba.id} value={aba.id} className="px-4">
                {aba.label}
              </TabsTrigger>
            ))}
          </TabsList>

          {isLoading ? (
            <div className="flex items-center justify-center py-32" role="status">
              <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
              <span className="sr-only">Carregando indicadores…</span>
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
            <div className={isFetching ? "opacity-60 transition-opacity" : "transition-opacity"}>
              <TabsContent value="resumo" className="mt-0">
                <AbaResumo data={data} irPara={(aba) => atualizar({ aba })} />
              </TabsContent>
              <TabsContent value="alunos" className="mt-0">
                <AbaAlunos data={data} />
              </TabsContent>
              <TabsContent value="processos" className="mt-0">
                <AbaProcessos data={data} />
              </TabsContent>
              <TabsContent value="documentos" className="mt-0">
                <AbaDocumentos data={data} />
              </TabsContent>
              <p className="mt-6 text-xs text-muted-foreground">
                Calculado em {new Date(`${data.gerado_em}T00:00:00`).toLocaleDateString("pt-BR")}{" "}
                com os dados cadastrados no sistema.
              </p>
            </div>
          )}
        </Tabs>
      </div>
    </AppShell>
  );
}

function BarraDeFiltros({
  busca,
  data,
  onChange,
}: {
  busca: BuscaIndicadores;
  data?: DashboardIndicadores;
  onChange: (parcial: Partial<BuscaIndicadores>) => void;
}) {
  const cursos = data?.filtros?.cursos_disponiveis ?? [];
  const unidades = data?.filtros?.unidades_disponiveis ?? [];
  const nomeCurso = cursos.find((c) => c.id === busca.curso)?.nome;
  const nomeUnidade = unidades.find((u) => u.id === busca.unidade)?.nome;
  const filtrando = !!busca.curso || !!busca.unidade;

  return (
    <Card className="mb-6 p-4">
      <div className="flex flex-col gap-3 md:flex-row md:items-end">
        <div className="grid flex-1 gap-3 sm:grid-cols-3">
          <CampoFiltro rotulo="Período" id="filtro-meses">
            <Select
              value={String(busca.meses)}
              onValueChange={(v) => onChange({ meses: Number(v) })}
            >
              <SelectTrigger id="filtro-meses">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {MESES_PERMITIDOS.map((m) => (
                  <SelectItem key={m} value={String(m)}>
                    Últimos {m} meses
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </CampoFiltro>

          <CampoFiltro rotulo="Curso" id="filtro-curso">
            <Select
              value={busca.curso ? String(busca.curso) : TODOS}
              onValueChange={(v) => onChange({ curso: v === TODOS ? undefined : Number(v) })}
            >
              <SelectTrigger id="filtro-curso">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={TODOS}>
                  {data?.escopo === "area" ? "Todos os cursos da área" : "Todos os cursos"}
                </SelectItem>
                {cursos.map((c) => (
                  <SelectItem key={c.id} value={String(c.id)}>
                    {c.nome}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </CampoFiltro>

          <CampoFiltro rotulo="Unidade" id="filtro-unidade">
            <Select
              value={busca.unidade ?? TODOS}
              onValueChange={(v) => onChange({ unidade: v === TODOS ? undefined : v })}
            >
              <SelectTrigger id="filtro-unidade">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={TODOS}>Todas as unidades</SelectItem>
                {unidades.map((u) => (
                  <SelectItem key={u.id} value={u.id}>
                    {u.nome}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </CampoFiltro>
        </div>

        {filtrando && (
          <Button
            variant="ghost"
            size="sm"
            className="gap-1.5 self-start md:self-auto"
            onClick={() => onChange({ curso: undefined, unidade: undefined })}
          >
            <X className="h-4 w-4" /> Limpar filtros
          </Button>
        )}
      </div>

      {filtrando && (
        <p className="mt-3 text-xs text-muted-foreground" aria-live="polite">
          Mostrando apenas:{" "}
          <span className="font-medium text-foreground">
            {[nomeCurso, nomeUnidade && `Unidade ${nomeUnidade}`].filter(Boolean).join(" · ")}
          </span>
        </p>
      )}
    </Card>
  );
}

function CampoFiltro({
  rotulo,
  id,
  children,
}: {
  rotulo: string;
  id: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {rotulo}
      </label>
      {children}
    </div>
  );
}

// ── Abas ───────────────────────────────────────────────────────────────────────

function KpiAlunosEstagiando({ data }: { data: DashboardIndicadores }) {
  const { alunos } = data;
  return (
    <KpiCard
      icon={<Users className="h-4 w-4" />}
      label="Alunos estagiando"
      valor={formatPercent(alunos.percentual_estagiando)}
      detalhe={`${alunos.elegiveis_estagiando} de ${plural(alunos.elegiveis, "aluno elegível", "alunos elegíveis")} (a partir do ${alunos.periodo_minimo}º período)`}
      progresso={alunos.percentual_estagiando}
    />
  );
}

function KpiContratosEmFila({ data }: { data: DashboardIndicadores }) {
  const { contratos } = data;
  return (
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
  );
}

function KpiRelatoriosEmFila({ data }: { data: DashboardIndicadores }) {
  const { relatorios } = data;
  return (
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
  );
}

function KpiDuracaoMedia({ data }: { data: DashboardIndicadores }) {
  const { contratos } = data;
  return (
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
  );
}

function GraficoProcessosPorMes({
  data,
  alto = false,
}: {
  data: DashboardIndicadores;
  alto?: boolean;
}) {
  const { processos } = data;
  return (
    <ChartCard
      titulo="Processos abertos por mês"
      subtitulo={`${plural(processos.total, "processo", "processos")} no total`}
    >
      <ChartContainer
        config={barraConfig}
        className={`aspect-auto w-full ${alto ? "h-[300px]" : "h-[240px]"}`}
      >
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
          <Bar dataKey="total" fill="var(--color-total)" radius={[4, 4, 0, 0]} maxBarSize={28} />
        </BarChart>
      </ChartContainer>
    </ChartCard>
  );
}

function GraficoEstagiandoPorPeriodo({ data }: { data: DashboardIndicadores }) {
  const { alunos } = data;
  return (
    <ChartCard
      titulo="Alunos estagiando por período"
      subtitulo="período em que o aluno está matriculado hoje"
    >
      {alunos.estagiando > 0 ? (
        <ChartContainer config={barraConfig} className="aspect-auto h-[240px] w-full">
          <BarChart data={alunos.por_periodo} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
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
  );
}

function AbaResumo({ data, irPara }: { data: DashboardIndicadores; irPara: (aba: Aba) => void }) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiAlunosEstagiando data={data} />
        <KpiContratosEmFila data={data} />
        <KpiRelatoriosEmFila data={data} />
        <KpiDuracaoMedia data={data} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <GraficoProcessosPorMes data={data} />
        <GraficoEstagiandoPorPeriodo data={data} />
      </div>
      <p className="text-sm text-muted-foreground">
        Detalhes por{" "}
        <button
          className="font-medium text-primary hover:underline"
          onClick={() => irPara("alunos")}
        >
          curso e unidade
        </button>
        ,{" "}
        <button
          className="font-medium text-primary hover:underline"
          onClick={() => irPara("processos")}
        >
          empresas e status dos processos
        </button>{" "}
        e{" "}
        <button
          className="font-medium text-primary hover:underline"
          onClick={() => irPara("documentos")}
        >
          avaliações de contratos e relatórios
        </button>{" "}
        estão nas outras abas.
      </p>
    </div>
  );
}

function AbaAlunos({ data }: { data: DashboardIndicadores }) {
  const { alunos } = data;
  return (
    <div className="space-y-4">
      <div className="grid items-start gap-4 lg:grid-cols-3">
        <KpiAlunosEstagiando data={data} />
        <div className="lg:col-span-2">
          <GraficoEstagiandoPorPeriodo data={data} />
        </div>
      </div>

      <Card className="p-6">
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
          <SemDados texto="Nenhum aluno elegível com estes filtros." />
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
    </div>
  );
}

function AbaProcessos({ data }: { data: DashboardIndicadores }) {
  const { processos } = data;
  return (
    <div className="space-y-4">
      <GraficoProcessosPorMes data={data} alto />
      <div className="grid gap-4 lg:grid-cols-2">
        <StatusCard
          titulo="Processos por status"
          itens={processos.por_status}
          total={processos.total}
        />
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
    </div>
  );
}

function AbaDocumentos({ data }: { data: DashboardIndicadores }) {
  const { contratos, relatorios } = data;
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <KpiContratosEmFila data={data} />
        <KpiRelatoriosEmFila data={data} />
        <KpiDuracaoMedia data={data} />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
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
