import { createFileRoute } from "@tanstack/react-router";
import { InboxView } from "@/components/inbox-view";

export const Route = createFileRoute("/inbox/coordenador")({
  head: () => ({
    meta: [
      { title: "Relatórios — Coordenação" },
      {
        name: "description",
        content: "Coordenação acadêmica: apenas processos pendentes aguardando análise.",
      },
    ],
  }),
  component: () => (
    <InboxView
      title="Relatórios"
      description="Avalie os relatórios de estágio dos alunos da sua área."
      filterStatus={["pendente", "em_andamento"]}
      roles={["coordenador"]}
    />
  ),
});
