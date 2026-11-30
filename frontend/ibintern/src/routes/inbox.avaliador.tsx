import { createFileRoute } from "@tanstack/react-router";
import { InboxView } from "@/components/inbox-view";

export const Route = createFileRoute("/inbox/avaliador")({
  head: () => ({
    meta: [
      { title: "Contratos — Secretaria" },
      {
        name: "description",
        content: "Painel da Secretaria com todos os processos de estágio e ações de validação.",
      },
    ],
  }),
  component: () => (
    <InboxView
      title="Contratos"
      description="Valide os contratos de estágio (TCE) enviados pelos alunos."
      showStatusFilter
      roles={["secretaria"]}
    />
  ),
});
